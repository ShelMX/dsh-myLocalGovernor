#!/usr/bin/env python3
"""Compute the pre-registered Qwen4 bake-off matrix (A-13..A-21) from saved artifacts.
Adjustments (documented in docs/qwen4-bakeoff-report.md):
- peak memory from guard-summary (native process attribution; harness e1b run attributed wrapper only)
- E1a baseline speed uses warm perf from its partial run + cold from e1a_nomtp-cold-probe
- E1c aborted after quality (no speed/context/cold)
"""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "bench/qwen4-bakeoff")
runs = {
 "e1a_nomtp": "e1a_nomtp/20261229T150933-1fa2",
 "e1b": "e1b/20261229T154555-ce27",
 "e1c": "e1c/20261229T171533-76ac",
}
gs = json.load(open(os.path.join(B, "guard-summary-2026-12-29.json")))
guard_peak = {"e1a_nomtp": gs["e1a_nomtp_run9"]["max_footprint_mib"], "e1b": gs["e1b_main"]["max_footprint_mib"], "e1c": gs["e1c_partial"]["max_footprint_mib"]}
# E1a cold from cold probe JSON (median)
coldp = json.load(open(os.path.join(B, "e1a_nomtp-cold-probe-2026-12-29.json")))
cold_median = {"e1a_nomtp": coldp["cold_first_token_median_s"], "e1b": None, "e1c": None}
res = {}
for k, rel in runs.items():
    res[k] = json.load(open(os.path.join(B, rel, "results.json")))
cold_median["e1b"] = ((res["e1b"].get("performance") or {}).get("cold") or {}).get("cold_first_token_s_median")
w = {"quality": 35, "speed": 25, "context": 15, "memory": 10, "reliability": 15}
def warm_med(k, ctx, key):
    return (((res[k].get("performance") or {}).get("warm") or {}).get(str(ctx)) or {}).get("median", {}).get(key)
def band(gi):
    for lim, sc in ((14.0, 100), (15.0, 90), (16.0, 80), (17.0, 70), (17.76, 60)):
        if gi <= lim: return sc
    return None
out = {"weights": w, "configs": {}}
for k in runs:
    q = (res[k].get("quality") or {}).get("score")
    base = res["e1a_nomtp"]
    ratios = {}
    for name, key, inv in (("D", "decode_tok_s_median", False), ("P", "prefill_tok_s_median", False), ("Tw", "ttft_s_median", True)):
        b = warm_med("e1a_nomtp", 32768, key); c = warm_med(k, 32768, key)
        ratios[name] = (b / c if inv else c / b) if (b and c) else None
    ratios["Tc"] = (cold_median["e1a_nomtp"] / cold_median[k]) if (cold_median.get("e1a_nomtp") and cold_median.get(k)) else None
    speed = None
    if all(ratios.get(x) is not None for x in ("D", "P", "Tw", "Tc")):
        speed = round(100 * (0.30 * min(ratios["D"], 2) + 0.25 * min(ratios["P"], 2) + 0.15 * min(ratios["Tw"], 2) + 0.30 * min(ratios["Tc"], 2)) / 2, 2)
    if k == "e1a_nomtp":
        speed = 50.0  # pre-registered baseline parity
    vctx = (res[k].get("context") or {}).get("verified_max_context")
    ctx_score = {262144: 70, 524288: 85, 1048576: 100}.get(vctx) if vctx else None
    peak_mib = guard_peak[k]; peak_gi = round(peak_mib / 1024.0, 2)
    mem = band(peak_gi)
    rel = (res[k].get("reliability") or {}).get("score")
    comp = {"quality": q, "speed": speed, "speed_ratios": {a: (round(b, 3) if b is not None else None) for a, b in ratios.items()},
            "verified_max_context": vctx, "context_score": ctx_score, "guard_peak_footprint_mib": peak_mib, "peak_gib": peak_gi,
            "memory_score": mem, "reliability": rel}
    missing = [n for n, v in (("quality", q), ("speed", speed), ("context", ctx_score), ("memory", mem), ("reliability", rel)) if v is None]
    comp["missing"] = missing
    comp["total"] = None if missing else round(sum(w[n] * {"quality": q, "speed": speed, "context": ctx_score, "memory": mem, "reliability": rel}[n] / 100.0 for n in w), 2)
    out["configs"][k] = comp
json.dump(out, open(os.path.join(B, "matrix-2026-12-29.json"), "w"), ensure_ascii=False, indent=2)
for k, c in out["configs"].items():
    print(k, json.dumps({x: c[x] for x in ("quality", "speed", "speed_ratios", "verified_max_context", "context_score", "peak_gib", "memory_score", "reliability", "missing", "total")}, ensure_ascii=False))
print("E1b warm/pf/cold 32K:", warm_med("e1b", 32768, "decode_tok_s_median"), warm_med("e1b", 32768, "prefill_tok_s_median"), warm_med("e1b", 32768, "ttft_s_median"), cold_median["e1b"])
print("E1a warm/pf/cold 32K:", warm_med("e1a_nomtp", 32768, "decode_tok_s_median"), warm_med("e1a_nomtp", 32768, "prefill_tok_s_median"), warm_med("e1a_nomtp", 32768, "ttft_s_median"), cold_median["e1a_nomtp"])
