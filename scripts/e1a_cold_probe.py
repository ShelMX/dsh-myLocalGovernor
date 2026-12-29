#!/usr/bin/env python3
"""E1a' (MTP-off) cold-start probe at 32K: 2 cycles, fresh llama-server each cycle.
Complements run 20261229T150933-1fa2 (quality + warm perf completed; probes aborted
by guard at critical memory pressure). Cold definition per protocol A-13..A-19:
model not resident -> cycle start -> process start -> ready -> first token.
Run under measure_guard --wrap --engine-profile llama_cpp ... -- python3 scripts/e1a_cold_probe.py
"""
import argparse, json, os, subprocess, sys, time, urllib.request, urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUITE = os.path.join(ROOT, "bench/qwen4-suite/suite.json")
SERVE = os.path.join(ROOT, "scripts/e1a_nomtp_serve.sh")
BASE = "http://127.0.0.1:18080"


def sh(cmd, timeout=120):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def health():
    try:
        with urllib.request.urlopen(BASE + "/health", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def wait_ready(deadline=180):
    t0 = time.monotonic()
    while time.monotonic() - t0 < deadline:
        if health():
            return round(time.monotonic() - t0, 3)
        time.sleep(0.2)
    return None


def build_prompt(suite, ratio, ctx, reserve):
    filler = suite["long_context"]["filler"]["en"]
    words = []
    i = 0
    n = max(16, int((ctx - reserve) / max(ratio, 0.05)))
    while len(words) < n:
        words.extend(filler[i % len(filler)].split())
        i += 1
    words = words[:n]
    return " ".join(words) + "\n\n" + suite["performance"]["prompt"]


def stream_chat(prompt, max_tokens=128):
    body = {"model": "qwen4-35b-a3b", "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens, "temperature": 0.0, "seed": 42, "stream": True,
            "stream_options": {"include_usage": True}}
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    t0 = time.monotonic(); ttft = None; usage = {}; text = ""; finish = None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=1800) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                obj = json.loads(data)
            except Exception:
                continue
            if obj.get("usage"):
                usage = obj["usage"]
            for ch in obj.get("choices") or []:
                delta = ch.get("delta") or {}
                c = delta.get("content") or ""
                if c and ttft is None:
                    ttft = round(time.monotonic() - t0, 3)
                text += c
                if ch.get("finish_reason"):
                    finish = ch["finish_reason"]
    total = round(time.monotonic() - t0, 3)
    comp = usage.get("completion_tokens")
    decode = round(comp / (total - ttft), 2) if (comp and ttft and total > ttft) else None
    return {"ok": True, "ttft_s": ttft, "total_s": total, "decode_tok_s": decode,
            "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": comp,
            "finish_reason": finish, "text_head": text[:80]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "bench/qwen4-bakeoff/e1a_nomtp-cold-probe-2026-12-29.json"))
    ap.add_argument("--cycles", type=int, default=2)
    ap.add_argument("--ctx", type=int, default=32768)
    ap.add_argument("--reserve", type=int, default=1024)
    ap.add_argument("--ratio", type=float, default=1.17)
    a = ap.parse_args()
    suite = json.load(open(SUITE))
    prompt = build_prompt(suite, a.ratio, a.ctx, a.reserve)
    out = {"schema": "e1a-cold-probe/v1", "config": "e1a_nomtp", "note": "cold model load; OS page cache not purged; fresh server per cycle; ctx 32768; ratio 1.17 (run 9 calibration)", "cycles": []}
    for i in range(a.cycles):
        sh([SERVE, "stop"])
        time.sleep(1.0)
        assert not health(), "server still up before cold cycle"
        t0 = time.monotonic()
        r = sh([SERVE, "start"])
        ready_s = wait_ready()
        cyc = {"cycle": i + 1, "start_rc": r.returncode, "load_ready_s": ready_s}
        if ready_s is None:
            cyc["ok"] = False; cyc["error"] = "not ready"; cyc["cold_first_token_s"] = None
        else:
            try:
                res = stream_chat(prompt)
                cyc.update(res)
                cyc["cold_first_token_s"] = round(ready_s + (res["ttft_s"] or 0), 3)
                cyc["fill_ratio"] = round(res["prompt_tokens"] / (a.ctx - a.reserve), 3) if res.get("prompt_tokens") else None
            except Exception as e:
                cyc.update({"ok": False, "error": f"{type(e).__name__}: {e}"})
        sh([SERVE, "stop"])
        out["cycles"].append(cyc)
        print(json.dumps({k: cyc.get(k) for k in ("cycle", "ok", "load_ready_s", "cold_first_token_s", "ttft_s", "decode_tok_s", "prompt_tokens", "fill_ratio")}), flush=True)
        time.sleep(2)
    ok = [c for c in out["cycles"] if c.get("ok")]
    out["ok"] = len(ok) == a.cycles
    out["cold_first_token_median_s"] = round(sorted(c["cold_first_token_s"] for c in ok)[len(ok)//2], 3) if ok else None
    out["completed_iso"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    json.dump(out, open(a.out, "w"), ensure_ascii=False, indent=2)
    print("wrote", a.out, "cold_first_token_median_s", out["cold_first_token_median_s"], flush=True)


if __name__ == "__main__":
    main()
