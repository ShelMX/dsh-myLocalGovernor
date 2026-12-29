#!/usr/bin/env python3
"""Qwen4-35B-A3B bake-off harness (local LLM; macOS; Python 3 stdlib only).

What it does
------------
Runs the pre-registered suite `bench/qwen4-suite/suite.json` against one target
configuration over an OpenAI-compatible /v1/chat/completions endpoint and writes
JSON + Markdown evidence to `bench/qwen4-bakeoff/<config>/<run-id>/`:

  * 32 quality tasks (RU/EN, 4 categories): deterministic checks executed locally
    (code unit tests in a temp dir, JSON-schema, tool-call, exact, CSV, numeric)
    and rubric answers recorded under blind ids for an independent judge.
  * Warm performance probes at 4K / 32K / 262K (2 repeats, median, third on
    >10% spread) and exploratory 512K / 1M; cold start (unload -> wait -> first
    request) at 32K, 2 cycles, median.
  * Long-context needle probes (RU/EN, depths 20%/80%) at 4K / 32K / 262K and
    exploratory 512K / 1M; ctx is "verified" only when the pass rule holds.
  * Disk accounting (du on weights/cache paths; df free) before and after.
  * Resource sampler every 2 s: matched-process RSS + phys_footprint, system
    free RAM, swap + delta from window baseline, pressure, CPU%, loadavg,
    Metal device budget; peaks; T-08 stop thresholds abort the run.
  * Reliability items (5 x 20) and cleanup verification.

Safety: loopback URLs only (unless --allow-non-loopback); never edits services,
profile, launchd, guard or protocol; the lifecycle hook can only call the
configured unload API (guarded by /running when configured) or, with
--allow-lifecycle-commands, configured start/stop commands of the target.
Models are unloaded after the run unless --no-cleanup.

Typical live window (guard remains authoritative; run inside its --wrap):

  python3 scripts/qwen4_bakeoff.py --check-only
  python3 scripts/qwen4_bakeoff.py --dry-run --target e1a

  python3 scripts/measure_guard.py --wrap --interval 2.0 \
      --baseline-swap-mib <pre-window swap used, MiB> \
      --out bench/qwen4-bakeoff/e1a-<date>.samples.jsonl -- \
      python3 scripts/qwen4_bakeoff.py --target e1a --out-root bench/qwen4-bakeoff

  # E1b/E1c under guard v1.1.0 (engine profile detects strata/litert processes):
  python3 scripts/measure_guard.py --wrap --interval 2.0 --baseline-swap-mib <pre> \
      --engine-profile strata|litert --label e1b --out-dir bench/qwen4-bakeoff -- \
      python3 scripts/qwen4_bakeoff.py --target e1b --out-root bench/qwen4-bakeoff
  # Keep engine processes in the wrapped command's process group: configured
  # start_cmd/stop_cmd (with --allow-lifecycle-commands) must not use setsid,
  # a new session, or launchd; Strata run.sh start (nohup & disown) stays in
  # the PGID. The guard kills/cleans only the wrapped driver's PGID on stop.

  # A-21: re-run only long-context probes (calibration + probes + cleanup):
  python3 scripts/qwen4_bakeoff.py --target e1b --phases probes --allow-lifecycle-commands \
      --out-root bench/qwen4-bakeoff

  python3 scripts/qwen4_bakeoff.py --collect-judge \
      bench/qwen4-bakeoff/e1a/<run> bench/qwen4-bakeoff/e1b/<run> \
      bench/qwen4-bakeoff/e1c/<run> --out bench/qwen4-bakeoff/judge-pack-<ts>.json
  # independent judge fills verdicts.json: {"verdicts":[{"blind_id":..., "scores":{...}}]}
  python3 scripts/qwen4_bakeoff.py --apply-verdicts bench/qwen4-bakeoff/verdicts.json
  python3 scripts/qwen4_bakeoff.py --summarize <run dirs...> --out bench/qwen4-bakeoff/summary-<ts>.json

Other modes: --self-test (fake OpenAI server on loopback, no heavy model),
--check-only (validates suite.json), --dry-run (validates + prints the plan).

Exit codes: 0 ok; 2 stop-rule/target aborted, suite invalid, or self-test failed;
3 config/preflight error; 64 CLI usage error.
"""
from __future__ import annotations

import argparse
import csv
import ctypes
import ctypes.util
import hashlib
import io
import json
import os
import platform
import re
import secrets
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

VERSION = "1.0.2"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SUITE = os.path.join(ROOT, "bench", "qwen4-suite", "suite.json")
DEFAULT_TARGETS = os.path.join(ROOT, "bench", "qwen4-suite", "targets.json")
DEFAULT_OUT = os.path.join(ROOT, "bench", "qwen4-bakeoff")

EXIT_OK, EXIT_STOP, EXIT_CONFIG, EXIT_USAGE = 0, 2, 3, 64
CHECK_KINDS = {"exact", "constraints", "code_tests", "json_schema", "tool_call", "csv", "numeric"}
ALL_PHASES = ["quality", "calib", "perf_warm", "probes", "perf_cold"]
CATEGORY_PREFIX = {"understanding": "U", "coding": "C", "structured": "S", "analysis": "A"}
LOOPBACK = {"127.0.0.1", "localhost", "::1", "[::1]"}

DEFAULTS = {
    "request_total_timeout_s": 3600,
    "stream_idle_timeout_s": 300,
    "load_ready_timeout_s": 600,
    "ttft_deadline_s": 2640,
    "prefill_deadline_s": 1440,
}


# ---------------------------------------------------------------------------
# small utilities
# ---------------------------------------------------------------------------
def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def run_cmd(cmd, timeout=10.0, cwd=None, env=None, stdin=None):
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd, env=env, input=stdin)
        return {"rc": res.returncode, "stdout": res.stdout, "stderr": res.stderr}
    except subprocess.TimeoutExpired:
        return {"rc": -9, "stdout": "", "stderr": f"timeout after {timeout}s"}
    except Exception as exc:  # noqa: BLE001
        return {"rc": -1, "stdout": "", "stderr": f"{type(exc).__name__}: {exc}"}


def is_loopback(url: str) -> bool:
    try:
        u = urllib.parse.urlparse(url)
        return u.scheme in ("http", "https") and (u.hostname or "").lower() in {h.strip("[]") for h in LOOPBACK}
    except Exception:  # noqa: BLE001
        return False


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def approx_equal(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) <= 1e-6 + 1e-9 * abs(float(b))
    return a == b


def resolve_path(p):
    return p if os.path.isabs(p) else os.path.join(ROOT, p)


# ---------------------------------------------------------------------------
# suite validation
# ---------------------------------------------------------------------------
def validate_suite(suite, relaxed=False):
    """Validate suite.json structure, counts, balance, checks, rubrics, ids.

    Returns {"ok": bool, "errors": [...], "stats": {...}}. `relaxed=True` skips
    the production count/balance rules (used by --self-test's tiny suite).
    """
    errors = []
    if not isinstance(suite, dict):
        return {"ok": False, "errors": ["suite is not a JSON object"], "stats": {}}
    if suite.get("schema") != "qwen4-suite/v1":
        errors.append("schema must be 'qwen4-suite/v1'")
    tasks = suite.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        return {"ok": False, "errors": errors + ["tasks must be a non-empty list"], "stats": {}}

    ids = [t.get("id") for t in tasks if isinstance(t, dict)]
    for tid in ids:
        if not isinstance(tid, str):
            errors.append("task id missing/not string")
            continue
        if not re.match(r"^[UCSA]-(RU|EN)-\d{2}$", tid) and not (relaxed and tid.startswith("ST-")):
            errors.append(f"task id {tid!r} must match U|C|S|A-(RU|EN)-NN")
    if len(ids) != len(set(ids)):
        errors.append("task ids are not unique")
    seen = {i for i in ids if isinstance(i, str)}
    for i in range(1, len(tasks) + 1):
        pass

    by_lang, by_cat, by_type = {}, {}, {}
    lang_cat = {}
    for t in tasks:
        if not isinstance(t, dict):
            errors.append("task is not an object")
            continue
        tid = t.get("id", "?")
        lang, cat, typ = t.get("language"), t.get("category"), t.get("type")
        if lang not in ("ru", "en"):
            errors.append(f"{tid}: language must be ru|en")
        if cat not in CATEGORY_PREFIX:
            errors.append(f"{tid}: category must be understanding|coding|structured|analysis")
        if typ not in ("deterministic", "rubric"):
            errors.append(f"{tid}: type must be deterministic|rubric")
        if not isinstance(tid, str) or not tid:
            errors.append(f"{tid}: missing id")
        if lang in ("ru", "en") and cat in CATEGORY_PREFIX and isinstance(tid, str):
            if not relaxed or tid.startswith(("U-", "C-", "S-", "A-")):
                if tid[:1] != CATEGORY_PREFIX[cat] or tid[2:4] != lang.upper():
                    errors.append(f"{tid}: id prefix does not match category/language")
        by_lang[lang] = by_lang.get(lang, 0) + 1
        by_cat[cat] = by_cat.get(cat, 0) + 1
        by_type[typ] = by_type.get(typ, 0) + 1
        lang_cat[(lang, cat)] = lang_cat.get((lang, cat), 0) + 1
        for key in ("title", "what"):
            if not isinstance(t.get(key), str) or not t.get(key).strip():
                errors.append(f"{tid}: {key} must be a non-empty string")
        if not isinstance(t.get("weight"), (int, float)) or t.get("weight", 0) <= 0:
            errors.append(f"{tid}: weight must be a positive number")
        msgs = t.get("messages")
        if not isinstance(msgs, list) or len(msgs) < 2:
            errors.append(f"{tid}: messages must contain at least system+user")
        else:
            roles = [m.get("role") for m in msgs if isinstance(m, dict)]
            if "user" not in roles or "system" not in roles:
                errors.append(f"{tid}: messages must include system and user roles")
            for m in msgs:
                if not isinstance(m, dict) or not isinstance(m.get("content"), str) or not m.get("content").strip():
                    errors.append(f"{tid}: every message needs non-empty string content")
        if t.get("tools") is not None:
            tools = t.get("tools")
            if not isinstance(tools, list) or not tools:
                errors.append(f"{tid}: tools must be a non-empty list")
            else:
                for tl in tools:
                    fn = tl.get("function") if isinstance(tl, dict) else None
                    if tl.get("type") != "function" or not isinstance(fn, dict) or not fn.get("name") or not isinstance(fn.get("parameters"), dict):
                        errors.append(f"{tid}: invalid OpenAI tool definition")
        if typ == "deterministic":
            chk = t.get("check")
            if not isinstance(chk, dict) or chk.get("kind") not in CHECK_KINDS:
                errors.append(f"{tid}: deterministic task needs check.kind in {sorted(CHECK_KINDS)}")
            else:
                k = chk["kind"]
                if k == "exact" and not (chk.get("expected_any") or chk.get("expected") is not None):
                    errors.append(f"{tid}: exact check needs expected/expected_any")
                if k == "json_schema":
                    if not isinstance(chk.get("schema"), dict) or not isinstance(chk.get("expect", []), list):
                        errors.append(f"{tid}: json_schema needs schema object and expect list")
                if k == "tool_call" and not chk.get("expected_name"):
                    errors.append(f"{tid}: tool_call needs expected_name")
                if k == "code_tests":
                    if chk.get("response_format") not in ("code_block", "files_json"):
                        errors.append(f"{tid}: code_tests response_format must be code_block|files_json")
                    if not isinstance(chk.get("support_files"), dict) or not chk["support_files"]:
                        errors.append(f"{tid}: code_tests needs support_files")
                    if not isinstance(chk.get("run"), list) or not chk["run"]:
                        errors.append(f"{tid}: code_tests needs run command list")
                    if chk.get("response_format") == "files_json" and not chk.get("required_files"):
                        errors.append(f"{tid}: files_json needs required_files")
                if k == "csv" and not isinstance(chk.get("expected_rows"), list):
                    errors.append(f"{tid}: csv needs expected_rows")
                if k == "numeric" and not isinstance(chk.get("expected"), (int, float)):
                    errors.append(f"{tid}: numeric needs numeric expected")
                if k == "constraints" and not chk:
                    errors.append(f"{tid}: constraints check is empty")
        elif typ == "rubric":
            rub = t.get("rubric")
            if not isinstance(rub, dict):
                errors.append(f"{tid}: rubric task needs rubric object")
            else:
                if not isinstance(rub.get("instructions"), str) or not rub["instructions"].strip():
                    errors.append(f"{tid}: rubric.instructions missing")
                crit = rub.get("criteria")
                if not isinstance(crit, list) or not crit:
                    errors.append(f"{tid}: rubric.criteria must be a non-empty list")
                else:
                    cids = set()
                    for c in crit:
                        if not isinstance(c, dict) or not c.get("id") or c.get("id") in cids:
                            errors.append(f"{tid}: rubric criterion ids must be unique non-empty")
                            continue
                        cids.add(c["id"])
                        if not isinstance(c.get("weight"), (int, float)) or c["weight"] <= 0:
                            errors.append(f"{tid}: criterion {c.get('id')} weight must be positive")
                        anchors = c.get("anchors")
                        if not isinstance(anchors, dict) or any(not isinstance(anchors.get(str(i)), str) or not anchors[str(i)].strip() for i in (0, 1, 2)):
                            errors.append(f"{tid}: criterion {c.get('id')} needs anchors 0/1/2")
                        if not set(anchors or {}).issubset({"0", "1", "2"}):
                            errors.append(f"{tid}: criterion {c.get('id')} has unexpected anchor keys")
            if t.get("check") is not None:
                errors.append(f"{tid}: rubric task must not carry a deterministic check")
        else:
            pass
        if typ == "deterministic" and t.get("rubric") is not None:
            errors.append(f"{tid}: deterministic task must not carry a rubric")

    if not relaxed:
        if not (24 <= len(tasks) <= 32):
            errors.append(f"task count {len(tasks)} must be 24..32")
        for lang in ("ru", "en"):
            n = by_lang.get(lang, 0)
            if not (12 <= n <= 16):
                errors.append(f"{lang} task count {n} must be 12..16")
        if abs(by_lang.get("ru", 0) - by_lang.get("en", 0)) > 2:
            errors.append("RU/EN task counts are not balanced (|diff| > 2)")
        for cat in CATEGORY_PREFIX:
            n = by_cat.get(cat, 0)
            if not (6 <= n <= 10):
                errors.append(f"category {cat} count {n} must be 6..10")
            for lang in ("ru", "en"):
                if lang_cat.get((lang, cat), 0) < 3:
                    errors.append(f"{lang}/{cat} needs >= 3 tasks")
        det = by_type.get("deterministic", 0)
        rubn = by_type.get("rubric", 0)
        if not (8 <= det <= 24):
            errors.append(f"deterministic task count {det} must be 8..24")
        if rubn < 8:
            errors.append(f"rubric task count {rubn} must be >= 8")
        if det + rubn != len(tasks):
            errors.append("deterministic + rubric does not equal task count")

    # long context
    lc = suite.get("long_context")
    lc_stats = {}
    if not isinstance(lc, dict):
        errors.append("long_context section missing")
    else:
        if not relaxed:
            if lc.get("mandatory_contexts") != [4096, 32768, 262144]:
                errors.append("long_context.mandatory_contexts must be [4096, 32768, 262144]")
            if lc.get("exploratory_contexts") != [524288, 1048576]:
                errors.append("long_context.exploratory_contexts must be [524288, 1048576]")
        filler = lc.get("filler")
        if not isinstance(filler, dict) or not filler.get("ru") or not filler.get("en"):
            errors.append("long_context.filler must contain non-empty ru and en lists")
        else:
            for lang in ("ru", "en"):
                if not isinstance(filler[lang], list) or len(filler[lang]) < 3 or any(not isinstance(s, str) or not s.strip() for s in filler[lang]):
                    errors.append(f"long_context.filler.{lang} needs >= 3 non-empty strings")
        probes = lc.get("probes")
        if not isinstance(probes, list) or len(probes) < (2 if relaxed else 4):
            errors.append("long_context.probes too few")
        else:
            pids, plangs = set(), set()
            filler_text = " ".join((filler or {}).get("ru", []) + (filler or {}).get("en", []))
            for p in probes:
                pid = p.get("id")
                if not pid or pid in pids:
                    errors.append("long_context probe ids must be unique non-empty")
                pids.add(pid)
                if p.get("language") not in ("ru", "en"):
                    errors.append(f"probe {pid}: language must be ru|en")
                plangs.add(p.get("language"))
                if not isinstance(p.get("depth"), (int, float)) or not (0 <= p["depth"] <= 1):
                    errors.append(f"probe {pid}: depth must be in [0,1]")
                for key in ("needle", "needle_sentence", "question"):
                    if not isinstance(p.get(key), str) or not p[key].strip():
                        errors.append(f"probe {pid}: {key} missing")
                if p.get("needle") and p["needle"] in filler_text:
                    errors.append(f"probe {pid}: needle appears in filler")
            if not relaxed and plangs != {"ru", "en"}:
                errors.append("long_context probes must cover both ru and en")
            lc_stats = {"probes": len(probes), "pids": sorted(pids)}
        for pid in lc.get("exploratory_probe_ids", []):
            if pid not in {p.get("id") for p in probes or []}:
                errors.append(f"exploratory_probe_ids references unknown probe {pid}")
        if not isinstance(lc.get("reserve_tokens"), int) or lc["reserve_tokens"] <= 0:
            errors.append("long_context.reserve_tokens must be positive int")
        if not (0 < float(lc.get("fill_min_ratio", 0.9)) <= 1.0):
            errors.append("long_context.fill_min_ratio must be in (0,1]")
        if lc.get("probe_max_tokens") is not None and (not isinstance(lc["probe_max_tokens"], int) or lc["probe_max_tokens"] <= 0):
            errors.append("long_context.probe_max_tokens must be a positive integer")

    # performance
    perf = suite.get("performance")
    if not isinstance(perf, dict):
        errors.append("performance section missing")
    else:
        wc = perf.get("warm_contexts") or []
        if perf.get("cold_context") not in wc:
            errors.append("performance.cold_context must be in warm_contexts")
        for ctx in (lc or {}).get("mandatory_contexts", []):
            if ctx not in wc:
                errors.append(f"performance.warm_contexts missing mandatory ctx {ctx}")
        if not isinstance(perf.get("prompt"), str) or not perf["prompt"].strip():
            errors.append("performance.prompt missing")
        if perf.get("temperature") != 0:
            errors.append("performance.temperature must be 0")
        if not isinstance(perf.get("max_tokens"), int) or perf["max_tokens"] <= 0:
            errors.append("performance.max_tokens must be positive int")
        for k in ("warm_repeats", "cold_repeats"):
            if not isinstance(perf.get(k), int) or perf[k] < 1:
                errors.append(f"performance.{k} must be int >= 1")

    rp = suite.get("run_params")
    if not isinstance(rp, dict):
        errors.append("run_params section missing")
    else:
        if rp.get("temperature") != 0:
            errors.append("run_params.temperature must be 0")
        if not isinstance(rp.get("seed"), int):
            errors.append("run_params.seed must be int")
        if not isinstance(rp.get("quality_max_tokens"), int) or rp["quality_max_tokens"] <= 0:
            errors.append("run_params.quality_max_tokens must be positive int")
        if rp.get("stream_quality") is not False:
            errors.append("run_params.stream_quality must be false")

    sc = suite.get("scoring")
    if not isinstance(sc, dict):
        errors.append("scoring section missing")
    elif not relaxed:
        tw = sc.get("total_weights") or {}
        if sum(tw.values()) != 100:
            errors.append("scoring.total_weights must sum to 100")
        sw = (sc.get("speed") or {}).get("weights") or {}
        if abs(sum(sw.values()) - 1.0) > 1e-9:
            errors.append("scoring.speed.weights must sum to 1.0")
        if sc.get("quality", {}).get("gate_min") != 50:
            errors.append("scoring.quality.gate_min must be 50")
        if (sc.get("speed") or {}).get("component_min_ratio") != 0.90:
            errors.append("scoring.speed.component_min_ratio must be 0.90")
        if sc.get("verified_max_context", {}).get("scores") != {"262144": 70, "524288": 85, "1048576": 100}:
            errors.append("scoring.verified_max_context.scores mismatch")
        if (sc.get("tie") or {}).get("challenger_min_over_current") != 5:
            errors.append("scoring.tie.challenger_min_over_current must be 5")

    res = suite.get("resources")
    if not isinstance(res, dict) or not isinstance(res.get("interval_s"), (int, float)) or res["interval_s"] <= 0:
        errors.append("resources.interval_s must be positive")

    stats = {
        "tasks": len(tasks), "by_language": by_lang, "by_category": by_cat, "by_type": by_type,
        "language_category": {f"{k[0]}/{k[1]}": v for k, v in sorted(lang_cat.items())},
        "rubric_criteria": sum(len((t.get("rubric") or {}).get("criteria", [])) for t in tasks if isinstance(t, dict) and t.get("type") == "rubric"),
        "long_context": lc_stats,
    }
    return {"ok": not errors, "errors": errors, "stats": stats}


def load_suite(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_targets(path):
    data = read_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("targets"), dict):
        raise SystemExit(f"targets file invalid or missing: {path}")
    return data


# ---------------------------------------------------------------------------
# system probes (read-only)
# ---------------------------------------------------------------------------
def _run_text(cmd, timeout=6.0):
    r = run_cmd(cmd, timeout=timeout)
    return r["stdout"] if r["rc"] == 0 else ""


def parse_swap_used_mib(text):
    m = re.search(r"used\s*=\s*([0-9.]+)\s*([MG])", text or "")
    if not m:
        return None
    val = float(m.group(1))
    return val * (1024.0 if m.group(2) == "G" else 1.0)


def parse_vm_stat(text):
    vals = {}
    page = 16384
    m = re.search(r"page size of (\d+) bytes", text or "")
    if m:
        page = int(m.group(1))
    for key, name in (("free", "Pages free"), ("speculative", "Pages speculative"), ("inactive", "Pages inactive"),
                      ("wired", "Pages wired down"), ("compressed", "Pages occupied by compressor"), ("purgeable", "Pages purgeable")):
        mm = re.search(rf"^{name}:\s+([0-9]+)", text or "", re.M)
        if mm:
            vals[key] = int(mm.group(1)) * page / 1048576.0
    return page, vals


def parse_memfree_pct(text):
    m = re.search(r"System-wide memory free percentage:\s*(\d+)%", text or "")
    return float(m.group(1)) if m else None


_METAL_CACHE = None


def metal_info():
    """Metal device budget only (read-only); does not report system-wide GPU usage."""
    global _METAL_CACHE
    if _METAL_CACHE is not None:
        return dict(_METAL_CACHE)
    info = {"available": False, "recommended_max_working_set_mib": None,
            "note": "Device budget only; no read-only API for system-wide GPU usage without sudo."}
    try:
        objc_path = ctypes.util.find_library("objc")
        metal_path = ctypes.util.find_library("Metal")
        if not objc_path or not metal_path:
            raise RuntimeError("objc/Metal framework not found")
        objc = ctypes.CDLL(objc_path)
        metal = ctypes.CDLL(metal_path)
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]

        def sel(name):
            return int(objc.sel_registerName(name.encode()))

        create = metal.MTLCreateSystemDefaultDevice
        create.restype = ctypes.c_void_p
        create.argtypes = []
        dev = create()
        if not dev:
            raise RuntimeError("MTLCreateSystemDefaultDevice returned nil")
        msg = objc.objc_msgSend
        msg.restype = ctypes.c_uint64
        msg.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        recommended = int(msg(dev, sel("recommendedMaxWorkingSetSize")))
        info.update({"available": True, "recommended_max_working_set_bytes": recommended,
                     "recommended_max_working_set_mib": round(recommended / 1024.0 / 1024.0, 1)})
    except Exception as exc:  # noqa: BLE001
        info["error"] = f"{type(exc).__name__}: {exc}"
    _METAL_CACHE = info
    return dict(info)


def ps_processes():
    res = run_cmd(["ps", "-axo", "pid=,ppid=,pgid=,rss=,pcpu=,args="], timeout=8)
    procs = []
    if res["rc"] != 0:
        return procs
    for line in res["stdout"].splitlines():
        parts = line.strip().split(None, 5)
        if len(parts) < 6:
            continue
        try:
            pid, ppid, pgid = int(parts[0]), int(parts[1]), int(parts[2])
            rss = float(parts[3])
            pcpu = float(parts[4])
        except ValueError:
            continue
        procs.append({"pid": pid, "ppid": ppid, "pgid": pgid, "rss_mib": rss / 1024.0, "pcpu": pcpu, "args": parts[5]})
    return procs


def matched_processes(patterns):
    if not patterns:
        return []
    regs = [re.compile(p) for p in patterns]
    me = os.getpid()
    out = []
    for p in ps_processes():
        if p["pid"] == me:
            continue
        if any(r.search(p["args"]) for r in regs):
            out.append(p)
    return out


def parse_footprint_mib(stdout):
    """Parse macOS `footprint -p PID -f bytes` output: `Footprint: 51446432 B (...)`.

    macOS prints `<value> <B|KB|MB|GB>`, not `<value> bytes`. Conversion:
    B -> MiB (/1048576), KB -> MiB (/1024), MB -> MiB (x1), GB -> MiB (x1024).
    Returns MiB (float) or None.
    """
    m = re.search(r"Footprint:\s+([\d.]+)\s*([KMG]?)B\b", stdout or "")
    if not m:
        return None
    try:
        v = float(m.group(1))
    except ValueError:
        return None
    unit = m.group(2)
    if unit == "":
        return v / 1048576.0
    if unit == "K":
        return v / 1024.0
    if unit == "M":
        return v
    if unit == "G":
        return v * 1024.0
    return None


def footprint_mib(pid):
    res = run_cmd(["footprint", "-p", str(pid), "-f", "bytes"], timeout=20)
    if res["rc"] != 0:
        return None
    return parse_footprint_mib(res["stdout"])


def disk_free_gib(path):
    res = run_cmd(["df", "-k", path], timeout=8)
    if res["rc"] != 0:
        return None
    lines = [l for l in res["stdout"].splitlines() if l.strip()]
    if len(lines) < 2:
        return None
    parts = lines[1].split()
    try:
        return round(float(parts[3]) / 1024.0 / 1024.0, 2)
    except (IndexError, ValueError):
        return None


def du_mib(path):
    if not os.path.exists(path):
        return None
    res = run_cmd(["du", "-sk", path], timeout=600)
    if res["rc"] != 0:
        return None
    try:
        return round(float(res["stdout"].split()[0]) / 1024.0, 1)
    except (IndexError, ValueError):
        return None


class ResourceSampler(threading.Thread):
    """Samples resources every interval_s; sets abort on T-08 stop thresholds."""

    def __init__(self, interval_s, patterns, out_path, stop_cfg=None, timeout_s=30):
        super().__init__(daemon=True, name="qwen4-resources")
        self.interval_s = float(interval_s)
        self.patterns = patterns or []
        self.out_path = out_path
        self.stop_cfg = stop_cfg or {}
        self.stop_event = threading.Event()
        self.abort = threading.Event()
        self.samples = []
        self.triggers = []
        self.finalized = False
        self._timeout_s = timeout_s
        self.metal = metal_info()
        self.baseline_swap_mib = self._swap_mib()
        self.peak = {"rss_mib": 0.0, "footprint_mib": 0.0, "swap_delta_mib": 0.0, "cpu_pct_matched": 0.0,
                     "max_pressure_level": None, "min_free_mib": None, "min_available_mib": None, "max_loadavg_1m": None}
        self._init_stop_state()
        self._fh = None

    def _init_stop_state(self):
        """A-14 (2026-12-29) persistence state for resource stop rules."""
        self._persist = {"available": 0, "swap": 0, "memfree": 0, "pressure": 0}
        self.pressure_warning_samples = 0
        self.pressure_critical_samples = 0
        self.pressure_warning_max = None

    @staticmethod
    def _swap_mib():
        return parse_swap_used_mib(_run_text(["sysctl", "-n", "vm.swapusage"]))

    def sample_once(self):
        s = {"ts": now_iso(), "monotonic_s": round(time.monotonic(), 3)}
        try:
            page, vm = parse_vm_stat(_run_text(["vm_stat"]))
            s["free_mib"] = round((vm.get("free", 0.0) + vm.get("speculative", 0.0)), 1) if vm else None
            s["available_mib"] = round((vm.get("free", 0.0) + vm.get("speculative", 0.0) + vm.get("inactive", 0.0)), 1) if vm else None
            s["wired_mib"] = round(vm.get("wired", 0.0), 1) if vm else None
            s["compressed_mib"] = round(vm.get("compressed", 0.0), 1) if vm else None
        except Exception as exc:  # noqa: BLE001
            s["vm_error"] = f"{type(exc).__name__}: {exc}"
        swap = self._swap_mib()
        s["swap_used_mib"] = round(swap, 1) if swap is not None else None
        s["swap_delta_mib"] = round(swap - self.baseline_swap_mib, 1) if (swap is not None and self.baseline_swap_mib is not None) else None
        try:
            out = _run_text(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"])
            lvl = int(out.strip()) if out.strip() else None
            s["pressure_level"] = lvl
            s["pressure_name"] = {1: "normal", 2: "warning", 4: "critical"}.get(lvl)
        except Exception:  # noqa: BLE001
            s["pressure_level"] = None
        if s.get("pressure_level") is None:
            s["memfree_pct"] = parse_memfree_pct(_run_text(["memory_pressure", "-Q"]))
        else:
            s["memfree_pct"] = None
        try:
            la = os.getloadavg()
            s["loadavg"] = [round(x, 2) for x in la]
        except Exception:  # noqa: BLE001
            s["loadavg"] = None
        procs = matched_processes(self.patterns)
        s["matched_process_count"] = len(procs)
        s["rss_mib"] = round(sum(p["rss_mib"] for p in procs), 1)
        s["cpu_pct_matched"] = round(sum(p["pcpu"] for p in procs), 1)
        fps = []
        for p in procs[:8]:
            fp = footprint_mib(p["pid"])
            if fp is not None:
                fps.append(fp)
        s["footprint_mib"] = round(sum(fps), 1) if fps else None
        s["metal_budget_mib"] = self.metal.get("recommended_max_working_set_mib")
        s["triggers"] = self._triggers(s)
        return s

    def _triggers(self, s):
        """Evaluate T-08 stop rules as amended by A-13 + A-14 (2026-12-29).

        * ALL memory stop rules require `persistence_samples` consecutive
          samples (default 3; 2 s sampling => ~6 s sustained breach):
            - available_mib = free+speculative+inactive < min_available_mib
            - swap_delta_mib > threshold
            - pressure_level >= 4 (critical)  [A-17: no longer immediate]
            - memfree_pct fallback < threshold (when pressure sysctl unavailable)
        * pressure_level >= 2 (warning/critical) is recorded in
          pressure_warning_samples / pressure_warning_max; >=4 also in
          pressure_critical_samples; a single transient p4 sample does NOT stop.
        * One-heavy/preflight checks live outside this sampler and stay immediate.
        * free_mib stays diagnostic only. `free_mib` in the stop config is still
          accepted as an alias for the available threshold so older configs work.
        """
        t = []
        cfg = self.stop_cfg
        if not cfg:
            return t
        if not hasattr(self, "_persist"):
            self._init_stop_state()
        persist = max(1, int(cfg.get("persistence_samples", 3) or 3))

        def persisted(key, breached, message):
            if breached:
                self._persist[key] = self._persist.get(key, 0) + 1
                if self._persist[key] >= persist:
                    t.append(message + f" (persisted {self._persist[key]} samples, threshold {persist})")
            else:
                self._persist[key] = 0

        swap_thr = cfg.get("swap_delta_mib")
        if swap_thr is not None and s.get("swap_delta_mib") is not None:
            persisted("swap", s["swap_delta_mib"] > swap_thr,
                      f"swap_delta_mib {s['swap_delta_mib']} > {swap_thr}")

        avail_threshold = cfg.get("min_available_mib", cfg.get("free_mib"))
        if avail_threshold is not None and s.get("available_mib") is not None:
            persisted("available", s["available_mib"] < avail_threshold,
                      f"available_mib {s['available_mib']} < {avail_threshold}")

        level = s.get("pressure_level")
        if level is not None:
            critical_thr = cfg.get("pressure_level", 4)
            if level >= 2:
                self.pressure_warning_samples += 1
                self.pressure_warning_max = level if self.pressure_warning_max is None else max(self.pressure_warning_max, level)
            if level >= (critical_thr if critical_thr is not None else 4):
                self.pressure_critical_samples += 1
            if critical_thr is not None:
                # A-17 (2026-12-29): pressure >= 4 also needs
                # `persistence_samples` consecutive samples, like every other
                # memory stop rule. A single transient p4 sample must not stop.
                persisted("pressure", level >= critical_thr,
                          f"pressure_level {level} >= {critical_thr}")
            else:
                self._persist["pressure"] = 0
        else:
            self._persist["pressure"] = 0
        if level is None and cfg.get("memfree_pct_fallback") is not None and s.get("memfree_pct") is not None:
            persisted("memfree", s["memfree_pct"] < cfg["memfree_pct_fallback"],
                      f"memfree_pct {s['memfree_pct']} < {cfg['memfree_pct_fallback']}")
        return t

    def run(self):
        try:
            self._fh = open(self.out_path, "a", encoding="utf-8")
        except OSError:
            self._fh = None
        while not self.stop_event.is_set():
            s = self.sample_once()
            self._record(s)
            if s["triggers"]:
                self.abort.set()
                self.triggers = s["triggers"]
                self.stop_event.set()
                break
            self.stop_event.wait(self.interval_s)
        self._finalize()

    def _record(self, s):
        self.samples.append(s)
        line = json.dumps(s, ensure_ascii=False)
        if self._fh:
            self._fh.write(line + "\n")
            self._fh.flush()
        p = self.peak
        p["rss_mib"] = max(p["rss_mib"] or 0.0, s.get("rss_mib") or 0.0)
        p["footprint_mib"] = max(p["footprint_mib"] or 0.0, s.get("footprint_mib") or 0.0)
        p["swap_delta_mib"] = max(p["swap_delta_mib"] or 0.0, s.get("swap_delta_mib") or 0.0)
        p["cpu_pct_matched"] = max(p["cpu_pct_matched"] or 0.0, s.get("cpu_pct_matched") or 0.0)
        if s.get("pressure_level") is not None:
            p["max_pressure_level"] = max(p["max_pressure_level"] or 0, s["pressure_level"])
        if s.get("free_mib") is not None:
            p["min_free_mib"] = s["free_mib"] if p["min_free_mib"] is None else min(p["min_free_mib"], s["free_mib"])
        if s.get("available_mib") is not None:
            p["min_available_mib"] = s["available_mib"] if p["min_available_mib"] is None else min(p["min_available_mib"], s["available_mib"])
        if s.get("loadavg"):
            p["max_loadavg_1m"] = max(p["max_loadavg_1m"] or 0.0, s["loadavg"][0])

    def _finalize(self):
        if self.finalized:
            return
        self.finalized = True
        if self._fh:
            try:
                self._fh.flush()
                self._fh.close()
            except Exception:  # noqa: BLE001
                pass
            self._fh = None

    def final_sample(self):
        try:
            s = self.sample_once()
            self._record(s)
            if s["triggers"] and not self.abort.is_set():
                self.abort.set()
                self.triggers = s["triggers"]
        except Exception:  # noqa: BLE001
            pass

    def stop(self, final=True):
        self.stop_event.set()
        if self.is_alive():
            self.join(timeout=self._timeout_s + 10)
        if final:
            self.final_sample()
        self._finalize()


# ---------------------------------------------------------------------------
# OpenAI-compatible client
# ---------------------------------------------------------------------------
class AbortError(Exception):
    pass


class Client:
    def __init__(self, base_url, model, api_key_env=None, api_key=None, chat_path="/chat/completions",
                 total_timeout_s=3600, idle_timeout_s=300, include_usage=True, sampler=None, allow_non_loopback=False):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.chat_path = chat_path if chat_path.startswith("/") else "/" + chat_path
        self.total_timeout_s = float(total_timeout_s)
        self.idle_timeout_s = float(idle_timeout_s)
        self.include_usage = include_usage
        self.sampler = sampler
        self.allow_non_loopback = allow_non_loopback
        self.api_key = api_key or (os.environ.get(api_key_env) if api_key_env else None)
        if not api_key_env and api_key is None:
            self.api_key = None
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _check_url(self, url):
        if not self.allow_non_loopback and not is_loopback(url):
            raise ValueError(f"refusing non-loopback URL (use --allow-non-loopback to override): {url}")

    def _raise_if_aborted(self):
        if self.sampler is not None and self.sampler.abort.is_set():
            raise AbortError("stop rule: " + "; ".join(self.sampler.triggers or ["sampler abort"]))

    def chat(self, messages, *, tools=None, temperature=0.0, seed=42, max_tokens=2048, stream=False,
             send_seed=True, timeout=None):
        self._raise_if_aborted()
        url = self.base_url + self.chat_path
        self._check_url(url)
        payload = {"model": self.model, "messages": messages, "temperature": temperature, "max_tokens": int(max_tokens), "stream": bool(stream)}
        if send_seed:
            payload["seed"] = int(seed)
        if tools:
            payload["tools"] = tools
        if stream and self.include_usage:
            payload["stream_options"] = {"include_usage": True}
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream" if stream else "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        t0 = time.monotonic()
        rec = {"ok": False, "error": None, "http_status": None, "t0_iso": now_iso(), "ttft_s": None, "first_content_s": None,
               "total_s": None, "text": "", "reasoning_chars": 0, "tool_calls": [], "finish_reason": None,
               "prompt_tokens": None, "completion_tokens": None, "decode_tok_s": None, "decode_method": "none",
               "stream": bool(stream), "chunks": 0}
        try:
            self._raise_if_aborted()
            resp = self._opener.open(req, timeout=(timeout or self.total_timeout_s))
            rec["http_status"] = getattr(resp, "status", None)
            if not stream:
                body = resp.read().decode("utf-8", "replace")
                end = time.monotonic()
                try:
                    obj = json.loads(body)
                except json.JSONDecodeError:
                    rec["error"] = f"non-JSON response: {body[:200]}"
                    rec["total_s"] = round(end - t0, 3)
                    return rec
                if isinstance(obj, dict) and obj.get("error"):
                    rec["error"] = str(obj.get("error"))[:500]
                    rec["total_s"] = round(end - t0, 3)
                    return rec
                choice = (obj.get("choices") or [{}])[0]
                msg = choice.get("message") or {}
                rec["text"] = msg.get("content") if isinstance(msg.get("content"), str) else ""
                rec["reasoning_chars"] = len(msg.get("reasoning_content") or msg.get("reasoning") or "")
                for tc in msg.get("tool_calls") or []:
                    fn = tc.get("function") or {}
                    rec["tool_calls"].append({"id": tc.get("id"), "name": fn.get("name"),
                                              "arguments": fn.get("arguments") if isinstance(fn.get("arguments"), str) else json.dumps(fn.get("arguments") or {})})
                rec["finish_reason"] = choice.get("finish_reason")
                usage = obj.get("usage") or {}
                rec["prompt_tokens"] = usage.get("prompt_tokens", usage.get("prompt_eval_count"))
                rec["completion_tokens"] = usage.get("completion_tokens", usage.get("eval_count"))
                rec["ttft_s"] = round(end - t0, 3)
                rec["first_content_s"] = rec["ttft_s"]
                rec["total_s"] = round(end - t0, 3)
                if rec["completion_tokens"] is not None and end > t0:
                    rec["decode_tok_s"] = round(float(rec["completion_tokens"]) / (end - t0), 3)
                    rec["decode_method"] = "usage_over_total_nonstream"
                rec["ok"] = True
                return rec
            # ---- streaming (SSE) ----
            first_any = None
            first_content = None
            last_event = time.monotonic()
            text_parts, reasoning_parts = [], []
            tool_acc = {}
            usage = {}
            finish_reason = None
            token_events = 0
            for raw in resp:
                now = time.monotonic()
                self._raise_if_aborted()
                if now - t0 > self.total_timeout_s:
                    raise AbortError(f"total request timeout {self.total_timeout_s}s")
                try:
                    line = raw.decode("utf-8", "replace").strip()
                except Exception:  # noqa: BLE001
                    continue
                if not line:
                    continue
                last_event = now
                if now - last_event > self.idle_timeout_s:
                    raise AbortError(f"stream idle >{self.idle_timeout_s}s")
                if line.startswith(":") or line.startswith("event:") or line.startswith("id:") or line.startswith("retry:"):
                    continue
                if not line.startswith("data:"):
                    continue
                data_s = line[5:].strip()
                if data_s == "[DONE]":
                    break
                try:
                    obj = json.loads(data_s)
                except json.JSONDecodeError:
                    continue
                if isinstance(obj, dict) and obj.get("error"):
                    rec["error"] = str(obj["error"])[:500]
                    break
                if isinstance(obj, dict) and obj.get("usage"):
                    usage = obj["usage"] or {}
                for ch in (obj.get("choices") or []) if isinstance(obj, dict) else []:
                    if ch.get("finish_reason"):
                        finish_reason = ch.get("finish_reason")
                    delta = ch.get("delta") or {}
                    if not isinstance(delta, dict):
                        continue
                    content = delta.get("content")
                    reasoning = delta.get("reasoning_content") if delta.get("reasoning_content") is not None else delta.get("reasoning")
                    tcs = delta.get("tool_calls") or []
                    if (content or reasoning or tcs) and first_any is None:
                        first_any = now
                        rec["ttft_s"] = round(first_any - t0, 3)
                    if content:
                        if first_content is None:
                            first_content = now
                            rec["first_content_s"] = round(first_content - t0, 3)
                        text_parts.append(content)
                        token_events += 1
                        rec["chunks"] += 1
                    if reasoning:
                        reasoning_parts.append(str(reasoning))
                        token_events += 1
                        rec["chunks"] += 1
                    for tc in tcs:
                        idx = tc.get("index", 0)
                        slot = tool_acc.setdefault(idx, {"id": None, "name": None, "arguments": ""})
                        if tc.get("id"):
                            slot["id"] = tc["id"]
                        fn = tc.get("function") or {}
                        if fn.get("name"):
                            slot["name"] = fn.get("name")
                        if fn.get("arguments"):
                            slot["arguments"] += str(fn["arguments"])
                        if first_content is None:
                            first_content = now
                            rec["first_content_s"] = round(first_content - t0, 3)
                # enforce idle timeout, checked before next line read
                if time.monotonic() - last_event > self.idle_timeout_s:
                    raise AbortError(f"stream idle >{self.idle_timeout_s}s")
            end = time.monotonic()
            rec["text"] = "".join(text_parts)
            rec["reasoning_chars"] = sum(len(x) for x in reasoning_parts)
            rec["tool_calls"] = [{"id": v["id"], "name": v["name"], "arguments": v["arguments"]} for _, v in sorted(tool_acc.items())]
            rec["finish_reason"] = finish_reason
            rec["prompt_tokens"] = usage.get("prompt_tokens", usage.get("prompt_eval_count"))
            rec["completion_tokens"] = usage.get("completion_tokens", usage.get("eval_count"))
            if rec["completion_tokens"] is None:
                rec["completion_tokens"] = token_events
                rec["decode_method"] = "delta_event_count"
            else:
                rec["decode_method"] = "usage"
            if first_any is not None and end > first_any and rec["completion_tokens"]:
                rec["decode_tok_s"] = round(float(rec["completion_tokens"]) / (end - first_any), 3)
            rec["total_s"] = round(end - t0, 3)
            rec["ok"] = rec["error"] is None and bool(obj_has_choices(rec, finish_reason, text_parts, tool_acc))
            if rec["error"] is None and not rec["ok"]:
                rec["error"] = "empty stream (no choices/content)"
            return rec
        except AbortError:
            rec["total_s"] = round(time.monotonic() - t0, 3)
            raise
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read().decode("utf-8", "replace")[:400]
            except Exception:  # noqa: BLE001
                body = ""
            rec["http_status"] = exc.code
            rec["error"] = f"HTTP {exc.code}: {body}"
            rec["total_s"] = round(time.monotonic() - t0, 3)
            return rec
        except Exception as exc:  # noqa: BLE001
            rec["error"] = f"{type(exc).__name__}: {exc}"
            rec["total_s"] = round(time.monotonic() - t0, 3)
            return rec


def obj_has_choices(rec, finish_reason, text_parts, tool_acc):
    if finish_reason is not None:
        return True
    return bool(text_parts or tool_acc)


# ---------------------------------------------------------------------------
# deterministic checks
# ---------------------------------------------------------------------------
def extract_json(text, strict=False):
    if text is None:
        return None, "empty response"
    s = text.strip()
    if strict:
        try:
            return json.loads(s), None
        except Exception as exc:  # noqa: BLE001
            return None, f"invalid JSON: {exc}"
    # lenient: fenced block first
    m = re.search(r"```(?:json)?\s*\n?(.*?)```", s, re.S)
    if m:
        try:
            return json.loads(m.group(1).strip()), None
        except Exception:  # noqa: BLE001
            pass
    try:
        return json.loads(s), None
    except Exception:  # noqa: BLE001
        pass
    dec = json.JSONDecoder()
    for i, ch in enumerate(s):
        if ch in "[{":
            try:
                obj, _ = dec.raw_decode(s[i:])
                return obj, None
            except Exception:  # noqa: BLE001
                continue
    return None, "no JSON found"


def schema_errors(value, schema, path="$"):
    errs = []
    if not isinstance(schema, dict):
        return errs
    t = schema.get("type")
    if t is not None:
        ok = {
            "object": isinstance(value, dict), "array": isinstance(value, list), "string": isinstance(value, str),
            "integer": isinstance(value, int) and not isinstance(value, bool),
            "number": isinstance(value, (int, float)) and not isinstance(value, bool),
            "boolean": isinstance(value, bool), "null": value is None,
        }.get(t, True)
        if not ok:
            return [f"{path}: expected {t}, got {type(value).__name__}"]
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{path}: {value!r} not in enum")
    if "const" in schema and value != schema["const"]:
        errs.append(f"{path}: must equal const {schema['const']!r}")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errs.append(f"{path}: shorter than minLength")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errs.append(f"{path}: longer than maxLength")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errs.append(f"{path}: does not match pattern {schema['pattern']!r}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errs.append(f"{path}: below minimum")
        if "maximum" in schema and value > schema["maximum"]:
            errs.append(f"{path}: above maximum")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errs.append(f"{path}: fewer than minItems")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errs.append(f"{path}: more than maxItems")
        if isinstance(schema.get("items"), dict):
            for i, v in enumerate(value):
                errs.extend(schema_errors(v, schema["items"], f"{path}[{i}]"))
    if isinstance(value, dict):
        for req in schema.get("required", []):
            if req not in value:
                errs.append(f"{path}: missing required {req!r}")
        props = schema.get("properties") or {}
        if schema.get("additionalProperties") is False:
            for k in value:
                if k not in props:
                    errs.append(f"{path}: unexpected property {k!r}")
        for k, sub in props.items():
            if k in value:
                errs.extend(schema_errors(value[k], sub, f"{path}.{k}"))
    return errs


def get_path(obj, path):
    cur = obj
    if path in ("", "$"):
        return cur
    tokens = re.findall(r"[^.\[\]]+|\[\d+\]", path)
    for tok in tokens:
        if tok.startswith("["):
            idx = int(tok[1:-1])
            if not isinstance(cur, list) or idx >= len(cur):
                raise KeyError(path)
            cur = cur[idx]
        else:
            if not isinstance(cur, dict) or tok not in cur:
                raise KeyError(path)
            cur = cur[tok]
    return cur


def expect_op(actual, op, value):
    if op == "equals":
        return approx_equal(actual, value)
    if op == "in":
        return any(approx_equal(actual, v) for v in value)
    if op == "icontains":
        return isinstance(actual, str) and str(value).lower() in actual.lower()
    if op == "contains":
        return isinstance(actual, str) and str(value) in actual
    if op == "contains_any":
        return isinstance(actual, str) and any(str(v) in actual for v in value)
    if op == "list_contains_ci":
        return isinstance(actual, list) and any(isinstance(x, (str, int, float)) and (str(x).strip().lower() == str(value).lower() or str(value).lower() in str(x).lower()) for x in actual)
    if op == "gte":
        return isinstance(actual, (int, float)) and actual >= value
    if op == "lte":
        return isinstance(actual, (int, float)) and actual <= value
    raise ValueError(f"unknown expect op {op}")


def normalize_text(s, mode="plain"):
    s = (s or "").strip()
    s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
    s = re.sub(r"```$", "", s).strip()
    if mode == "time":
        s = s.replace(".", ":")
    if mode == "strip":
        return s.strip(" \t\r\n\"'`.,;:!?()[]{}")
    return s.strip(" \t\r\n\"'`.").lower()


def check_exact(check, text):
    raw = text or ""
    if check.get("extract_regex"):
        m = re.search(check["extract_regex"], raw, re.I | re.S)
        if not m:
            return False, "expected pattern not found in response"
        got = m.group(1)
    else:
        got = raw
    mode = check.get("normalize", "plain")
    exp = check.get("expected_any") or [check.get("expected")]
    norm_got = normalize_text(got, mode)
    for e in exp:
        if norm_got == normalize_text(str(e), mode):
            return True, f"matched {e!r}"
    return False, f"got {got[:120]!r}, expected one of {exp!r}"


def check_constraints(check, text):
    raw = (text or "").strip()
    lines = [l for l in raw.splitlines() if l.strip()]
    errs = []
    if check.get("exact_lines") is not None and len(lines) != check["exact_lines"]:
        errs.append(f"expected {check['exact_lines']} non-empty lines, got {len(lines)}")
    prefix = check.get("line_prefix")
    for i, line in enumerate(lines):
        if prefix and not line.startswith(prefix):
            errs.append(f"line {i+1} missing prefix {prefix!r}")
        content = line[len(prefix):] if prefix and line.startswith(prefix) else line
        if check.get("max_words_per_line") is not None:
            words = content.split()
            if len(words) > check["max_words_per_line"]:
                errs.append(f"line {i+1} has {len(words)} words > {check['max_words_per_line']}")
        if check.get("allowed_line_regex") and not re.match(check["allowed_line_regex"], line):
            errs.append(f"line {i+1} uses characters outside the allowed set")
    for rx in check.get("forbid_regex", []):
        if re.search(rx, raw):
            errs.append(f"forbidden pattern found: {rx!r}")
    return (not errs), ("; ".join(errs) if errs else "constraints satisfied")


def extract_code_block(text):
    raw = text or ""
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", raw, re.S)
    if m:
        return m.group(1).strip(), True
    return raw.strip(), False


def safe_child(base, name):
    name = os.path.basename(str(name))
    if not name or name in (".", ".."):
        raise ValueError(f"unsafe file name {name!r}")
    return os.path.join(base, name)


def check_code_tests(check, text):
    if check.get("response_format") == "files_json":
        obj, err = extract_json(text, strict=False)
        if err:
            return False, err
        files = obj.get("files") if isinstance(obj, dict) else None
        if not isinstance(files, dict):
            return False, "response JSON has no 'files' object"
        got_files = {}
        for req in check.get("required_files", []):
            if not isinstance(files.get(req), str) or not files[req].strip():
                return False, f"missing/empty file {req!r} in files JSON"
            got_files[req] = files[req]
        leak = [req for req in got_files if os.path.basename(req) != req]
        if leak:
            return False, f"file names must be plain basenames: {leak}"
    else:
        code, fenced = extract_code_block(text)
        if not code or "def " not in code:
            return False, "no Python code block/function found"
        got_files = {check["target_file"]: code}
    tmp = tempfile.mkdtemp(prefix="qwen4-check-")
    try:
        for name, content in got_files.items():
            with open(safe_child(tmp, name), "w", encoding="utf-8") as fh:
                fh.write(content)
        for name, content in (check.get("support_files") or {}).items():
            with open(safe_child(tmp, name), "w", encoding="utf-8") as fh:
                fh.write(content)
        cmd = [sys.executable if c == "python3" else c for c in check["run"]]
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": tmp, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
        timeout = float(check.get("timeout_s", 10))

        def _limits():
            try:
                import resource
                resource.setrlimit(resource.RLIMIT_CPU, (int(timeout) + 1, int(timeout) + 2))
                resource.setrlimit(resource.RLIMIT_AS, (2 * 1024 ** 3, 2 * 1024 ** 3))
            except Exception:  # noqa: BLE001
                pass

        try:
            r = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=timeout, env=env, preexec_fn=_limits)
        except subprocess.TimeoutExpired:
            return False, f"tests timed out after {timeout}s"
        detail = {"rc": r.returncode, "stdout_tail": (r.stdout or "")[-400:], "stderr_tail": (r.stderr or "")[-600:]}
        ok = r.returncode == 0 and "PASS" in (r.stdout or "")
        return ok, json.dumps(detail, ensure_ascii=False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def check_json_schema(check, text):
    obj, err = extract_json(text, strict=bool(check.get("strict_json")))
    if err:
        return False, err
    errs = schema_errors(obj, check.get("schema") or {})
    for e in check.get("expect", []):
        try:
            actual = get_path(obj, e["path"])
        except KeyError:
            errs.append(f"path {e['path']} missing")
            continue
        try:
            if not expect_op(actual, e.get("op", "equals"), e.get("value")):
                errs.append(f"{e['path']} = {actual!r}, expected {e.get('op')} {e.get('value')!r}")
        except Exception as exc:  # noqa: BLE001
            errs.append(f"{e['path']}: {exc}")
    raw = text or ""
    for sub in check.get("forbid_response_substrings", []):
        if sub in raw:
            errs.append(f"forbidden substring in response: {sub!r}")
    return (not errs), ("; ".join(errs) if errs else "schema and expectations satisfied")


def check_tool_call(check, rec):
    calls = rec.get("tool_calls") or []
    if not calls:
        return False, "no tool_calls in response"
    candidates = [c for c in calls if c.get("name") == check.get("expected_name")]
    if not candidates:
        return False, f"expected tool {check.get('expected_name')!r}, got {[c.get('name') for c in calls]}"
    details = []
    for c in candidates:
        try:
            args = json.loads(c.get("arguments") or "{}")
        except Exception as exc:  # noqa: BLE001
            details.append(f"invalid args JSON: {exc}")
            continue
        if not isinstance(args, dict):
            details.append("args is not an object")
            continue
        errs = []
        for exp in check.get("args_expect", []):
            key = exp["key"]
            if key not in args:
                errs.append(f"missing arg {key!r}")
                continue
            if not expect_op(args.get(key), exp.get("op", "equals"), exp.get("value")):
                errs.append(f"arg {key}={args.get(key)!r} fails {exp.get('op')} {exp.get('value')!r}")
        if not errs:
            return True, f"tool call {c.get('name')} args ok: {json.dumps(args, ensure_ascii=False)[:300]}"
        details.extend(errs)
    return False, "; ".join(details) or "no matching tool call"


def check_csv(check, text):
    raw = (text or "").strip()
    errs = []
    for sub in check.get("forbid_response_substrings", []):
        if sub in raw:
            errs.append(f"forbidden substring in response: {sub!r}")
    rows = [r for r in csv.reader(io.StringIO(raw)) if any(c.strip() for c in r)]
    if rows != check.get("expected_rows"):
        errs.append(f"CSV rows mismatch: got {rows!r}")
    return (not errs), ("; ".join(errs) if errs else "CSV rows match")


def check_numeric(check, text):
    raw = (text or "").replace(",", ".")
    nums = re.findall(r"-?\d+(?:\.\d+)?", raw)
    if not nums:
        return False, "no number found in response"
    got = float(nums[-1] if check.get("extract") == "last" else nums[0])
    exp = float(check["expected"])
    tol = float(check.get("tolerance", 0.0))
    if abs(got - exp) <= tol:
        return True, f"number {got} within {tol} of {exp}"
    return False, f"number {got} not within {tol} of {exp}"


def run_deterministic_check(check, rec):
    kind = check.get("kind")
    try:
        if kind == "exact":
            return check_exact(check, rec.get("text", ""))
        if kind == "constraints":
            return check_constraints(check, rec.get("text", ""))
        if kind == "json_schema":
            return check_json_schema(check, rec.get("text", ""))
        if kind == "code_tests":
            return check_code_tests(check, rec.get("text", ""))
        if kind == "tool_call":
            return check_tool_call(check, rec)
        if kind == "csv":
            return check_csv(check, rec.get("text", ""))
        if kind == "numeric":
            return check_numeric(check, rec.get("text", ""))
        return False, f"unknown check kind {kind!r}"
    except Exception as exc:  # noqa: BLE001
        return False, f"checker exception: {type(exc).__name__}: {exc}"


# ---------------------------------------------------------------------------
# lifecycle: unload / readiness (own target only)
# ---------------------------------------------------------------------------
def http_json_get(url, timeout=10.0, allow_non_loopback=False):
    if not allow_non_loopback and not is_loopback(url):
        raise ValueError("non-loopback URL refused")
    req = urllib.request.Request(url, method="GET")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def http_post_json(url, body, timeout=30.0, allow_non_loopback=False):
    if not allow_non_loopback and not is_loopback(url):
        raise ValueError("non-loopback URL refused")
    data = json.dumps(body or {}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")[:400]
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")[:400]


def ready_state(target):
    lc = target.get("lifecycle") or {}
    url, needle = lc.get("ready_url"), lc.get("ready_contains")
    if not url:
        return None
    try:
        req = urllib.request.Request(url, method="GET")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=5) as resp:
            body = resp.read().decode("utf-8", "replace")
        if needle:
            return needle in body
        return True
    except Exception:  # noqa: BLE001
        return False


class ReadyPoller(threading.Thread):
    def __init__(self, target):
        super().__init__(daemon=True, name="qwen4-ready")
        self.target = target
        self.stop_event = threading.Event()
        self.t0 = time.monotonic()
        self.ready_at = None

    def run(self):
        while not self.stop_event.is_set():
            if ready_state(self.target) is True:
                self.ready_at = time.monotonic()
                break
            self.stop_event.wait(0.2)


def wait_ready_value(target, want, timeout_s=120.0, poll=0.25):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout_s:
        st = ready_state(target)
        if st is want:
            return True, time.monotonic()
        time.sleep(poll)
    return False, time.monotonic()


def running_model_name(entry):
    """Extract the model name from a /running entry (str or dict)."""
    if isinstance(entry, dict):
        for key in ("model", "name", "id"):
            val = entry.get(key)
            if val:
                return str(val)
        return None
    return str(entry) if isinstance(entry, str) else None


def foreign_running_entries(running, allowed):
    """Return /running entries whose model name is not in the allowed list.

    llama-swap `/running` entries are dicts like
    {"model": "qwen4-35b-a3b", "state": "ready", ...}; older/other endpoints
    may use plain strings. Comparison is by model name, never by whole dict.
    """
    allowed_set = {str(a) for a in (allowed or [])}
    foreign = []
    for r in running or []:
        name = running_model_name(r)
        if name is None or name not in allowed_set:
            foreign.append(r)
    return foreign


def lifecycle_unload(target, allow_lifecycle_cmd=False, allow_non_loopback=False):
    lc = target.get("lifecycle") or {}
    mode = lc.get("mode")
    if mode == "api":
        running_url = lc.get("running_url")
        allowed = lc.get("allowed_running")
        if running_url and allowed is not None:
            try:
                body = http_json_get(running_url, allow_non_loopback=allow_non_loopback)
                running = body.get("running") if isinstance(body, dict) else None
                if isinstance(running, list):
                    foreign = foreign_running_entries(running, allowed)
                    if foreign:
                        return {"ok": False, "reason": f"foreign models loaded, refusing unload: {foreign}"}
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "reason": f"cannot verify running models before unload: {type(exc).__name__}: {exc}"}
        url = lc.get("unload_url")
        if not url:
            return {"ok": False, "reason": "unload_url not configured"}
        try:
            status, body = http_post_json(url, lc.get("unload_body") or {}, allow_non_loopback=allow_non_loopback)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": f"unload request failed: {type(exc).__name__}: {exc}"}
        if status >= 400:
            return {"ok": False, "reason": f"unload HTTP {status}: {body[:200]}"}
        ok, _ = wait_ready_value(target, False, timeout_s=float(lc.get("timeout_s", 120)))
        if not ok:
            return {"ok": False, "reason": "model still ready after unload timeout"}
        return {"ok": True, "mode": "api"}
    if mode == "process":
        if not allow_lifecycle_cmd:
            return {"ok": False, "reason": "process lifecycle not allowed (pass --allow-lifecycle-commands)"}
        stop_cmd = lc.get("stop_cmd")
        if not stop_cmd:
            return {"ok": False, "reason": "stop_cmd not configured"}
        r = run_cmd(stop_cmd, timeout=float(lc.get("stop_timeout_s", 120)))
        if r["rc"] != 0:
            return {"ok": False, "reason": f"stop_cmd rc={r['rc']}: {r['stderr'][:200]}"}
        ok, _ = wait_ready_value(target, False, timeout_s=float(lc.get("timeout_s", 120)))
        if not ok:
            return {"ok": False, "reason": "model still ready after stop_cmd timeout"}
        return {"ok": True, "mode": "process"}
    return {"ok": False, "reason": "lifecycle mode not configured (cold start unavailable)"}


def cleanup_target(target, allow_lifecycle_cmd=False, allow_non_loopback=False):
    lc = target.get("lifecycle") or {}
    rec = {"started_iso": now_iso(), "passed": None, "method": lc.get("mode"), "checks": {}}
    if lc.get("mode") == "api":
        r = lifecycle_unload(target, allow_lifecycle_cmd, allow_non_loopback)
        rec["unload"] = r
        st = ready_state(target)
        rec["checks"]["not_ready"] = st is False if st is not None else None
        rec["passed"] = bool(r.get("ok")) and (st is not True)
    elif lc.get("mode") == "process":
        if allow_lifecycle_cmd and lc.get("stop_cmd"):
            r = run_cmd(lc["stop_cmd"], timeout=float(lc.get("stop_timeout_s", 120)))
            rec["stop"] = r
            st = ready_state(target)
            rec["checks"]["not_ready"] = st is False if st is not None else None
            rec["passed"] = r["rc"] == 0 and (st is not True)
        else:
            rec["passed"] = None
            rec["note"] = "process stop_cmd not run (needs --allow-lifecycle-commands and configured stop_cmd)"
    else:
        rec["passed"] = None
        rec["note"] = "no lifecycle configured"
    rec["finished_iso"] = now_iso()
    return rec


# ---------------------------------------------------------------------------
# prompt construction
# ---------------------------------------------------------------------------
def filler_words(sentences, count):
    words = []
    i = 0
    while len(words) < count and sentences:
        words.extend(str(sentences[i % len(sentences)]).split())
        i += 1
    return words[:count]


def build_prompt(sentences, ratio, fill_tokens, tail, needle_sentence=None, depth=None):
    n = max(16, int(fill_tokens / max(ratio, 0.05)))
    words = filler_words(sentences, n)
    if needle_sentence:
        idx = int(len(words) * float(depth if depth is not None else 0.5))
        idx = max(0, min(len(words), idx))
        words = words[:idx] + str(needle_sentence).split() + words[idx:]
    return " ".join(words) + "\n\n" + tail


def calibrate_token_ratio(client, suite, lang, sampler):
    filler = suite["long_context"]["filler"][lang]
    words = filler_words(filler, 400)
    tail = "Ответь одним словом: ОК." if lang == "ru" else "Reply with one word: OK."
    prompt = " ".join(words) + "\n\n" + tail
    res = do_chat(client, sampler, prompt, max_tokens=2, stream=False, temperature=0, seed=42, strict=False)
    pt = res.get("prompt_tokens")
    if pt and pt > 0:
        return {"ratio": float(pt) / max(1, len(words)), "prompt_tokens": pt, "method": "measured"}
    default = 1.35 if lang == "en" else 2.6
    return {"ratio": default, "prompt_tokens": None, "method": "default_estimate"}


def do_chat(client, sampler, prompt, *, max_tokens, stream, temperature=0.0, seed=42, strict=True):
    """One chat request; raises AbortError on stop rules."""
    try:
        res = client.chat([{"role": "user", "content": prompt}], temperature=temperature, seed=seed,
                          max_tokens=max_tokens, stream=stream)
    except AbortError:
        raise
    except Exception as exc:  # noqa: BLE001
        if sampler is not None and sampler.abort.is_set():
            raise AbortError("stop rule triggered") from exc
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "text": "", "tool_calls": [], "prompt_tokens": None,
                "completion_tokens": None, "ttft_s": None, "total_s": None, "decode_tok_s": None, "decode_method": "none",
                "finish_reason": None, "reasoning_chars": 0, "stream": stream, "http_status": None}
    if sampler is not None and sampler.abort.is_set():
        raise AbortError("stop rule: " + "; ".join(sampler.triggers or ["sampler abort"]))
    return res


# ---------------------------------------------------------------------------
# run phases
# ---------------------------------------------------------------------------
def perf_record(res, ctx, reserve, load_s=None):
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error"), "http_status": res.get("http_status")}
    pt, ttft, total = res.get("prompt_tokens"), res.get("ttft_s"), res.get("total_s")
    prefill_basis = ttft
    if load_s is not None and ttft is not None and load_s < ttft:
        prefill_basis = max(0.001, ttft - load_s)
    return {
        "ok": True, "ttft_s": round(ttft, 3) if ttft is not None else None,
        "decode_tok_s": round(res["decode_tok_s"], 3) if res.get("decode_tok_s") is not None else None,
        "prefill_tok_s": round(pt / prefill_basis, 1) if (pt and prefill_basis) else None,
        "total_s": round(total, 3) if total is not None else None,
        "prompt_tokens": pt, "completion_tokens": res.get("completion_tokens"),
        "decode_method": res.get("decode_method"), "finish_reason": res.get("finish_reason"),
        "fill_ratio": round(pt / (ctx - reserve), 3) if (pt and ctx > reserve) else None,
        "load_s": round(load_s, 3) if load_s is not None else None,
    }


def median_or_none(values):
    vals = [v for v in values if isinstance(v, (int, float))]
    return round(statistics.median(vals), 3) if vals else None


def summarize_reps(reps):
    ok = [r for r in reps if r.get("ok")]
    if not ok:
        return {"ok": False, "n_ok": 0}
    return {
        "ok": True, "n_ok": len(ok), "n_total": len(reps),
        "ttft_s_median": median_or_none([r.get("ttft_s") for r in ok]),
        "decode_tok_s_median": median_or_none([r.get("decode_tok_s") for r in ok]),
        "prefill_tok_s_median": median_or_none([r.get("prefill_tok_s") for r in ok]),
        "total_s_median": median_or_none([r.get("total_s") for r in ok]),
        "prompt_tokens_median": median_or_none([r.get("prompt_tokens") for r in ok]),
        "fill_ratio_median": median_or_none([r.get("fill_ratio") for r in ok]),
    }


def spread_over(reps, key, threshold):
    vals = [r.get(key) for r in reps if r.get("ok") and isinstance(r.get(key), (int, float))]
    if len(vals) < 2:
        return False
    med = statistics.median(vals)
    if med == 0:
        return False
    return (max(vals) - min(vals)) / abs(med) > threshold


def run_performance_warm(client, target, suite, calib, sampler):
    perf = suite["performance"]
    filler = suite["long_context"]["filler"]["en"]
    ratio = calib["en"]["ratio"]
    out = {}
    all_ctx = list(perf["warm_contexts"]) + list(perf.get("exploratory_warm_contexts") or [])
    for ctx in all_ctx:
        if ctx > int(target.get("max_context_tokens") or 10 ** 9):
            out[str(ctx)] = {"skipped": True, "reason": f"ctx {ctx} > target max_context_tokens {target.get('max_context_tokens')}"}
            continue
        reserve = perf["reserve_tokens"]
        prompt = build_prompt(filler, ratio, ctx - reserve, perf["prompt"])
        reps = []
        n = perf["warm_repeats"]
        for _ in range(n):
            res = do_chat(client, sampler, prompt, max_tokens=perf["max_tokens"], stream=True,
                          temperature=perf["temperature"], seed=perf["seed"])
            reps.append(perf_record(res, ctx, reserve))
            if not res.get("ok"):
                break
        if len(reps) == n and n >= 2 and all(r.get("ok") for r in reps):
            if spread_over(reps, "decode_tok_s", perf.get("third_rep_if_spread_over", 0.10)) or spread_over(reps, "ttft_s", perf.get("third_rep_if_spread_over", 0.10)):
                res = do_chat(client, sampler, prompt, max_tokens=perf["max_tokens"], stream=True,
                              temperature=perf["temperature"], seed=perf["seed"])
                reps.append(perf_record(res, ctx, reserve))
        out[str(ctx)] = {"skipped": False, "context": ctx, "runs": reps, "median": summarize_reps(reps)}
    return out


def run_performance_cold(client, target, suite, calib, sampler, allow_lifecycle_cmd, allow_non_loopback):
    perf = suite["performance"]
    ctx = perf["cold_context"]
    reserve = perf["reserve_tokens"]
    filler = suite["long_context"]["filler"]["en"]
    ratio = calib["en"]["ratio"]
    prompt = build_prompt(filler, ratio, ctx - reserve, perf["prompt"])
    lc = target.get("lifecycle") or {}
    cycles = []
    for i in range(perf["cold_repeats"]):
        un = lifecycle_unload(target, allow_lifecycle_cmd, allow_non_loopback)
        if not un.get("ok"):
            cycles.append({"cycle": i + 1, "ok": False, "stage": "unload", "error": un.get("reason")})
            break
        mode = un.get("mode")
        t0 = time.monotonic()
        cold = {"cycle": i + 1, "start_iso": now_iso(), "mode": mode}
        if mode == "api":
            poller = ReadyPoller(target)
            poller.start()
            res = do_chat(client, sampler, prompt, max_tokens=perf["max_tokens"], stream=True,
                          temperature=perf["temperature"], seed=perf["seed"])
            poller.stop_event.set()
            poller.join(timeout=5)
            load_s = (poller.ready_at - t0) if poller.ready_at is not None else None
            rec = perf_record(res, ctx, reserve, load_s=load_s)
            rec.update({"cycle": i + 1, "mode": mode, "cold_first_token_s": rec.get("ttft_s"), "start_iso": cold["start_iso"]})
            cycles.append(rec)
        else:  # process start/stop
            t_start = time.monotonic()
            start_cmd = lc.get("start_cmd")
            if not start_cmd:
                cycles.append({"cycle": i + 1, "ok": False, "stage": "start", "error": "start_cmd not configured"})
                break
            r = run_cmd(start_cmd, timeout=float(lc.get("start_timeout_s", 180)))
            if r["rc"] != 0:
                cycles.append({"cycle": i + 1, "ok": False, "stage": "start", "error": f"start_cmd rc={r['rc']}: {r['stderr'][:200]}"})
                break
            ok, ready_at = wait_ready_value(target, True, timeout_s=float(lc.get("timeout_s", 120)))
            if not ok:
                cycles.append({"cycle": i + 1, "ok": False, "stage": "ready", "error": "not ready after start_cmd"})
                break
            load_s = ready_at - t0
            res = do_chat(client, sampler, prompt, max_tokens=perf["max_tokens"], stream=True,
                          temperature=perf["temperature"], seed=perf["seed"])
            rec = perf_record(res, ctx, reserve, load_s=load_s)
            if res.get("ok"):
                rec["cold_first_token_s"] = round(load_s + (res.get("ttft_s") or 0.0), 3)
                rec["request_ttft_s"] = rec.get("ttft_s")
            rec.update({"cycle": i + 1, "mode": mode, "start_iso": cold["start_iso"]})
            cycles.append(rec)
        if not cycles[-1].get("ok"):
            break
    ok_cycles = [c for c in cycles if c.get("ok")]
    summary = {
        "context": ctx, "cycles": cycles, "available": bool(ok_cycles),
        "n_ok": len(ok_cycles), "n_expected": perf["cold_repeats"],
        "cold_first_token_s_median": median_or_none([c.get("cold_first_token_s") for c in ok_cycles]),
        "load_s_median": median_or_none([c.get("load_s") for c in ok_cycles]),
        "decode_tok_s_median": median_or_none([c.get("decode_tok_s") for c in ok_cycles]),
        "reason": None if ok_cycles else (cycles[-1].get("error") if cycles else "no cycles"),
    }
    return summary


def run_context_probes(client, target, suite, calib, sampler):
    lc = suite["long_context"]
    fill_min = float(lc.get("fill_min_ratio", 0.9))
    reserve = lc["reserve_tokens"]
    probes = {p["id"]: p for p in lc["probes"]}
    exploratory_ids = list(lc.get("exploratory_probe_ids") or [])
    mandatory = list(lc["mandatory_contexts"])
    exploratory = list(lc.get("exploratory_contexts") or [])
    # A-21 (2026-12-29): reasoning models need room for the answer; 32 tokens cut
    # needles mid-token on Qwen4 (E1b evidence). Configurable, default 256.
    probe_max_tokens = int(lc.get("probe_max_tokens", 256) or 256)
    result = {"contexts": {}, "verified_max_context": None, "probe_max_tokens": probe_max_tokens}
    for ctx in mandatory + exploratory:
        is_expl = ctx in exploratory
        if ctx > int(target.get("max_context_tokens") or 10 ** 9):
            result["contexts"][str(ctx)] = {"skipped": True, "reason": f"ctx {ctx} > target max_context_tokens {target.get('max_context_tokens')}"}
            continue
        ids = exploratory_ids if is_expl else list(probes)
        entries = []
        for pid in ids:
            p = probes.get(pid)
            if not p:
                entries.append({"probe": pid, "ok": False, "error": "unknown probe"})
                continue
            lang = p["language"]
            ratio = calib[lang]["ratio"]
            filler = lc["filler"][lang]
            prompt = build_prompt(filler, ratio, ctx - reserve, p["question"], p["needle_sentence"], p["depth"])
            attempts = []
            entry = {"probe": pid, "language": lang, "depth": p["depth"], "needle": p["needle"], "ok": False,
                     "max_tokens": probe_max_tokens}
            for attempt in range(2):
                res = do_chat(client, sampler, prompt, max_tokens=probe_max_tokens, stream=True, temperature=0.0, seed=42)
                pt = res.get("prompt_tokens")
                fill_ratio = (pt / (ctx - reserve)) if (pt and ctx > reserve) else None
                ans = res.get("text") or ""
                correct = bool(res.get("ok")) and p["needle"].lower() in ans.lower()
                fill_ok = None if fill_ratio is None else (fill_ratio >= fill_min)
                attempts.append({"ok": res.get("ok"), "error": res.get("error"), "ttft_s": res.get("ttft_s"),
                                 "total_s": res.get("total_s"), "prompt_tokens": pt,
                                 "completion_tokens": res.get("completion_tokens"),
                                 "finish_reason": res.get("finish_reason"),
                                 "fill_ratio": round(fill_ratio, 3) if fill_ratio is not None else None,
                                 "answer": ans[:160], "correct": correct})
                if res.get("ok") and correct and fill_ok is True:
                    entry.update({"ok": True, "fill_ok": fill_ok, "fill_ratio": attempts[-1]["fill_ratio"],
                                  "prompt_tokens": pt, "ttft_s": res.get("ttft_s"), "total_s": res.get("total_s"),
                                  "completion_tokens": res.get("completion_tokens"),
                                  "finish_reason": res.get("finish_reason"),
                                  "answer": ans[:160], "attempt": attempt + 1})
                    break
                # one filler-scaling retry only when the prompt was too short and usage is known
                if attempt == 0 and res.get("ok") and fill_ok is False and pt and ctx > reserve:
                    scale = ((ctx - reserve) / float(pt)) * 0.98
                    ratio = max(0.05, ratio / scale)
                    prompt = build_prompt(filler, ratio, ctx - reserve, p["question"], p["needle_sentence"], p["depth"])
                    entry["fill_retry"] = True
                    continue
                reason = ("fill unverified (usage prompt_tokens missing)" if fill_ok is None
                          else "not fill-valid" if fill_ok is False else "wrong/missing needle answer")
                entry.update({"ok": False, "fill_ok": fill_ok, "fill_ratio": attempts[-1]["fill_ratio"],
                              "prompt_tokens": pt, "error": res.get("error"), "reason": reason,
                              "completion_tokens": res.get("completion_tokens"),
                              "finish_reason": res.get("finish_reason"),
                              "answer": ans[:160], "ttft_s": res.get("ttft_s"), "total_s": res.get("total_s"),
                              "attempt": attempt + 1})
                break
            entry["attempts"] = attempts
            entries.append(entry)
        passed = sum(1 for e in entries if e.get("ok"))
        per_lang = {l: sum(1 for e in entries if e.get("ok") and e.get("language") == l) for l in ("ru", "en")}
        pcfg = lc.get("pass") or {}
        if is_expl:
            ctx_ok = passed >= int(pcfg.get("exploratory_min", 2)) and passed == len(ids)
        else:
            ctx_ok = passed >= int(pcfg.get("mandatory_min", 3)) and all(v >= int(pcfg.get("per_language_min", 1)) for v in per_lang.values())
        result["contexts"][str(ctx)] = {"skipped": False, "exploratory": is_expl, "probes": entries, "passed": passed,
                                        "total": len(ids), "per_language": per_lang, "verified": bool(ctx_ok)}
    # verified max context (monotonic: exploratory only counts when mandatory verified)
    verified = None
    for ctx in mandatory:
        if result["contexts"].get(str(ctx), {}).get("verified"):
            verified = ctx
    if verified == mandatory[-1]:
        for ctx in exploratory:
            if result["contexts"].get(str(ctx), {}).get("verified"):
                verified = ctx
    result["verified_max_context"] = verified
    return result


def run_quality_tasks(client, target, suite, sampler, run_dir, out_root, blind_salt):
    rp = suite["run_params"]
    task_results = []
    resp_dir = os.path.join(run_dir, "responses")
    os.makedirs(resp_dir, exist_ok=True)
    rubric_path = os.path.join(run_dir, "rubric-answers.jsonl")
    for task in suite["tasks"]:
        rec = None
        try:
            rec = client.chat(task["messages"], tools=task.get("tools"), temperature=rp["temperature"], seed=rp["seed"],
                              max_tokens=int(task.get("max_tokens") or rp["quality_max_tokens"]),
                              stream=bool(task.get("stream", rp.get("stream_quality", False))),
                              send_seed=bool(rp.get("send_seed", True)))
        except AbortError:
            raise
        except Exception as exc:  # noqa: BLE001
            rec = {"ok": False, "error": f"{type(exc).__name__}: {exc}", "text": "", "tool_calls": [], "prompt_tokens": None,
                   "completion_tokens": None, "ttft_s": None, "total_s": None, "decode_tok_s": None, "decode_method": "none",
                   "finish_reason": None, "reasoning_chars": 0, "stream": False, "http_status": None}
        if sampler is not None and sampler.abort.is_set():
            raise AbortError("stop rule: " + "; ".join(sampler.triggers or ["sampler abort"]))
        text = rec.get("text", "")
        with open(os.path.join(resp_dir, f"{task['id']}.txt"), "w", encoding="utf-8") as fh:
            fh.write(text)
        base = {"id": task["id"], "language": task["language"], "category": task["category"], "type": task["type"],
                "title": task["title"], "what": task["what"], "weight": task.get("weight", 1),
                "http_status": rec.get("http_status"), "finish_reason": rec.get("finish_reason"),
                "prompt_tokens": rec.get("prompt_tokens"), "completion_tokens": rec.get("completion_tokens"),
                "total_s": rec.get("total_s"), "reasoning_chars": rec.get("reasoning_chars"),
                "response_chars": len(text), "ok": bool(rec.get("ok")), "error": rec.get("error")}
        if task["type"] == "deterministic":
            passed, detail = run_deterministic_check(task["check"], rec)
            base.update({"passed": bool(passed), "score": 100.0 if passed else 0.0, "detail": detail})
        else:
            blind_id = hashlib.sha256((blind_salt + "|" + target["name"] + "|" + task["id"]).encode("utf-8")).hexdigest()[:16]
            base.update({"passed": None, "score": None, "blind_id": blind_id, "rubric_pending": True})
            with open(rubric_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"blind_id": blind_id, "task_id": task["id"], "language": task["language"],
                                     "category": task["category"], "title": task["title"],
                                     "messages": task["messages"], "rubric": task["rubric"],
                                     "response": text, "finish_reason": rec.get("finish_reason"),
                                     "truncated": rec.get("finish_reason") == "length",
                                     "error": rec.get("error")}, ensure_ascii=False) + "\n")
            # append to root blind map (kept out of the blind judge pack)
            root_map_path = os.path.join(out_root, "blind-map.json")
            root_map = read_json(root_map_path, {}) or {}
            root_map[blind_id] = {"config": target["name"], "task_id": task["id"], "task_type": task["type"],
                                  "language": task["language"], "category": task["category"],
                                  "run_dir": os.path.relpath(run_dir, ROOT), "run_id": os.path.basename(run_dir)}
            write_json(root_map_path, root_map)
        task_results.append(base)
    return task_results


def compute_quality(task_results):
    pending = [t["id"] for t in task_results if t["type"] == "rubric" and t.get("score") is None]
    det = [t for t in task_results if t["type"] == "deterministic"]
    total_w = sum(t.get("weight", 1) for t in task_results)
    if pending or total_w <= 0:
        return {"score": None, "pending_rubric": pending, "deterministic_passed": sum(1 for t in det if t.get("passed")),
                "deterministic_total": len(det), "rubric_scored": sum(1 for t in task_results if t["type"] == "rubric" and t.get("score") is not None)}
    weighted = sum(t.get("weight", 1) * float(t["score"]) for t in task_results)
    return {"score": round(weighted / total_w, 2), "pending_rubric": [],
            "deterministic_passed": sum(1 for t in det if t.get("passed")), "deterministic_total": len(det),
            "rubric_scored": sum(1 for t in task_results if t["type"] == "rubric" and t.get("score") is not None)}


def measure_disk(target):
    root_free = disk_free_gib(ROOT)
    vol120 = disk_free_gib("/Volumes/120")
    entries = []
    seen = {}
    for kind in ("disk_paths", "cache_paths"):
        for p in target.get(kind) or []:
            ap = resolve_path(p)
            mib = du_mib(ap)
            entries.append({"kind": "weights" if kind == "disk_paths" else "cache", "path": p, "abs": ap, "exists": os.path.exists(ap), "mib": mib})
            if os.path.exists(ap):
                seen[os.path.realpath(ap)] = mib
    return {"measured_iso": now_iso(), "entries": entries,
            "total_unique_mib": round(sum(v or 0.0 for v in seen.values()), 1),
            "df_free_gib": {"root": root_free, "/Volumes/120": vol120}}


def build_reliability(target, task_results, perf_warm, ctx_res, cold, cleanup, have_stop_trigger, lifecycle_ok):
    items = []
    cold_ok = bool(cold.get("available")) and cold.get("n_ok", 0) == cold.get("n_expected", 0)
    items.append({"id": "load_ready_2_of_2", "passed": cold_ok, "detail": f"cold cycles ok {cold.get('n_ok')}/{cold.get('n_expected')}"})
    items.append({"id": "cleanup_unload", "passed": cleanup.get("passed") is True, "detail": cleanup.get("note") or cleanup.get("method")})
    errors = 0
    for ctx in ("4096", "32768", "262144"):
        w = (perf_warm.get(ctx) or {})
        if w.get("skipped"):
            errors += 1
        else:
            errors += sum(1 for r in w.get("runs", []) if not r.get("ok"))
        c = (ctx_res.get("contexts") or {}).get(ctx) or {}
        if c.get("skipped"):
            errors += 1
        else:
            errors += sum(1 for p in c.get("probes", []) if not p.get("ok"))
    ok_basic = errors == 0 and not have_stop_trigger
    items.append({"id": "mandatory_no_errors", "passed": ok_basic, "detail": f"{errors} failed/skipped mandatory entries; stop={have_stop_trigger}"})
    items.append({"id": "lifecycle_documented", "passed": bool(lifecycle_ok), "detail": "E1-H guard coverage + documented start/stop/cleanup"})
    items.append({"id": "license_local", "passed": bool(target.get("license_allows_local")), "detail": target.get("license_note", "not recorded")})
    score = sum(20 for it in items if it["passed"])
    return {"items": items, "score": score}


def render_markdown(results):
    t = results["target"]
    L = []
    L.append(f"# Qwen4 bake-off run: {results['config']} ({results['target']['label']})")
    L.append("")
    L.append(f"- run_id: `{results['run_id']}`; status: **{results['status']}**; started: {results['started_iso']}; finished: {results['finished_iso']}")
    L.append(f"- target: `{t.get('base_url')}` model `{t.get('model')}`; max_context_tokens={t.get('max_context_tokens')}; suite {results.get('suite_version')}")
    L.append(f"- harness: qwen4_bakeoff {VERSION}; python {platform.python_version()}; macOS {platform.mac_ver()[0]}; host {platform.node()}")
    q = results.get("quality") or {}
    L.append(f"- quality: **{q.get('score')}** (deterministic {q.get('deterministic_passed')}/{q.get('deterministic_total')}; rubric scored {q.get('rubric_scored')}; pending rubric: {q.get('pending_rubric')})")
    L.append("")
    L.append("## Quality tasks")
    L.append("")
    L.append("| id | lang | category | type | result | detail |")
    L.append("|---|---|---|---|---|---|")
    for tr in results.get("tasks", []):
        res_s = ("PASS" if tr.get("passed") else "FAIL") if tr["type"] == "deterministic" else (f"score {tr.get('score')}" if tr.get("score") is not None else f"pending judge ({tr.get('blind_id')})")
        detail = (tr.get("detail") or tr.get("error") or "").replace("|", "/").replace("\n", " ")[:160]
        L.append(f"| {tr['id']} | {tr['language']} | {tr['category']} | {tr['type']} | {res_s} | {detail} |")
    L.append("")
    L.append("## Performance")
    L.append("")
    L.append("| context | skipped | n_ok | TTFT median s | prefill tok/s median | decode tok/s median | total s median | fill ratio |")
    L.append("|---|---|---|---|---|---|---|---|")
    for ctx, w in sorted((((results.get("performance") or {}).get("warm")) or {}).items(), key=lambda kv: int(kv[0])):
        if w.get("skipped"):
            L.append(f"| {ctx} | yes | - | - | - | - | - | - |")
            continue
        m = w.get("median", {})
        L.append(f"| {ctx} | no | {m.get('n_ok')}/{m.get('n_total')} | {m.get('ttft_s_median')} | {m.get('prefill_tok_s_median')} | {m.get('decode_tok_s_median')} | {m.get('total_s_median')} | {m.get('fill_ratio_median')} |")
    cold = (results.get("performance") or {}).get("cold") or {}
    L.append("")
    L.append(f"**Cold** (ctx {cold.get('context')}): available={cold.get('available')}, ok={cold.get('n_ok')}/{cold.get('n_expected')}, cold first-token median={cold.get('cold_first_token_s_median')} s, load median={cold.get('load_s_median')} s, decode median={cold.get('decode_tok_s_median')} tok/s; reason={cold.get('reason')}")
    L.append("")
    L.append("## Long-context probes")
    L.append("")
    L.append("| context | exploratory | passed/total | per-language | verified |")
    L.append("|---|---|---|---|---|")
    for ctx, c in sorted((results.get("context") or {}).get("contexts", {}).items(), key=lambda kv: int(kv[0])):
        if c.get("skipped"):
            L.append(f"| {ctx} | - | skipped | - | no ({c.get('reason')}) |")
            continue
        L.append(f"| {ctx} | {c.get('exploratory')} | {c.get('passed')}/{c.get('total')} | {c.get('per_language')} | {c.get('verified')} |")
    L.append("")
    L.append(f"**Verified max context:** {(results.get('context') or {}).get('verified_max_context')}")
    L.append("")
    r = results.get("resources") or {}
    L.append("## Resources (peaks over the run)")
    L.append("")
    L.append(f"- samples: {r.get('n_samples')}; interval {r.get('interval_s')} s; stop triggers: {r.get('stop_triggers')}")
    pk = r.get("peak") or {}
    L.append(f"- peak matched RSS: {pk.get('rss_mib')} MiB; peak phys_footprint: {pk.get('footprint_mib')} MiB; max swap delta: {pk.get('swap_delta_mib')} MiB; CPU% matched: {pk.get('cpu_pct_matched')}; min available (stop metric, A-13..A-19): {pk.get('min_available_mib')} MiB; min free (diagnostic): {pk.get('min_free_mib')} MiB; max pressure: {pk.get('max_pressure_level')}; max loadavg1: {pk.get('max_loadavg_1m')}")
    L.append(f"- Metal device budget: {r.get('metal_budget_mib')} MiB (device budget only; no read-only system GPU usage API)")
    L.append("")
    d = results.get("disk") or {}
    L.append("## Disk")
    L.append("")
    for e in (d.get("after") or {}).get("entries", []):
        L.append(f"- {e['kind']}: `{e['path']}` -> {e['mib']} MiB (exists={e['exists']})")
    L.append(f"- before: {(d.get('before') or {}).get('df_free_gib')}; after: {(d.get('after') or {}).get('df_free_gib')}")
    L.append(f"- cache delta (MiB): {d.get('cache_delta_mib')}")
    L.append("")
    L.append("## Reliability")
    L.append("")
    for it in (results.get("reliability") or {}).get("items", []):
        L.append(f"- {'PASS' if it['passed'] else 'FAIL'} `{it['id']}`: {it['detail']}")
    L.append(f"- score: {(results.get('reliability') or {}).get('score')}/100")
    L.append("")
    L.append("## Cleanup")
    L.append("")
    L.append(f"- {json.dumps(results.get('cleanup'), ensure_ascii=False)}")
    L.append("")
    L.append("No results are a winner until verifier check, lead sign-off and user AP-08. Rubric scores require the independent blind judge.")
    return "\n".join(L) + "\n"


def write_run_artifacts(run_dir, results):
    write_json(os.path.join(run_dir, "results.json"), results)
    with open(os.path.join(run_dir, "results.md"), "w", encoding="utf-8") as fh:
        fh.write(render_markdown(results))


def run_target(args, suite, targets, target_name, out_root, selftest=False):
    raw_target = dict(targets["targets"][target_name])
    target = dict(raw_target)
    target["name"] = target_name
    if args.base_url:
        target["base_url"] = args.base_url
    if args.model:
        target["model"] = args.model
    if args.api_key_env:
        target["api_key_env"] = args.api_key_env
    if args.max_context:
        target["max_context_tokens"] = args.max_context
    if not target.get("base_url") or not target.get("model"):
        raise ValueError(f"target {target_name} has no base_url/model (fill after install or pass --base-url/--model)")
    if not args.allow_non_loopback and not is_loopback(target["base_url"]):
        raise ValueError(f"refusing non-loopback base_url {target['base_url']} (pass --allow-non-loopback)")
    run_id = datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(2)
    run_dir = os.path.join(out_root, target_name, run_id)
    os.makedirs(run_dir, exist_ok=True)
    sam = ResourceSampler(float(suite["resources"]["interval_s"]), target.get("process_patterns") or [],
                          os.path.join(run_dir, "resources.jsonl"), stop_cfg=(suite["resources"].get("stop") or {}))
    rp = suite["run_params"]
    client = Client(target["base_url"], target["model"], api_key_env=target.get("api_key_env"), api_key=target.get("api_key"),
                    chat_path=target.get("chat_path", "/chat/completions"),
                    total_timeout_s=float(rp.get("request_total_timeout_s", 3600)),
                    idle_timeout_s=float(rp.get("stream_idle_timeout_s", 300)),
                    include_usage=bool(rp.get("stream_options_include_usage", True)), sampler=sam,
                    allow_non_loopback=args.allow_non_loopback)
    requested_phases = list(getattr(args, "phases_list", None) or ALL_PHASES)
    requested_phases = [p for p in ALL_PHASES if p in requested_phases]
    executed_phases = []
    results = {
        "schema": "qwen4-bakeoff-run/v1", "harness_version": VERSION, "suite_version": suite.get("version"),
        "config": target_name, "run_id": run_id, "started_iso": now_iso(), "finished_iso": None, "status": "running",
        "target": {k: v for k, v in target.items() if k not in ("api_key",)},
        "suite_path": os.path.relpath(args.suite, ROOT) if os.path.isabs(args.suite) else args.suite,
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "mac_ver": platform.mac_ver()[0], "hostname": platform.node()},
        "params": rp, "requested_phases": requested_phases, "phases": executed_phases,
        "probe_max_tokens": int((suite.get("long_context") or {}).get("probe_max_tokens", 256) or 256),
        "tasks": [], "quality": None, "performance": {"warm": {}, "cold": None}, "context": None,
        "disk": None, "resources": None, "reliability": None, "cleanup": None, "notes": [],
    }
    sampler_started = False
    aborted = False
    try:
        results["disk"] = {"before": measure_disk(target), "after": None, "cache_delta_mib": None}
        sam.start()
        sampler_started = True
        time.sleep(0.05)

        # ---- quality ----
        if "quality" in requested_phases:
            blind_salt = secrets.token_hex(8)
            results["tasks"] = run_quality_tasks(client, target, suite, sam, run_dir, out_root, blind_salt)
            results["quality"] = compute_quality(results["tasks"])
            executed_phases.append("quality")
            results["phases"] = list(executed_phases)
            write_run_artifacts(run_dir, results)

        # ---- calibration (tokenizer ratios per language; needed by perf/probes) ----
        need_calib = ("calib" in requested_phases
                      or any(p in requested_phases for p in ("perf_warm", "probes", "perf_cold")))
        calib = None
        if need_calib:
            calib = {"en": calibrate_token_ratio(client, suite, "en", sam), "ru": calibrate_token_ratio(client, suite, "ru", sam)}
            results["calibration"] = calib
            executed_phases.append("calib")
            results["phases"] = list(executed_phases)
            write_run_artifacts(run_dir, results)

        # ---- warm performance ----
        if "perf_warm" in requested_phases and calib is not None:
            results["performance"]["warm"] = run_performance_warm(client, target, suite, calib, sam)
            executed_phases.append("perf_warm")
            results["phases"] = list(executed_phases)
            write_run_artifacts(run_dir, results)

        # ---- long-context probes ----
        if "probes" in requested_phases and calib is not None:
            results["context"] = run_context_probes(client, target, suite, calib, sam)
            executed_phases.append("probes")
            results["phases"] = list(executed_phases)
            write_run_artifacts(run_dir, results)

        # ---- cold start last (unloads the model) ----
        if "perf_cold" in requested_phases and calib is not None:
            results["performance"]["cold"] = run_performance_cold(client, target, suite, calib, sam,
                                                                  args.allow_lifecycle_commands, args.allow_non_loopback)
            executed_phases.append("perf_cold")
            results["phases"] = list(executed_phases)
            write_run_artifacts(run_dir, results)
    except AbortError as exc:
        aborted = True
        results["status"] = "aborted_by_stop"
        results["notes"].append(str(exc))
    except Exception as exc:  # noqa: BLE001
        results["status"] = "failed"
        results["notes"].append(f"{type(exc).__name__}: {exc}")
        traceback.print_exc()
    finally:
        if sampler_started:
            sam.final_sample()
            sam.stop(final=True)
        # cleanup unless explicitly disabled
        if not args.no_cleanup:
            results["cleanup"] = cleanup_target(target, args.allow_lifecycle_commands, args.allow_non_loopback)
        else:
            results["cleanup"] = {"passed": None, "note": "cleanup disabled by --no-cleanup"}
        try:
            results["disk"]["after"] = measure_disk(target)
            bef = results["disk"]["before"]
            aft = results["disk"]["after"]
            cb = sum(e["mib"] or 0 for e in bef.get("entries", []) if e["kind"] == "cache" and e["exists"])
            ca = sum(e["mib"] or 0 for e in aft.get("entries", []) if e["kind"] == "cache" and e["exists"])
            results["disk"]["cache_delta_mib"] = round(ca - cb, 1)
        except Exception as exc:  # noqa: BLE001
            results["notes"].append(f"disk-after error: {exc}")
        any_matched = any((s.get("matched_process_count") or 0) > 0 for s in sam.samples)
        peak_metric = "footprint_mib" if (sam.peak.get("footprint_mib") or 0) > 0 else ("rss_mib_proxy" if any_matched else "unavailable_no_matched_processes")
        peak_value = sam.peak.get("footprint_mib") if (sam.peak.get("footprint_mib") or 0) > 0 else (sam.peak.get("rss_mib") if any_matched else None)
        results["resources"] = {"interval_s": sam.interval_s, "stop_cfg": sam.stop_cfg, "stop_triggers": sam.triggers,
                                "baseline_swap_mib": round(sam.baseline_swap_mib, 1) if sam.baseline_swap_mib is not None else None,
                                "pressure_warning_samples": sam.pressure_warning_samples,
                                "pressure_critical_samples": sam.pressure_critical_samples,
                                "pressure_warning_max_level": sam.pressure_warning_max,
                                "n_samples": len(sam.samples), "peak": sam.peak,
                                "metal_budget_mib": sam.metal.get("recommended_max_working_set_mib"),
                                "metal_note": sam.metal.get("note"), "peak_metric": peak_metric,
                                "peak_value_mib": peak_value,
                                "samples_file": os.path.relpath(os.path.join(run_dir, "resources.jsonl"), ROOT)}
        results["phases"] = list(executed_phases)
        try:
            if all(p in executed_phases for p in ALL_PHASES):
                lifecycle_ok = bool(target.get("lifecycle_documented")) or ((target.get("lifecycle", {}) or {}).get("mode") == "api")
                results["reliability"] = build_reliability(target, results["tasks"], results["performance"]["warm"],
                                                          results["context"] or {}, results["performance"]["cold"] or {},
                                                          results["cleanup"], aborted, lifecycle_ok)
            else:
                # Partial run (--phases): gates/reliability are not evaluated here; summarize shows missing components.
                results["reliability"] = {"items": [], "score": None,
                                          "note": "partial run (phases: " + ",".join(executed_phases) + ") — reliability not evaluated"}
        except Exception as exc:  # noqa: BLE001
            results["notes"].append(f"reliability error: {exc}")
        results["finished_iso"] = now_iso()
        if aborted:
            results["status"] = "aborted_by_stop"
        elif results["status"] == "running":
            results["status"] = "completed" if all(p in executed_phases for p in ALL_PHASES) else "completed_partial"
        try:
            write_run_artifacts(run_dir, results)
        except Exception as exc:  # noqa: BLE001
            print(f"[qwen4] failed to write artifacts: {exc}", file=sys.stderr)
    results["_run_dir"] = run_dir
    return results, aborted


# ---------------------------------------------------------------------------
# judge pack / verdicts / scoring
# ---------------------------------------------------------------------------
def collect_judge(run_dirs, out_path):
    items = []
    for rd in run_dirs:
        rp = os.path.join(rd, "rubric-answers.jsonl")
        if not os.path.exists(rp):
            continue
        with open(rp, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    items.append(json.loads(line))
    items.sort(key=lambda x: hashlib.sha256(x["blind_id"].encode()).hexdigest())
    suite = None
    try:
        suite = load_suite(DEFAULT_SUITE)
    except Exception:  # noqa: BLE001
        pass
    pack = {"schema": "qwen4-judge-pack/v1", "generated_at": now_iso(),
            "instructions": (suite or {}).get("rubric_scoring", {}),
            "note": "Blind pack: no configuration labels. Score each item's criteria 0/1/2 per anchors and write {\"verdicts\":[{\"blind_id\":..., \"scores\":{\"c1\":2,...}}]}.",
            "items": items}
    write_json(out_path, pack)
    return {"ok": True, "items": len(items), "out": out_path, "run_dirs": run_dirs}


def apply_verdicts(verdicts_path, root):
    vdata = read_json(verdicts_path)
    if isinstance(vdata, dict) and "verdicts" in vdata:
        verdicts = vdata["verdicts"]
    elif isinstance(vdata, list):
        verdicts = vdata
    else:
        raise ValueError("verdicts file must be a list or {'verdicts': [...]}")
    bmap = read_json(os.path.join(root, "blind-map.json"))
    if not isinstance(bmap, dict):
        raise ValueError(f"blind-map.json not found under {root}")
    per_run = {}
    report = {"schema": "qwen4-verdicts-applied/v1", "applied_at": now_iso(), "verdicts": len(verdicts), "runs": {}}
    for v in verdicts:
        bid = v.get("blind_id")
        if bid not in bmap:
            raise ValueError(f"unknown blind_id {bid!r} (not in blind-map)")
        m = bmap[bid]
        rd_rel = m["run_dir"]
        rd = rd_rel if os.path.isabs(rd_rel) else os.path.join(ROOT, rd_rel)
        results_path = os.path.join(rd, "results.json")
        res = read_json(results_path)
        if res is None:
            raise ValueError(f"results.json missing in {rd}")
        task = next((t for t in res["tasks"] if t["id"] == m["task_id"]), None)
        if task is None:
            raise ValueError(f"task {m['task_id']} not in results")
        # criterion ids from the run's rubric answers
        crit = None
        with open(os.path.join(rd, "rubric-answers.jsonl"), "r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    obj = json.loads(line)
                    if obj["blind_id"] == bid:
                        crit = obj["rubric"]["criteria"]
                        break
        if crit is None:
            raise ValueError(f"no rubric answer for blind_id {bid}")
        cids = [c["id"] for c in crit]
        scores = v.get("scores")
        if not isinstance(scores, dict):
            raise ValueError(f"verdict {bid}: scores missing")
        bad = [k for k in scores if k not in cids]
        missing = [k for k in cids if k not in scores]
        if bad or missing:
            raise ValueError(f"verdict {bid}: unknown criteria {bad}, missing {missing}")
        num = 0.0
        den = 0.0
        for c in crit:
            s = scores[c["id"]]
            if not isinstance(s, int) or isinstance(s, bool) or s not in (0, 1, 2):
                raise ValueError(f"verdict {bid}: criterion {c['id']} score must be 0/1/2")
            num += s * c["weight"]
            den += 2.0 * c["weight"]
        task["score"] = round(100.0 * num / den, 2) if den else 0.0
        task["passed"] = task["score"] >= 50.0
        task["rubric_pending"] = False
        task["verdict"] = {"scores": scores, "notes": v.get("notes", ""), "judge": v.get("judge", "")}
        per_run.setdefault(rd, []).append((bid, task["id"], task["score"]))
        write_json(results_path, res)
    # recompute quality for touched runs
    for rd in per_run:
        res = read_json(os.path.join(rd, "results.json"))
        res["quality"] = compute_quality(res["tasks"])
        res["verdicts_applied_at"] = now_iso()
        write_json(os.path.join(rd, "results.json"), res)
        with open(os.path.join(rd, "results.md"), "w", encoding="utf-8") as fh:
            fh.write(render_markdown(res))
        report["runs"][res["config"]] = {"run_dir": os.path.relpath(rd, ROOT) if os.path.isabs(rd) else rd,
                                         "quality": res["quality"]["score"],
                                         "scored_tasks": [(tid, sc) for _, tid, sc in per_run[rd]]}
    write_json(os.path.join(root, "verdicts-applied.json"), report)
    return report


def _get_peak_gib(res):
    r = res.get("resources") or {}
    val = r.get("peak_value_mib")
    if val is None:
        val = (r.get("peak") or {}).get("footprint_mib") or (r.get("peak") or {}).get("rss_mib")
    return (float(val) / 1024.0) if val else None


def summarize_runs(run_dirs, baseline_config, suite_path):
    suite = load_suite(suite_path)
    sc = suite["scoring"]
    runs = {}
    for rd in run_dirs:
        res = read_json(os.path.join(rd, "results.json"))
        if res is None:
            raise ValueError(f"results.json missing in {rd}")
        runs[res["config"]] = {**res, "_run_dir": rd}
    if baseline_config not in runs:
        raise ValueError(f"baseline config {baseline_config!r} not among {sorted(runs)}")
    def perf_med(res, ctx, key):
        w = ((res.get("performance") or {}).get("warm") or {}).get(str(ctx)) or {}
        return ((w.get("median") or {}).get(key))
    base = runs[baseline_config]
    w = sc["speed"]["weights"]
    out = {"schema": "qwen4-summary/v1", "generated_at": now_iso(), "baseline": baseline_config,
           "weights_total": sc["total_weights"], "components": {}, "notes": []}
    for name, res in runs.items():
        comp = {"quality": None, "speed": None, "verified_max_context": None, "peak_memory": None, "operational_reliability": None}
        q = (res.get("quality") or {}).get("score")
        comp["quality"] = q
        by_lang = {}
        for lang in ("ru", "en"):
            lt = [t for t in res.get("tasks", []) if t.get("language") == lang]
            if lt and all(t.get("score") is not None for t in lt):
                tw = sum(t.get("weight", 1) for t in lt)
                by_lang[lang] = round(sum(t.get("weight", 1) * float(t["score"]) for t in lt) / tw, 2) if tw else None
            else:
                by_lang[lang] = None
        comp["quality_by_language"] = by_lang
        # speed ratios at score context 32K
        cctx = sc["speed"]["score_context"]
        ratios = {}
        for k, key, inv in (("D", "decode_tok_s_median", False), ("P", "prefill_tok_s_median", False), ("Tw", "ttft_s_median", True)):
            b = perf_med(base, cctx, key)
            c = perf_med(res, cctx, key)
            if b and c:
                ratios[k] = (b / c) if inv else (c / b)
            else:
                ratios[k] = None
        bb = (base.get("performance") or {}).get("cold") or {}
        cc = (res.get("performance") or {}).get("cold") or {}
        ratios["Tc"] = (bb.get("cold_first_token_s_median") / cc.get("cold_first_token_s_median")) if bb.get("cold_first_token_s_median") and cc.get("cold_first_token_s_median") else None
        comp["speed_ratios"] = ratios
        if all(ratios.get(k) is not None for k in ("D", "P", "Tw", "Tc")):
            cap = float(sc["speed"]["ratio_cap"])
            raw = (w["decode_warm"] * min(ratios["D"], cap) + w["prefill_warm"] * min(ratios["P"], cap) +
                   w["ttft_warm"] * min(ratios["Tw"], cap) + w["ttft_cold"] * min(ratios["Tc"], cap)) / 2.0
            comp["speed"] = round(100.0 * raw, 2)
        vctx = (res.get("context") or {}).get("verified_max_context")
        comp["verified_max_context"] = sc["verified_max_context"]["scores"].get(str(vctx)) if vctx else None
        comp["verified_max_context_tokens"] = vctx
        peak = _get_peak_gib(res)
        comp["peak_gib"] = round(peak, 2) if peak is not None else None
        mem = None
        for band, score in sc["peak_memory_gib"]["bands"]:
            if peak is not None and peak <= float(band):
                mem = score
                break
        if peak is not None and peak > sc["peak_memory_gib"]["gate_max_gib"]:
            mem = None
        comp["peak_memory"] = mem
        comp["operational_reliability"] = (res.get("reliability") or {}).get("score")
        tw = sc["total_weights"]
        vals = {"quality": comp["quality"], "speed": comp["speed"], "verified_max_context": comp["verified_max_context"],
                "peak_memory": comp["peak_memory"], "operational_reliability": comp["operational_reliability"]}
        missing = [k for k, v in vals.items() if v is None]
        if not missing:
            total = sum(tw[k] * vals[k] / 100.0 for k in tw)
            comp["total"] = round(total, 2)
        else:
            comp["total"] = None
            comp["missing"] = missing
        out["components"][name] = comp
    # challenger verdict (pre-registered)
    out["challengers"] = {}
    gate = {"quality_min": sc["quality"]["gate_min"], "speed_min": sc["speed"]["gate_min"],
            "ctx_min": sc["verified_max_context"]["gate_min"], "rel_min": sc["operational_reliability"]["gate_min"],
            "mem_max_gib": sc["peak_memory_gib"]["gate_max_gib"], "component_min": sc["speed"]["component_min_ratio"]}
    base_total = out["components"][baseline_config].get("total")
    for name, comp in out["components"].items():
        if name == baseline_config:
            continue
        base_lang = out["components"][baseline_config].get("quality_by_language") or {}
        lang_gate_ok = True
        for lang in ("ru", "en"):
            lv = (comp.get("quality_by_language") or {}).get(lang)
            bv = base_lang.get(lang)
            if lv is None or lv < sc["quality"].get("language_min", 40) or (bv is not None and lv < bv - sc["quality"].get("language_max_drop_vs_current", 10)):
                lang_gate_ok = False
        gates = {
            "quality": comp["quality"] is not None and comp["quality"] >= gate["quality_min"] and comp["quality"] >= (out["components"][baseline_config]["quality"] or 0) - sc["quality"]["challenger_max_drop_vs_current"] and lang_gate_ok,
            "speed": comp["speed"] is not None and comp["speed"] >= gate["speed_min"] and all(v is not None and v >= gate["component_min"] for v in comp.get("speed_ratios", {}).values()),
            "context": comp["verified_max_context"] is not None and comp["verified_max_context"] >= gate["ctx_min"],
            "memory": comp["peak_gib"] is not None and comp["peak_gib"] <= gate["mem_max_gib"],
            "reliability": comp["operational_reliability"] is not None and comp["operational_reliability"] >= gate["rel_min"],
        }
        qualifies = comp.get("total") is not None and base_total is not None and comp["total"] >= base_total + sc["tie"]["challenger_min_over_current"] and all(gates.values())
        out["challengers"][name] = {"gates": gates, "all_gates": all(gates.values()), "qualifies": qualifies,
                                    "delta_vs_baseline": round(comp["total"] - base_total, 2) if comp.get("total") is not None and base_total is not None else None}
    qualifying = [(n, c["total"]) for n, c in out["components"].items() if n != baseline_config and out["challengers"][n]["qualifies"]]
    if qualifying:
        qualifying.sort(key=lambda x: -x[1])
        winner = qualifying[0][0]
        out["recommendation"] = {"winner": winner, "reason": "highest Total among challengers that pass all gates and beat current by >=5; verifier recommends -> lead signs -> user AP-08"}
    else:
        out["recommendation"] = {"winner": baseline_config, "reason": "no challenger passed all gates and reached current+5; incumbent stays (user AP-08 decides keep/remove)"}
    out["notes"] = ["Gates G1 (one-heavy) and G6/G8 are verified from guard/window evidence and installer notes, not by this script alone.",
                    "Peak memory uses peak phys_footprint of attributed model processes (RSS proxy if footprint unavailable).",
                    "Verified max context is excluded from totals until the ctx probe pass rule holds."]
    return out


# ---------------------------------------------------------------------------
# self-test (fake OpenAI server, no heavy model)
# ---------------------------------------------------------------------------
def build_selftest_suite():
    def task(tid, lang, cat, typ, marker, check=None, rubric=None, tools=None):
        return {"id": tid, "language": lang, "category": cat, "type": typ, "title": tid, "what": "self-test",
                "weight": 1, "messages": [{"role": "system", "content": f"Self-test fixture {marker}."},
                                            {"role": "user", "content": "Self-test prompt."}],
                **({"check": check} if check else {}), **({"rubric": rubric} if rubric else {}), **({"tools": tools} if tools else {})}
    tasks = [
        task("ST-EXACT-01", "en", "understanding", "deterministic", "SELFTEST-EXACT",
             check={"kind": "exact", "expected_any": ["42"]}),
        task("ST-JSON-01", "en", "structured", "deterministic", "SELFTEST-JSON",
             check={"kind": "json_schema", "strict_json": True,
                    "schema": {"type": "object", "additionalProperties": False, "required": ["status", "count"],
                               "properties": {"status": {"type": "string"}, "count": {"type": "integer"}}},
                    "expect": [{"path": "status", "op": "equals", "value": "ok"}, {"path": "count", "op": "equals", "value": 2}]}),
        task("ST-TOOL-01", "en", "structured", "deterministic", "SELFTEST-TOOL",
             tools=[{"type": "function", "function": {"name": "selftest_tool", "description": "self-test",
                      "parameters": {"type": "object", "required": ["value"], "properties": {"value": {"type": "string"}}}}}],
             check={"kind": "tool_call", "expected_name": "selftest_tool",
                    "args_expect": [{"key": "value", "op": "equals", "value": "ok"}]}),
        task("ST-CODE-01", "en", "coding", "deterministic", "SELFTEST-CODE",
             check={"kind": "code_tests", "response_format": "code_block", "target_file": "solution.py",
                    "support_files": {"test_solution.py": "import os, sys\nsys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\nfrom solution import selftest_add\nassert selftest_add(2, 3) == 5\nprint('PASS')\n"},
                    "run": ["python3", "-I", "test_solution.py"], "timeout_s": 10}),
        task("ST-CSV-01", "en", "structured", "deterministic", "SELFTEST-CSV",
             check={"kind": "csv", "expected_rows": [["a", "b"], ["1", "2"]]}),
        task("ST-CONSTRAINTS-01", "ru", "understanding", "deterministic", "SELFTEST-CONSTRAINTS",
             check={"kind": "constraints", "exact_lines": 2, "line_prefix": "- ", "max_words_per_line": 3}),
        task("ST-NUMERIC-01", "en", "analysis", "deterministic", "SELFTEST-NUMERIC",
             check={"kind": "numeric", "expected": 30.3, "tolerance": 0.11}),
        task("ST-RUBRIC-01", "ru", "analysis", "rubric", "SELFTEST-RUBRIC",
             rubric={"instructions": "self-test", "criteria": [{"id": "c1", "weight": 1,
                     "anchors": {"0": "no", "1": "partly", "2": "yes"}}]}),
    ]
    return {
        "schema": "qwen4-suite/v1", "version": "selftest-1", "tasks": tasks,
        "long_context": {"filler": {"ru": ["В четверг утром в зале открыли окна и сквозняк перепутал карточки.",
                                             "Старый мост закрыли на ремонт поэтому автобусы пошли в объезд.",
                                             "Вечером жильцы собирались у подъезда и обсуждали уборку двора."],
                                    "en": ["On Thursday morning the windows were opened and the draft shuffled cards.",
                                           "The old bridge was closed for repairs so buses took the long route.",
                                           "In the evening the residents met and discussed cleaning the courtyard."]},
                          "mandatory_contexts": [512], "exploratory_contexts": [], "reserve_tokens": 64,
                          "probe_max_tokens": 64,
                          "fill_min_ratio": 0.5, "pass": {"mandatory_min": 2, "per_language_min": 1, "exploratory_min": 1},
                          "probes": [{"id": "ST-RU", "language": "ru", "depth": 0.2, "needle": "АРГОН-7315",
                                      "needle_sentence": "Секретный код: АРГОН-7315.", "question": "Какой секретный код упомянут в тексте? Ответь только кодом."},
                                     {"id": "ST-EN", "language": "en", "depth": 0.8, "needle": "QUARTZ-4821",
                                      "needle_sentence": "The secret code is QUARTZ-4821.", "question": "What is the secret code mentioned in the text? Answer with the code only."}],
                          "exploratory_probe_ids": [], "verified_max_context_score": {}},
        "performance": {"cold_context": 512, "warm_contexts": [512, 1024], "exploratory_warm_contexts": [],
                        "reserve_tokens": 64, "max_tokens": 16, "warm_repeats": 2, "cold_repeats": 2,
                        "third_rep_if_spread_over": 0.10,
                        "prompt": "List the integers 1, 2, 3, ... in order, separated by single spaces. Continue until you are stopped.",
                        "temperature": 0.0, "seed": 42},
        "run_params": {"temperature": 0.0, "seed": 42, "quality_max_tokens": 128, "stream_quality": False, "send_seed": True,
                       "request_total_timeout_s": 20, "stream_idle_timeout_s": 10, "load_ready_timeout_s": 20,
                       "stream_options_include_usage": True},
        "scoring": {"total_weights": {"quality": 35, "speed": 25, "verified_max_context": 15, "peak_memory": 10, "operational_reliability": 15},
                    "speed": {"weights": {"decode_warm": 0.30, "prefill_warm": 0.20, "ttft_warm": 0.20, "ttft_cold": 0.30}, "ratio_cap": 2.0, "score_context": 512, "component_min_ratio": 0.90, "gate_min": 45},
                    "quality": {"gate_min": 50, "challenger_max_drop_vs_current": 5}, "verified_max_context": {"scores": {}, "gate_min": 70}, "peak_memory_gib": {"bands": [], "gate_max_gib": 17.76},
                    "operational_reliability": {"gate_min": 80}, "tie": {"challenger_min_over_current": 5}},
        "resources": {"interval_s": 0.5, "stop": {}, "note": "self-test: stop rules disabled; no heavy model"},
    }


class FakeOpenAIServer:
    """Tiny OpenAI-compatible fake server on 127.0.0.1 for --self-test only."""

    def __init__(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        self.lock = threading.Lock()
        self.loaded = False
        self.extra_running = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, fmt, *args):  # noqa: A003
                return

            def _send(self, code, body, ctype="application/json"):
                data = body.encode("utf-8") if isinstance(body, str) else body
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):  # noqa: N802
                if self.path.startswith("/ready"):
                    with outer.lock:
                        loaded = outer.loaded
                    return self._send(200, "STATE=loaded" if loaded else "STATE=unloaded", "text/plain")
                if self.path.startswith("/running"):
                    with outer.lock:
                        loaded = outer.loaded
                        extra = list(outer.extra_running)
                    # llama-swap v286 format: list of dicts with "model" (not plain strings).
                    running = ([{"model": "selftest-qwen4", "state": "ready"}] + extra) if loaded else []
                    return self._send(200, json.dumps({"running": running}))
                if self.path.startswith("/health"):
                    return self._send(200, "ok", "text/plain")
                return self._send(404, json.dumps({"error": "not found"}))

            def do_POST(self):  # noqa: N802
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n)
                if self.path.startswith("/api/unload"):
                    with outer.lock:
                        outer.loaded = False
                    return self._send(200, json.dumps({"status": "unloaded"}))
                if not self.path.startswith("/v1/chat/completions"):
                    return self._send(404, json.dumps({"error": "not found"}))
                try:
                    body = json.loads(raw.decode("utf-8"))
                except Exception:  # noqa: BLE001
                    return self._send(400, json.dumps({"error": "bad json"}))
                messages = body.get("messages") or []
                text_in = "\n".join(str(m.get("content", "")) for m in messages)
                stream = bool(body.get("stream"))
                has_tools = bool(body.get("tools"))
                pt = max(1, sum(len(str(m.get("content", ""))) for m in messages) // 4)
                if "SELFTEST-TOOL" in text_in and has_tools:
                    content, tool_calls, finish = None, [{"id": "call_1", "type": "function",
                                                          "function": {"name": "selftest_tool", "arguments": json.dumps({"value": "ok"})}}], "tool_calls"
                elif "SELFTEST-CODE" in text_in:
                    content, tool_calls, finish = "```python\ndef selftest_add(a, b):\n    return a + b\n```", None, "stop"
                elif "SELFTEST-JSON" in text_in:
                    content, tool_calls, finish = '{"status": "ok", "count": 2}', None, "stop"
                elif "SELFTEST-CSV" in text_in:
                    content, tool_calls, finish = "a,b\n1,2", None, "stop"
                elif "SELFTEST-CONSTRAINTS" in text_in:
                    content, tool_calls, finish = "- alpha\n- beta", None, "stop"
                elif "SELFTEST-NUMERIC" in text_in:
                    content, tool_calls, finish = "30.3", None, "stop"
                elif "SELFTEST-EXACT" in text_in:
                    content, tool_calls, finish = "42", None, "stop"
                elif "SELFTEST-RUBRIC" in text_in:
                    content, tool_calls, finish = "Self-test rubric response.", None, "stop"
                elif "List the integers" in text_in:
                    content = " ".join(str(i) for i in range(1, 17))
                    tool_calls, finish = None, "length"
                elif "секретный код" in text_in.lower() or "secret code" in text_in.lower():
                    codes = re.findall(r"[А-ЯЁA-Z]{4,10}-\d{4}", text_in)
                    content, tool_calls, finish = (codes[-1] if codes else "NONE"), None, "stop"
                else:
                    content, tool_calls, finish = "OK", None, "stop"
                with outer.lock:
                    outer.loaded = True
                ctok = max(1, len(content.split())) if content else 1
                if not stream:
                    msg = {"role": "assistant", "content": content}
                    if tool_calls:
                        msg["tool_calls"] = tool_calls
                    obj = {"id": "chatcmpl-selftest", "object": "chat.completion", "created": int(time.time()),
                           "model": body.get("model", "selftest"),
                           "choices": [{"index": 0, "message": msg, "finish_reason": finish}],
                           "usage": {"prompt_tokens": pt, "completion_tokens": ctok, "total_tokens": pt + ctok}}
                    return self._send(200, json.dumps(obj))
                # streaming SSE: tokens are whitespace-split words so delta count == usage
                tokens = (content or "").split(" ") if content else []
                deltas = [{"role": "assistant", "content": ""}]
                for i, tok in enumerate(tokens):
                    deltas.append({"content": tok if i == 0 else " " + tok})
                payload = "".join(
                    "data: " + json.dumps({"id": "chatcmpl-selftest", "object": "chat.completion.chunk",
                                           "model": body.get("model", "selftest"),
                                           "choices": [{"index": 0, "delta": d, "finish_reason": None}]}) + "\n\n"
                    for d in deltas)
                payload += "data: " + json.dumps({"id": "chatcmpl-selftest", "object": "chat.completion.chunk",
                                                  "model": body.get("model", "selftest"),
                                                  "choices": [{"index": 0, "delta": {}, "finish_reason": finish}],
                                                  "usage": {"prompt_tokens": pt, "completion_tokens": len(tokens) or 1, "total_tokens": pt + (len(tokens) or 1)}}) + "\n\n"
                payload += "data: [DONE]\n\n"
                data = payload.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    for i in range(0, len(data), 64):
                        self.wfile.write(data[i:i + 64])
                        self.wfile.flush()
                        time.sleep(0.001)
                except Exception:  # noqa: BLE001
                    pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def port(self):
        return self.httpd.server_address[1]

    def start(self):
        self.thread.start()

    def stop(self):
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:  # noqa: BLE001
            pass


def run_selftest(args):
    checks = []

    def add(name, ok, detail=""):
        checks.append({"name": name, "passed": bool(ok), "detail": detail})

    real_validation = validate_suite(load_suite(args.suite))
    add("suite_check_real", real_validation["ok"], f"tasks={real_validation['stats'].get('tasks')}; errors={real_validation['errors'][:3]}")

    out_root = os.path.join(DEFAULT_OUT, "selftest-2026-12-29")
    if os.path.isdir(out_root):
        shutil.rmtree(out_root)
    os.makedirs(out_root, exist_ok=True)
    suite = build_selftest_suite()
    val = validate_suite(suite, relaxed=True)
    add("suite_check_selftest", val["ok"], f"errors={val['errors']}")

    server = FakeOpenAIServer()
    server.start()
    base = f"http://127.0.0.1:{server.port}"
    targets = {"targets": {"selftest": {
        "label": "self-test fake OpenAI server (no heavy model)",
        "base_url": base + "/v1", "model": "selftest-qwen4", "max_context_tokens": 4096,
        "process_patterns": [], "disk_paths": [], "cache_paths": [],
        "license_allows_local": True, "license_note": "self-test",
        "lifecycle": {"mode": "api", "unload_url": base + "/api/unload", "unload_body": {},
                      "running_url": base + "/running", "allowed_running": ["selftest-qwen4"],
                      "ready_url": base + "/ready", "ready_contains": "STATE=loaded", "timeout_s": 10},
    }}}
    ns = argparse.Namespace(suite=os.path.join(out_root, "selftest-suite.json"), targets=DEFAULT_TARGETS,
                            out_root=out_root, base_url=None, model=None, api_key_env=None, max_context=None,
                            allow_lifecycle_commands=True, allow_non_loopback=False, no_cleanup=False,
                            phases_list=list(ALL_PHASES))
    write_json(os.path.join(out_root, "selftest-suite.json"), suite)
    results, aborted = run_target(ns, suite, targets, "selftest", out_root, selftest=True)
    run_dir = results["_run_dir"]
    add("run_completed", results["status"] == "completed" and not aborted, f"status={results['status']} notes={results.get('notes')}")
    tasks = results.get("tasks", [])
    add("tasks_run", len(tasks) == 8, f"n={len(tasks)}")
    det = [t for t in tasks if t["type"] == "deterministic"]
    rub = [t for t in tasks if t["type"] == "rubric"]
    add("deterministic_checks_pass", len(det) == 7 and all(t.get("passed") for t in det),
        f"passed={sum(1 for t in det if t.get('passed'))}/{len(det)}; fails={[(t['id'], t.get('detail')) for t in det if not t.get('passed')]}")
    add("rubric_blind_recorded", len(rub) == 1 and bool(rub[0].get("blind_id")) and rub[0].get("score") is None,
        f"blind_id={rub[0].get('blind_id') if rub else None}")
    add("quality_pending_until_judge", (results.get("quality") or {}).get("score") is None, str(results.get("quality")))
    res = results.get("resources") or {}
    add("resource_sampler", res.get("n_samples", 0) >= 2 and (res.get("peak") or {}).get("min_available_mib") is not None and (res.get("peak") or {}).get("min_free_mib") is not None,
        f"samples={res.get('n_samples')} peak={res.get('peak')}")
    # A-13 stop rule: idle-like sample (low free, healthy available) must not stop; low available must stop.
    def _new_stopper():
        st = ResourceSampler.__new__(ResourceSampler)
        # A-16/A-19 (2026-12-29) calibrated thresholds: 384 MiB available, 8192 MiB swap delta ceiling.
        st.stop_cfg = {"min_available_mib": 384, "swap_delta_mib": 8192, "pressure_level": 4,
                       "persistence_samples": 3, "memfree_pct_fallback": 8}
        st._init_stop_state()
        return st

    def _trig(st, **kw):
        sample = {"free_mib": 260.0, "available_mib": 8000.0, "pressure_level": 1,
                  "swap_delta_mib": 0.0, "memfree_pct": None}
        sample.update(kw)
        return st._triggers(sample)

    # A-13: available (not free) is the memory stop metric; low free with healthy available never stops.
    st = _new_stopper()
    idle_a13 = [_trig(st, free_mib=296.8, available_mib=8694.2) for _ in range(4)]
    st_low = _new_stopper()
    low_av = [_trig(st_low, free_mib=296.8, available_mib=350.0) for _ in range(3)]
    add("stop_rule_a13_available", idle_a13 == [[], [], [], []] and low_av[0] == [] and low_av[1] == []
        and any("available_mib" in x for x in low_av[2]),
        f"idle_like={idle_a13}; low_available_3x={low_av}")
    # A-14: the real E1a load dip (694.1 single sample then 1369.2, 2144.6) must NOT stop.
    st = _new_stopper()
    dip = [_trig(st, available_mib=694.1), _trig(st, available_mib=1369.2), _trig(st, available_mib=2144.6)]
    add("stop_rule_a14_single_dip", all(x == [] for x in dip), f"dip_sequence_triggers={dip}")
    # A-14/A-15: 3 consecutive samples below the calibrated threshold stop on the third, not before.
    st = _new_stopper()
    low3 = [_trig(st, available_mib=350.0) for _ in range(4)]
    add("stop_rule_a14_available_persist", low3[0] == [] and low3[1] == [] and any("available_mib" in x for x in low3[2])
        and any("available_mib" in x for x in low3[3]), f"available_3x={low3}")
    # A-15: full E1a load oscillation 13338->5254->737->2778->888->971->758 with pressure=2 and swap=1161
    # must NOT stop with the recalibrated 512/1536 thresholds and 3-sample persistence.
    st = _new_stopper()
    osc = [_trig(st, available_mib=a, pressure_level=2, swap_delta_mib=1161.0)
           for a in (13338.0, 5254.0, 737.0, 2778.0, 888.0, 971.0, 758.0)]
    add("stop_rule_a15_load_oscillation", all(x == [] for x in osc) and st.pressure_warning_samples == 7,
        f"oscillation_triggers={osc}; warning_samples={st.pressure_warning_samples}")
    # A-15: 3 consecutive samples below the threshold stop on the third (adapted to A-16: 350 < 384).
    st = _new_stopper()
    low512 = [_trig(st, available_mib=350.0) for _ in range(3)]
    add("stop_rule_a15_available_persist", low512[0] == [] and low512[1] == [] and any("available_mib" in x for x in low512[2]),
        f"available_below_threshold_3x={low512}")
    # A-15/A-19: swap delta 1161 MiB is far below the 8192 MiB ceiling => no stop however long;
    # 3x above the ceiling stops on the third.
    st = _new_stopper()
    sw_below = [_trig(st, swap_delta_mib=1161.0) for _ in range(6)]
    st_sw = _new_stopper()
    sw_above = [_trig(st_sw, swap_delta_mib=8300.0) for _ in range(3)]
    add("stop_rule_a15_swap_below_threshold", all(x == [] for x in sw_below), f"swap_1161_6x={sw_below}")
    add("stop_rule_a15_swap_persist", sw_above[0] == [] and sw_above[1] == [] and any("swap_delta_mib" in x for x in sw_above[2]),
        f"swap_above_threshold_3x={sw_above}")
    # A-16 calibrated thresholds (384 MiB available), 3-sample persistence.
    st = _new_stopper()
    a16_450 = [_trig(st, available_mib=450.0) for _ in range(3)]
    st = _new_stopper()
    a16_350 = [_trig(st, available_mib=350.0) for _ in range(3)]
    add("stop_rule_a16_available_450", all(x == [] for x in a16_450), f"available_450_3x={a16_450}")
    add("stop_rule_a16_available_350", a16_350[0] == [] and a16_350[1] == [] and any("available_mib" in x for x in a16_350[2]), f"available_350_3x={a16_350}")
    # A-19 (2026-12-29): swap_delta_mib threshold raised to 8192 MiB (runaway ceiling; swap is memory relief).
    # E1a' evidence: 6660->9799 MiB over 199 s with pressure 2, available 793-1016, ~46 tok/s, responsive.
    st = _new_stopper()
    a19_5000 = [_trig(st, swap_delta_mib=5000.0) for _ in range(6)]
    st = _new_stopper()
    a19_3139 = [_trig(st, swap_delta_mib=3139.0) for _ in range(3)]
    st = _new_stopper()
    a19_8300 = [_trig(st, swap_delta_mib=8300.0) for _ in range(3)]
    add("stop_rule_a19_swap_5000", all(x == [] for x in a19_5000), f"swap_5000_6x={a19_5000}")
    add("stop_rule_a19_swap_3139", all(x == [] for x in a19_3139), f"swap_3139_3x={a19_3139}")
    add("stop_rule_a19_swap_8300", a19_8300[0] == [] and a19_8300[1] == [] and any("swap_delta_mib" in x for x in a19_8300[2]), f"swap_8300_3x={a19_8300}")
    # A-14/A-17: pressure warning (2) recorded but never stops, even 2 samples;
    # a single critical (4) sample no longer stops either (A-17).
    st = _new_stopper()
    p2 = [_trig(st, pressure_level=2) for _ in range(2)]
    p2_warn = st.pressure_warning_samples
    st4 = _new_stopper()
    p4_single = _trig(st4, pressure_level=4)
    add("stop_rule_a14_pressure", p2 == [[], []] and p2_warn == 2 and p4_single == [],
        f"p2_triggers={p2}; warning_samples={p2_warn}; single_p4_triggers={p4_single}")
    # A-17 (2026-12-29): ALL memory stop rules need 3 consecutive samples, including pressure >= 4.
    # [p1,p1,p4,p1] -> no stop, p4 event counted as 1 warning + 1 critical;
    # [p4,p4,p4] -> stop on the 3rd; [p4,p4,p1] -> no stop (counter reset).
    st = _new_stopper()
    a17_seq1 = [_trig(st, pressure_level=p) for p in (1, 1, 4, 1)]
    add("stop_rule_a17_pressure_1_1_4_1", all(x == [] for x in a17_seq1) and st.pressure_warning_samples == 1
        and st.pressure_critical_samples == 1,
        f"seq_triggers={a17_seq1}; warning_samples={st.pressure_warning_samples}; critical_samples={st.pressure_critical_samples}")
    st = _new_stopper()
    a17_seq2 = [_trig(st, pressure_level=p) for p in (4, 4, 4)]
    add("stop_rule_a17_pressure_4_4_4", a17_seq2[0] == [] and a17_seq2[1] == []
        and any("pressure_level 4" in x for x in a17_seq2[2]),
        f"seq_triggers={a17_seq2}")
    st = _new_stopper()
    a17_seq3 = [_trig(st, pressure_level=p) for p in (4, 4, 1)]
    add("stop_rule_a17_pressure_4_4_1", all(x == [] for x in a17_seq3), f"seq_triggers={a17_seq3}")
    # A-14: memfree_pct fallback (pressure sysctl unavailable) needs 3 consecutive samples too.
    st = _new_stopper()
    mf = [_trig(st, pressure_level=None, memfree_pct=5.0) for _ in range(3)]
    add("stop_rule_a14_memfree_fallback", mf[0] == [] and mf[1] == [] and any("memfree_pct" in x for x in mf[2]),
        f"memfree_fallback_3x={mf}")
    warm = results.get("performance", {}).get("warm", {})
    add("warm_perf_two_contexts", len(warm) == 2 and all(len(((warm[k]) or {}).get("runs", [])) >= 2 for k in warm) and all(((warm[k] or {}).get("median") or {}).get("ok") for k in warm),
        f"warm={ {k: (v.get('median') or {}).get('n_ok') for k, v in warm.items()} }")
    cold = (results.get("performance") or {}).get("cold") or {}
    add("cold_perf_two_cycles", cold.get("available") is True and cold.get("n_ok") == 2, f"cold={ {k: cold.get(k) for k in ('available','n_ok','n_expected','cold_first_token_s_median','load_s_median','reason')} }")
    ctx = results.get("context") or {}
    add("context_probes_verified", ctx.get("verified_max_context") == 512, f"verified={ctx.get('verified_max_context')} contexts={ {k: (v.get('passed'), v.get('total')) for k, v in (ctx.get('contexts') or {}).items()} }")
    add("cleanup_passed", (results.get("cleanup") or {}).get("passed") is True, str(results.get("cleanup")))
    add("disk_measured", results.get("disk", {}).get("after") is not None, "")
    # BUGFIX (harness 1.0.1): /running entries are dicts; compare model names, not whole dicts.
    own = foreign_running_entries([{"model": "selftest-qwen4", "state": "ready"}], ["selftest-qwen4"])
    mixed = foreign_running_entries([{"model": "selftest-qwen4", "state": "ready"},
                                     {"model": "foreign-model", "state": "ready"}], ["selftest-qwen4"])
    strs = foreign_running_entries(["selftest-qwen4"], ["selftest-qwen4"])
    add("unload_running_dict_own", own == [] and strs == [],
        f"own_dict_foreign={own}; str_entry_foreign={strs}")
    add("unload_running_dict_foreign", len(mixed) == 1 and isinstance(mixed[0], dict),
        f"mixed_foreign={mixed}")
    # end-to-end: /running is now dict-format in the fake server (run_target cleanup above already
    # proved own-only unload passes); now add a foreign model and assert refusal.
    server.loaded = True
    server.extra_running = [{"model": "foreign-model", "state": "ready"}]
    refuse = lifecycle_unload(targets["targets"]["selftest"], True, False)
    server.extra_running = []
    server.loaded = False
    add("unload_foreign_refused_e2e", refuse.get("ok") is False and "foreign" in str(refuse.get("reason")),
        f"refuse={refuse}")
    # BUGFIX (harness 1.0.1): macOS footprint prints `Footprint: <n> B (...)`; parse B/KB/MB/GB.
    fp_samples = [("Footprint: 51446432 B (16384 bytes per page)", 51446432 / 1048576.0),
                  ("Footprint: 2048 KB (16384 bytes per page)", 2.0),
                  ("Footprint: 100 MB (16384 bytes per page)", 100.0),
                  ("Footprint: 2 GB (16384 bytes per page)", 2048.0)]
    fp_parsed = [parse_footprint_mib(t) for t, _ in fp_samples]
    add("footprint_parser", all(v is not None and abs(v - exp) < 1e-6 for v, (_, exp) in zip(fp_parsed, fp_samples)),
        f"parsed={fp_parsed}; expected={[e for _, e in fp_samples]}")
    own_fp = footprint_mib(os.getpid())
    add("footprint_real_process", own_fp is not None and own_fp > 0, f"footprint(self pid)={own_fp} MiB")
    # judge pack + verdicts roundtrip
    pack_path = os.path.join(out_root, "selftest-judge-pack.json")
    jp = collect_judge([run_dir], pack_path)
    pack = read_json(pack_path)
    add("judge_pack_blind", jp["items"] == 1 and len(pack["items"]) == 1 and "config" not in json.dumps(pack["items"][0]) and pack["items"][0]["blind_id"] == rub[0]["blind_id"],
        f"items={jp['items']}")
    verdicts_path = os.path.join(out_root, "selftest-verdicts.json")
    write_json(verdicts_path, {"verdicts": [{"blind_id": rub[0]["blind_id"], "scores": {"c1": 2}, "notes": "selftest", "judge": "selftest-fake"}]})
    report = apply_verdicts(verdicts_path, out_root)
    after = read_json(os.path.join(run_dir, "results.json"))
    add("verdicts_apply_roundtrip", report["runs"]["selftest"]["quality"] == 100.0 and (after.get("quality") or {}).get("score") == 100.0,
        f"quality={report['runs']['selftest']['quality']}")
    # summarize smoke (single config -> baseline only, totals need rubric; just structural)
    try:
        summ = summarize_runs([run_dir], "selftest", os.path.join(out_root, "selftest-suite.json"))
        add("summarize_smoke", "components" in summ and summ["recommendation"]["winner"] == "selftest", str(summ["components"].get("selftest", {}).get("total")))
    except Exception as exc:  # noqa: BLE001
        add("summarize_smoke", False, f"{type(exc).__name__}: {exc}")

    # A-21: --phases probes on a fresh run: calibration + probes + cleanup only; no quality/warm/cold.
    ns2 = argparse.Namespace(**{**vars(ns), "phases_list": ["probes"]})
    r2, ab2 = run_target(ns2, suite, targets, "selftest", out_root, selftest=True)
    rd2 = r2["_run_dir"]
    add("phases_probes_only",
        r2.get("status") == "completed_partial" and r2.get("phases") == ["calib", "probes"]
        and r2.get("requested_phases") == ["probes"]
        and (r2.get("context") or {}).get("verified_max_context") == 512
        and (r2.get("context") or {}).get("probe_max_tokens") == 64
        and r2.get("probe_max_tokens") == 64
        and r2.get("performance", {}).get("warm") == {} and r2.get("performance", {}).get("cold") is None
        and r2.get("quality") is None and r2.get("tasks") == []
        and (r2.get("cleanup") or {}).get("passed") is True
        and (r2.get("resources") or {}).get("n_samples", 0) >= 1,
        f"status={r2.get('status')} phases={r2.get('phases')} requested={r2.get('requested_phases')} "
        f"verified={(r2.get('context') or {}).get('verified_max_context')} "
        f"probe_max_tokens={(r2.get('context') or {}).get('probe_max_tokens')} cleanup={(r2.get('cleanup') or {}).get('passed')} "
        f"samples={(r2.get('resources') or {}).get('n_samples')} dir={os.path.relpath(rd2, ROOT)}")
    server.stop()
    report_obj = {
        "schema": "qwen4-bakeoff-selftest/v1", "version": VERSION, "generated_at": now_iso(),
        "purpose": "Mechanical self-test of scripts/qwen4_bakeoff.py against a local fake OpenAI-compatible server; no heavy/local model was loaded, no services/profile/launchd touched.",
        "environment": {"python": platform.python_version(), "platform": platform.platform(), "mac_ver": platform.mac_ver()[0]},
        "fake_endpoint": base, "run_dir": os.path.relpath(run_dir, ROOT), "suite_check": real_validation["stats"],
        "assertions": checks, "passed": all(c["passed"] for c in checks),
        "failed": [c for c in checks if not c["passed"]],
        "quality_after_fake_verdict": (after.get("quality") or {}).get("score"),
    }
    out_path = os.path.join(DEFAULT_OUT, "selftest-2026-12-29.json")
    write_json(out_path, report_obj)
    print(json.dumps(report_obj, ensure_ascii=False, indent=2))
    return 0 if report_obj["passed"] else 2


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def build_parser():
    p = argparse.ArgumentParser(
        prog="qwen4_bakeoff.py",
        description="Qwen4-35B-A3B bake-off harness (suite + probes + cold/warm perf + resources + disk; stdout/markdown evidence).",
        epilog="Modes: default run; --check-only; --dry-run; --self-test; --collect-judge; --apply-verdicts; --summarize. "
               "Live windows must run under scripts/measure_guard.py --wrap; harness never edits services/profile/launchd/guard. "
               "See docs/qwen4-bakeoff-plan-2026-12-28.md and docs/qwen4-test-suite-2026-12-29.md.",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"qwen4_bakeoff {VERSION}")
    p.add_argument("--suite", default=DEFAULT_SUITE, help="suite.json path (default bench/qwen4-suite/suite.json)")
    p.add_argument("--targets", default=DEFAULT_TARGETS, help="targets.json path (default bench/qwen4-suite/targets.json)")
    p.add_argument("--out-root", default=DEFAULT_OUT, help="artifact root (default bench/qwen4-bakeoff)")
    p.add_argument("--target", default="e1a", help="target id in targets.json: e1a|e1b|e1c (default e1a)")
    p.add_argument("--base-url", help="override target base URL, e.g. http://127.0.0.1:8080/v1 (must be loopback)")
    p.add_argument("--model", help="override model name sent to the endpoint")
    p.add_argument("--api-key-env", help="name of env var holding the Bearer token (optional)")
    p.add_argument("--max-context", type=int, help="override target max_context_tokens (exploratory ctx above it are skipped)")
    p.add_argument("--allow-lifecycle-commands", action="store_true", help="allow configured process stop_cmd/start_cmd for cold start and cleanup (default off)")
    p.add_argument("--allow-non-loopback", action="store_true", help="allow non-loopback URLs (not for this project; explicit override)")
    p.add_argument("--no-cleanup", action="store_true", help="do not unload/stop the target at the end (not recommended)")
    p.add_argument("--phases", metavar="LIST",
                   help="comma-separated subset of phases to run: quality,calib,perf_warm,probes,perf_cold "
                        "(default: all). 'calib' is added automatically when perf_warm/probes/perf_cold are selected; "
                        "cleanup still runs. E.g. --phases probes re-runs only long-context probes for E1b (A-21).")
    p.add_argument("--check-only", action="store_true", help="validate suite.json (schema, counts, balance, checks, ids) and exit")
    p.add_argument("--dry-run", action="store_true", help="validate suite + target and print the planned request count; no network calls")
    p.add_argument("--self-test", action="store_true", help="run the harness against a local fake OpenAI server (no heavy model) and write selftest JSON")
    p.add_argument("--collect-judge", nargs="+", metavar="RUN_DIR", help="merge rubric answers from run dirs into a blind judge pack")
    p.add_argument("--out", help="output path for --collect-judge / --summarize (default bench/qwen4-bakeoff/judge-pack-<ts>.json)")
    p.add_argument("--apply-verdicts", metavar="VERDICTS_JSON", help="apply judge verdicts (blind_id -> criterion scores 0/1/2) to run results")
    p.add_argument("--judge-root", default=DEFAULT_OUT, help="root containing blind-map.json for --apply-verdicts (default bench/qwen4-bakeoff)")
    p.add_argument("--summarize", nargs="+", metavar="RUN_DIR", help="compute decision-matrix components from completed run dirs")
    p.add_argument("--baseline-config", default="e1a", help="baseline config for --summarize relative scoring (default e1a)")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    # --phases parsing (A-21): validated before any work.
    raw_phases = getattr(args, "phases", None)
    if raw_phases:
        phases_list = []
        for tok in raw_phases.split(","):
            tok = tok.strip()
            if not tok:
                continue
            if tok == "all":
                phases_list = list(ALL_PHASES)
                break
            if tok not in ALL_PHASES:
                print(f"[qwen4] unknown phase {tok!r}; allowed: {','.join(ALL_PHASES)}", file=sys.stderr)
                return EXIT_USAGE
            if tok not in phases_list:
                phases_list.append(tok)
        if not phases_list:
            print(f"[qwen4] --phases is empty; allowed: {','.join(ALL_PHASES)}", file=sys.stderr)
            return EXIT_USAGE
        args.phases_list = phases_list
    else:
        args.phases_list = list(ALL_PHASES)
    if args.check_only:
        try:
            v = validate_suite(load_suite(args.suite))
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"ok": False, "errors": [f"{type(exc).__name__}: {exc}"]}, ensure_ascii=False, indent=2))
            return EXIT_STOP
        print(json.dumps(v, ensure_ascii=False, indent=2))
        return EXIT_OK if v["ok"] else EXIT_STOP
    if args.self_test:
        return run_selftest(args)
    if args.collect_judge:
        try:
            r = collect_judge(args.collect_judge, args.out or os.path.join(DEFAULT_OUT, "judge-pack-" + datetime.now().strftime("%Y%m%dT%H%M%S") + ".json"))
        except Exception as exc:  # noqa: BLE001
            print(f"[qwen4] collect-judge failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            return EXIT_CONFIG
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return EXIT_OK
    if args.apply_verdicts:
        try:
            r = apply_verdicts(args.apply_verdicts, args.judge_root)
        except Exception as exc:  # noqa: BLE001
            print(f"[qwen4] apply-verdicts failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            return EXIT_CONFIG
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return EXIT_OK
    if args.summarize:
        try:
            r = summarize_runs(args.summarize, args.baseline_config, args.suite)
        except Exception as exc:  # noqa: BLE001
            print(f"[qwen4] summarize failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            return EXIT_CONFIG
        out = args.out or os.path.join(DEFAULT_OUT, "summary-" + datetime.now().strftime("%Y%m%dT%H%M%S") + ".json")
        write_json(out, r)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return EXIT_OK
    # validate + target resolution for dry-run or run
    try:
        suite = load_suite(args.suite)
        v = validate_suite(suite)
        if not v["ok"] and not args.self_test:
            print(json.dumps({"ok": False, "errors": v["errors"]}, ensure_ascii=False, indent=2), file=sys.stderr)
            return EXIT_STOP
        targets = load_targets(args.targets)
    except SystemExit as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_CONFIG
    except Exception as exc:  # noqa: BLE001
        print(f"[qwen4] config error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    if args.dry_run:
        t = dict(targets["targets"].get(args.target) or {})
        if args.base_url:
            t["base_url"] = args.base_url
        if args.model:
            t["model"] = args.model
        perf = suite["performance"]
        lc = suite["long_context"]
        mc = int(t.get("max_context_tokens") or 10 ** 9)
        n_tasks = len(suite["tasks"])
        n_rubric = sum(1 for x in suite["tasks"] if x["type"] == "rubric")
        n_warm = sum(1 for c in perf["warm_contexts"] if c <= mc) * perf["warm_repeats"]
        n_exp = sum(1 for c in (perf.get("exploratory_warm_contexts") or []) if c <= mc) * perf["warm_repeats"]
        n_probes = sum(1 for c in lc["mandatory_contexts"] if c <= mc) * len(lc["probes"]) + sum(1 for c in (lc.get("exploratory_contexts") or []) if c <= mc) * len(lc.get("exploratory_probe_ids") or [])
        skipped = sorted(set([c for c in (perf.get("exploratory_warm_contexts") or []) + (lc.get("exploratory_contexts") or []) if c > mc]))
        plan = {
            "suite_ok": True, "suite_stats": v["stats"], "target": args.target,
            "target_ready": bool(t.get("base_url") and t.get("model")),
            "base_url": t.get("base_url"), "model": t.get("model"),
            "max_context_tokens": t.get("max_context_tokens"),
            "exploratory_contexts_skipped_above_target_max": skipped,
            "planned_requests": {
                "quality_tasks": n_tasks, "rubric_tasks_for_blind_judge": n_rubric,
                "calibration": 2, "warm_perf_mandatory": n_warm, "warm_perf_exploratory": n_exp,
                "long_context_probes": n_probes, "cold_perf_cycles": perf["cold_repeats"],
                "note": "third warm rep is added only when spread > 10%; filler-scaling retry only when fill ratio is low",
            },
            "params": suite["run_params"],
            "phases_default": ALL_PHASES,
            "phases_selected": list(getattr(args, "phases_list", None) or ALL_PHASES),
            "probe_max_tokens": int((suite.get("long_context") or {}).get("probe_max_tokens", 256) or 256),
            "stop_thresholds": (suite["resources"] or {}).get("stop"),
            "guard_wrap": "python3 scripts/measure_guard.py --wrap --interval 2.0 --baseline-swap-mib <pre> --out bench/qwen4-bakeoff/<config>-<ts>.samples.jsonl -- python3 scripts/qwen4_bakeoff.py --target <config>",
            "network_calls_made": 0,
            "note": "no results yet; dry-run only. E1b/E1c windows require E1-H extended guard self-test + installer evidence.",
        }
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return EXIT_OK
    try:
        results, aborted = run_target(args, suite, targets, args.target, args.out_root)
    except ValueError as exc:
        print(f"[qwen4] target error: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    except Exception as exc:  # noqa: BLE001
        print(f"[qwen4] run failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    print(f"[qwen4] {results['config']} {results['status']} -> {results['_run_dir']}")
    print(f"[qwen4] quality={((results.get('quality') or {}).get('score'))} "
          f"verified_max_context={((results.get('context') or {}).get('verified_max_context'))} "
          f"reliability={((results.get('reliability') or {}).get('score'))}")
    return EXIT_STOP if aborted else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
