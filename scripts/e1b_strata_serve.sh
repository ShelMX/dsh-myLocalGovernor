#!/usr/bin/env bash
# EXPERIMENTAL E1b launcher: Qwen4-35B-A3B GSQ-RCO IQ3_XXS on Strata-Metal (t1 stock 40L, default).
# Not a service. Does NOT edit llama-swap/launchd/DSH profile.
# Serving requires an E1-H guarded window: export E1_WINDOW_ACK=1.
#
# Usage:
#   scripts/e1b_strata_serve.sh --check     # validate paths, print plan; no model load
#   scripts/e1b_strata_serve.sh --prepare   # one-time repack (trunk40/pack/STRX/draft vocab) + configs; no model load
#   E1_WINDOW_ACK=1 scripts/e1b_strata_serve.sh [--serve]   # start OpenAI-compatible server
#   scripts/e1b_strata_serve.sh --status | --logs | --stop   # lifecycle for the guarded window
# Env: E1B_MODE (t1|t3, default t1), E1B_PORT (default 10101), E1B_CTX (default 262144),
#      E1B_ARENA_GB (default: preset auto = 10.4 at 24 GB / t1 / 256K), E1B_DATA_DIR (default models/qwen4-gsq)
set -euo pipefail

ROOT="${E1_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
SRC="$ROOT/engines/strata/src"
REL="$ROOT/engines/strata/strata-metal-v0.4.00-metal.1-macos-arm64-metal4"
PRESET="$SRC/presets/qwen4-gsq-iq3xxs-metal"
DATA="${E1B_DATA_DIR:-$ROOT/models/qwen4-gsq}"
MODE="${E1B_MODE:-t1}"
HOST="127.0.0.1"
PORT="${E1B_PORT:-10101}"
CTX="${E1B_CTX:-262144}"
ARENA_GB="${E1B_ARENA_GB:-}"
ACTION="${1:---serve}"

GGUF="$DATA/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf"
PLE="$DATA/Qwen4-35B-A3B-PLE-Q4.gguf"
MMPROJ="$DATA/mmproj-F16.gguf"
DFLASH="$DATA/dflash2-q4_0-sel4.pack"
LOOP="$DATA/loop_adapter_mlx.safetensors"

die() { echo "e1b: $*" >&2; exit 1; }
need_ack() {
  if [[ "${E1_WINDOW_ACK:-}" != "1" ]]; then
    die "refusing to start a heavy model outside a guarded window (set E1_WINDOW_ACK=1 only inside E1-H window)"
  fi
}
check() {
  echo "ROOT=$ROOT"; echo "SRC=$SRC"; echo "REL=$REL"
  echo "DATA=$DATA MODE=$MODE HOST=$HOST PORT=$PORT CTX=$CTX ARENA_GB=$ARENA_GB"
  [[ -d "$SRC/terminal" ]] || die "missing Strata source checkout at $SRC (terminal/ needed; see install-evidence)"
  [[ -f "$PRESET/setup.sh" ]] || die "missing preset setup.sh at $PRESET"
  [[ -x "$REL/bin/strata" ]] || die "missing prebuilt strata binary at $REL/bin/strata"
  [[ -x "$REL/bin/strata-vision" ]] || die "missing prebuilt strata-vision at $REL/bin/strata-vision"
  [[ -f "$GGUF" ]] || die "missing $GGUF"
  [[ -f "$PLE" ]] || die "missing $PLE"
  [[ -f "$MMPROJ" ]] || die "missing $MMPROJ"
  [[ -f "$DFLASH" ]] || die "missing $DFLASH"
  [[ -f "$LOOP" ]] || die "missing $LOOP"
  echo "files: OK"
}
prepare() {
  check
  # Build-dir symlink so the release binary is addressed as build-q4-metal/strata
  # (matches run.sh's stop/pgrep pattern). Does not compile anything.
  if [[ ! -e "$SRC/build-q4-metal" ]]; then
    ln -s "$REL/bin" "$SRC/build-q4-metal"
  fi
  if [[ ! -x "$SRC/.venv/bin/python" ]]; then
    command -v uv >/dev/null 2>&1 || die "uv missing; cannot create $SRC/.venv"
    uv venv "$SRC/.venv" --python python3
  fi
  if ! "$SRC/.venv/bin/python" -c "import numpy, jinja2, regex, yaml, tqdm, requests, psutil, zstandard" >/dev/null 2>&1; then
    UV_CACHE_DIR="$ROOT/.uv-cache" uv pip install --python "$SRC/.venv/bin/python" -r "$SRC/terminal/requirements.txt"
  fi
  if [[ -f "$DATA/configs/config-${MODE}.json" && -f "$DATA/trunk40.gguf" && -f "$DATA/trunk40.gguf.experts" && -d "$DATA/pack" ]]; then
    echo "prepared artifacts already present; re-rendering configs for port/ctx"
  fi
  local arena_args=()
  [[ -n "$ARENA_GB" ]] && arena_args=(--arena-gb "$ARENA_GB")
  BUILD_DIR="$SRC/build-q4-metal" VISION_BIN="$REL/bin/strata-vision" \
    "$PRESET/setup.sh" --data-dir "$DATA" --quant iq3_xxs --port "$PORT" --max-context "$CTX" \
      ${arena_args[@]+"${arena_args[@]}"} --skip-download --skip-build --skip-vision-build \
      --existing-gguf "$GGUF" --existing-ple "$PLE" --existing-loop "$LOOP" \
      --existing-dflash2 "$DFLASH" --existing-mmproj "$MMPROJ"
}
cfg_ctx() {
  local cfg="$1"
  [[ -f "$cfg" ]] || { echo ""; return; }
  python3 - "$cfg" <<'PY' 2>/dev/null || true
import json, sys
d = json.load(open(sys.argv[1]))
a = d.get("args", [])
print(a[a.index("--max-context") + 1] if "--max-context" in a else "")
PY
}
serve() {
  need_ack
  check
  local want_ctx got_ctx
  want_ctx="$CTX"; got_ctx="$(cfg_ctx "$DATA/configs/config-${MODE}.json")"
  if [[ ! -f "$DATA/configs/config-${MODE}.json" || ! -f "$DATA/trunk40.gguf.experts" || "$got_ctx" != "$want_ctx" ]]; then
    echo "artifacts/config missing or context changed ($got_ctx -> $want_ctx); running --prepare first (no model load)"
    prepare
  fi
  if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
    die "port $PORT is already in use"
  fi
  echo "Starting experimental E1b model, Strata-Metal $MODE + $HOST:$PORT (ctx=$CTX, arena=${ARENA_GB:-auto}GB)."
  echo "OpenAI-compatible endpoint: http://$HOST:$PORT/v1 (model id: Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS[-Looped-T2/T3])."
  "$PRESET/run.sh" start --mode "$MODE" --data-dir "$DATA" --host "$HOST" --port "$PORT"
}
lifecycle() {
  [[ -f "$PRESET/run.sh" ]] || die "missing $PRESET/run.sh"
  case "$ACTION" in
    --status) "$PRESET/run.sh" status --port "$PORT" --data-dir "$DATA" --mode "$MODE" ;;
    --logs) "$PRESET/run.sh" logs --mode "$MODE" --data-dir "$DATA" ;;
    --stop) "$PRESET/run.sh" stop --port "$PORT" --data-dir "$DATA" --mode "$MODE" ;;
  esac
}

cd "$ROOT"
case "$ACTION" in
  --check) check ;;
  --prepare) prepare ;;
  --serve|"") serve ;;
  --status|--logs|--stop) lifecycle ;;
  -h|--help) sed -n '2,16p' "$0" ;;
  *) die "unknown action: $ACTION (use --check|--prepare|--serve|--status|--logs|--stop)" ;;
esac
