#!/bin/bash
# EXPERIMENTAL E1a-baseline launcher: Qwen4-35B-A3B UD-IQ2_S + Engram IQ4_NL lazy,
# 262K q8 KV, llama.cpp direct on 127.0.0.1:18080, MTP draft DISABLED.
# Why: the current llama-swap qwen4 entry (with --spec-type draft-mtp) hit Metal
#   "Insufficient Memory" (IOGPUMetalError) after 2 quality tasks under the real
#   bake-off load (2026-12-29, run 20261229T144423-ff90); MTP-off probe at the
#   same 262K/q8 KV completed 4 tasks at ~47 tok/s with no OOM.
# Not a service. Does NOT edit llama-swap/launchd/DSH profile.
set -uo pipefail
ROOT="${E1_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
BIN="$ROOT/llama.cpp/build/bin/llama-server"
PORT="${E1A_NOMTP_PORT:-18080}"
PIDFILE="$ROOT/run/e1a-nomtp.pid"
LOG="$ROOT/logs/e1a-nomtp-server.log"
ACTION="${1:-status}"
cd "$ROOT" || exit 1
mkdir -p "$ROOT/run" "$ROOT/logs"
case "$ACTION" in
  start)
    if [[ -f "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
      echo "e1a-nomtp already running pid $(cat "$PIDFILE")"; exit 0
    fi
    nohup "$BIN" --port "$PORT" \
      -m "$ROOT/models/qwen4/UD-IQ2_S/Qwen4-35B-A3B-UD-IQ2_S-00001-of-00002.gguf" \
      --ple "$ROOT/models/qwen4/engram/Qwen4-35B-A3B-engram-IQ4_NL.gguf_file" \
      -c 262144 -ngl 99 -fa on --cache-type-k q8_0 --cache-type-v q8_0 \
      -np 1 --jinja --metrics --host 127.0.0.1 \
      -ot per_layer_token_embd=CPU --load-mode mmap --lazy-mode on --fit off \
      > "$LOG" 2>&1 &
    echo $! > "$PIDFILE"
    echo "e1a-nomtp started pid $! port $PORT"
    ;;
  stop)
    if [[ -f "$PIDFILE" ]]; then
      P="$(cat "$PIDFILE")"
      kill -TERM "$P" 2>/dev/null || true
      for _ in $(seq 1 20); do kill -0 "$P" 2>/dev/null || break; sleep 1; done
      kill -KILL "$P" 2>/dev/null || true
      rm -f "$PIDFILE"
      echo "e1a-nomtp stopped pid $P"
    else
      echo "e1a-nomtp not running (no pidfile)"
    fi
    ;;
  status)
    if [[ -f "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then echo "running $(cat "$PIDFILE")"; else echo "not running"; fi
    ;;
  *) echo "usage: $0 start|stop|status" >&2; exit 64 ;;
esac
