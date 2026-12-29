#!/bin/bash
# Guarded-window driver for E1b: Qwen4 GSQ-RCO IQ3_XXS + Strata-Metal (t1 default, 262144).
# Run under: python3 scripts/measure_guard.py --wrap --interval 2.0 --engine-profile strata \
#   --label e1b --out-dir bench/qwen4-bakeoff --baseline-swap-mib <base> -- scripts/e1b_window.sh
set -uo pipefail
ROOT="${E1_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$ROOT" || exit 1
export E1_WINDOW_ACK=1
"$ROOT/scripts/e1b_strata_serve.sh" --serve
for _ in $(seq 1 300); do
  curl -sf --max-time 2 http://127.0.0.1:10101/health 2>/dev/null | grep -q '"status": "ok"' && break
  sleep 1
done
python3 -u "$ROOT/scripts/qwen4_bakeoff.py" --target e1b --out-root "$ROOT/bench/qwen4-bakeoff" --allow-lifecycle-commands "$@"
RC=$?
"$ROOT/scripts/e1b_strata_serve.sh" --stop >/dev/null 2>&1 || true
exit $RC
