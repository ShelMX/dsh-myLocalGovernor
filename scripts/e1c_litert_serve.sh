#!/usr/bin/env bash
# EXPERIMENTAL E1c launcher: Qwen4-35B-A3B LiteRT Q3 on Google LiteRT-LM.
# Not a service. Does NOT edit llama-swap/launchd/DSH profile.
# Serving requires an E1-H guarded window: export E1_WINDOW_ACK=1.
#
# Usage:
#   scripts/e1c_litert_serve.sh --check     # validate paths/config, print plan; no model load
#   scripts/e1c_litert_serve.sh --prepare   # create project-local home + hardlink-import model; no model load
#   E1_WINDOW_ACK=1 scripts/e1c_litert_serve.sh [--serve]   # start OpenAI-compatible server
#   scripts/e1c_litert_serve.sh --stop      # stop only our litert-lm serve process (SIGTERM, then SIGKILL)
# Env: E1C_PORT (default 9379), E1C_CTX (default 262144), E1C_BACKEND (gpu),
#      E1C_VISION_BACKEND (gpu), E1C_LITERT_DIR (default engines/litert/home)
set -euo pipefail

ROOT="${E1_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
LITERT="$ROOT/engines/litert"
BIN="$LITERT/venv/bin/litert-lm"
MODEL="${E1C_MODEL:-$ROOT/models/qwen4-litert/qwen4-35b-a3b-q3.litertlm}"
HOME_DIR="${E1C_LITERT_DIR:-$LITERT/home}"
CFG="$HOME_DIR/config.json"
MODEL_ID="${E1C_MODEL_ID:-qwen4-35b-a3b-q3}"
HOST="127.0.0.1"
PORT="${E1C_PORT:-9379}"
CTX="${E1C_CTX:-262144}"
BACKEND="${E1C_BACKEND:-gpu}"
VISION_BACKEND="${E1C_VISION_BACKEND:-gpu}"
ACTION="${1:---serve}"

die() { echo "e1c: $*" >&2; exit 1; }
need_ack() {
  if [[ "${E1_WINDOW_ACK:-}" != "1" ]]; then
    die "refusing to start a heavy model outside a guarded window (set E1_WINDOW_ACK=1 only inside E1-H window)"
  fi
}
write_cfg() {
  mkdir -p "$HOME_DIR"
  cat > "$CFG" <<JSON
{
  "default": {
    "backend": "$BACKEND",
    "vision_backend": "$VISION_BACKEND",
    "max_num_tokens": $CTX
  }
}
JSON
}
check() {
  echo "ROOT=$ROOT"
  echo "BIN=$BIN"
  echo "MODEL=$MODEL"
  echo "LITERT_LM_DIR=$HOME_DIR"
  echo "CONFIG=$CFG"
  echo "MODEL_ID=$MODEL_ID"
  echo "HOST=$HOST PORT=$PORT CTX=$CTX BACKEND=$BACKEND VISION_BACKEND=$VISION_BACKEND"
  [[ -x "$BIN" ]] || die "missing LiteRT-LM CLI: $BIN"
  [[ -f "$MODEL" ]] || die "missing model: $MODEL"
  "$BIN" --version 2>&1 | sed 's/^/version: /'
  python3 - "$MODEL" <<'PY'
import os, sys
p = sys.argv[1]
sz = os.path.getsize(p)
print(f"model_bytes={sz} model_gib={sz/2**30:.3f}")
PY
}
prepare() {
  check
  write_cfg
  mkdir -p "$HOME_DIR/models"
  if [[ ! -f "$HOME_DIR/models/$MODEL_ID/model.litertlm" ]]; then
    export LITERT_LM_DIR="$HOME_DIR"
    "$BIN" --config "$CFG" import "$MODEL" "$MODEL_ID"
  else
    echo "already imported: $HOME_DIR/models/$MODEL_ID/model.litertlm"
  fi
}
serve() {
  need_ack
  [[ -x "$BIN" ]] || die "missing LiteRT-LM CLI: $BIN"
  [[ -f "$MODEL" ]] || die "missing model: $MODEL"
  write_cfg   # always reflect E1C_CTX/BACKEND for this window
  if [[ ! -f "$HOME_DIR/models/$MODEL_ID/model.litertlm" ]]; then
    prepare
  fi
  if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
    die "port $PORT is already in use"
  fi
  echo "Starting experimental E1c model, LiteRT-LM $HOST:$PORT (ctx=$CTX, backend=$BACKEND, vision=$VISION_BACKEND)."
  echo "OpenAI-compatible endpoint: http://$HOST:$PORT/v1 (model id: $MODEL_ID). Ctrl-C to stop."
  export LITERT_LM_DIR="$HOME_DIR"
  exec "$BIN" --config "$CFG" serve --host "$HOST" --port "$PORT"
}
stop() {
  local pids
  pids="$(pgrep -f "litert-lm --config $CFG serve" || true)"
  if [[ -z "$pids" ]]; then echo "e1c: no litert-lm serve process for $CFG"; return 0; fi
  echo "e1c: SIGTERM $pids"; kill -TERM $pids 2>/dev/null || true
  for _ in $(seq 1 30); do
    pids="$(pgrep -f "litert-lm --config $CFG serve" || true)"
    [[ -z "$pids" ]] && { echo "e1c: stopped"; return 0; }
    sleep 0.5
  done
  echo "e1c: SIGKILL $pids"; kill -KILL $pids 2>/dev/null || true
  sleep 0.5
  pids="$(pgrep -f "litert-lm --config $CFG serve" || true)"
  [[ -z "$pids" ]] && { echo "e1c: stopped"; return 0; }
  die "litert-lm still running: $pids"
}

case "$ACTION" in
  --check) check ;;
  --prepare) prepare ;;
  --serve|"") serve ;;
  --stop) stop ;;
  -h|--help) sed -n '2,16p' "$0" ;;
  *) die "unknown action: $ACTION (use --check|--prepare|--serve|--stop)" ;;
esac
