#!/usr/bin/env python3
"""Validate bench/qwen4-suite/suite.json for the Qwen4 bake-off.

Checks: schema, task count 24..32, RU/EN balance (12..16 each), 4 categories
(6..10 each, >=3 per language), deterministic 8..24 / rubric >=8, unique ids
matching category+language, deterministic check kinds, rubric anchors 0/1/2,
long-context probes/filler, performance, scoring weights and resource section.

Usage: python3 scripts/qwen4_suite_check.py [path/to/suite.json]
Exit: 0 valid; 2 invalid; 3 file/JSON error.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qwen4_bakeoff import DEFAULT_SUITE, validate_suite  # noqa: E402


def main(argv):
    path = argv[1] if len(argv) > 1 else DEFAULT_SUITE
    try:
        with open(path, "r", encoding="utf-8") as fh:
            suite = json.load(fh)
    except Exception as exc:  # noqa: BLE001
        print(f"cannot load suite {path}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 3
    res = validate_suite(suite)
    if res["ok"]:
        s = res["stats"]
        print(f"OK {path}: tasks={s['tasks']} by_language={s['by_language']} by_category={s['by_category']} "
              f"by_type={s['by_type']} rubric_criteria={s['rubric_criteria']} probes={s['long_context'].get('probes')}")
    else:
        print(f"INVALID {path}:")
        for err in res["errors"]:
            print(f"  - {err}")
    return 0 if res["ok"] else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
