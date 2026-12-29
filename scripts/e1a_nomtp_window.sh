#!/bin/bash
# Guarded-window driver for the E1a baseline with MTP disabled (see e1a_nomtp_serve.sh).
# Run under: python3 scripts/measure_guard.py --wrap --interval 2.0 --engine-profile llama_cpp \
#   --label e1a-nomtp --out-dir bench/qwen4-bakeoff --baseline-swap-mib <base> -- scripts/e1a_nomtp_window.sh
set -uo pipefail
ROOT="${E1_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$ROOT" || exit 1
"$ROOT/scripts/e1a_nomtp_serve.sh" start
for _ in $(seq 1 180); do
  curl -sf --max-time 2 http://127.0.0.1:18080/health >/dev/null 2>&1 && break
  sleep 1
done
python3 -u "$ROOT/scripts/qwen4_bakeoff.py" --target e1a_nomtp --out-root "$ROOT/bench/qwen4-bakeoff" --allow-lifecycle-commands "$@"
RC=$?
"$ROOT/scripts/e1a_nomtp_serve.sh" stop
exit $RC
