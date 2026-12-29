#!/bin/bash
# Guarded-window driver for E1c: Qwen4 LiteRT Q3 (Google LiteRT-LM), 262144.
# Run under: python3 scripts/measure_guard.py --wrap --interval 2.0 --engine-profile litert \
#   --label e1c --out-dir bench/qwen4-bakeoff --baseline-swap-mib <base> -- scripts/e1c_window.sh
set -uo pipefail
ROOT="${E1_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$ROOT" || exit 1
export E1_WINDOW_ACK=1
mkdir -p "$ROOT/logs"
nohup "$ROOT/scripts/e1c_litert_serve.sh" --serve >> "$ROOT/logs/e1c-serve.log" 2>&1 &
READY=0
for _ in $(seq 1 600); do
  if curl -sf --max-time 2 http://127.0.0.1:9379/v1/models 2>/dev/null | grep -q 'qwen4-35b-a3b-q3'; then READY=1; break; fi
  if ! pgrep -f 'litert-lm --config .*config\.json serve' >/dev/null 2>&1; then
    sleep 2
    if ! pgrep -f 'litert-lm --config .*config\.json serve' >/dev/null 2>&1; then
      echo "e1c_window: litert-lm exited before ready; see logs/e1c-serve.log" >&2
      break
    fi
  fi
  sleep 1
done
if [[ "$READY" != "1" ]]; then
  echo "e1c_window: server not ready; aborting window" >&2
  "$ROOT/scripts/e1c_litert_serve.sh" --stop >/dev/null 2>&1 || true
  exit 3
fi
python3 -u "$ROOT/scripts/qwen4_bakeoff.py" --target e1c --out-root "$ROOT/bench/qwen4-bakeoff" --allow-lifecycle-commands "$@"
RC=$?
"$ROOT/scripts/e1c_litert_serve.sh" --stop >/dev/null 2>&1 || true
exit $RC
