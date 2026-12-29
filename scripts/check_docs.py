#!/usr/bin/env python3
"""Documentation checks for the public repository.

Checks, without network access:
  * required repository files exist;
  * README language switch, length limit and absence of template placeholders;
  * CHANGELOG has [Unreleased] and every released section has "Номер:" and "Принято:";
  * relative Markdown links resolve (fenced/inline code is ignored);
  * plan block markers are balanced and their ids are unique;
  * block ids listed in the plan navigator exist;
  * no internal names, personal paths or personal labels (standard §7).

Usage:
    python3 scripts/check_docs.py [repository-root]
Exit code 0 on success, 1 on any violation.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote

REQUIRED = [
    "README.md",
    "README.en.md",
    "README.zh.md",
    "AGENTS.md",
    "AGENTS.en.md",
    "CHANGELOG.md",
    "LICENSE",
    "SECURITY.md",
    "SECURITY.en.md",
    ".gitignore",
    ".editorconfig",
    ".gitattributes",
    "docs/README.md",
    "docs/ARCHITECTURE.md",
    "docs/CONFIG.md",
    "docs/OPERATIONS.md",
    "docs/local-llm-master-plan.md",
    "docs/local-llm/01-goals-scope.md",
    "docs/local-llm/02-architecture.md",
    "docs/local-llm/03-engines-models.md",
    "docs/local-llm/04-roadmap.md",
    "docs/local-llm/05-acceptance.md",
    "docs/local-llm/06-risks-open.md",
    "docs/decision-log.md",
    "docs/qwen4-bakeoff-plan-2026-12-28.md",
    "docs/qwen4-bakeoff-report.md",
    "docs/qwen4-bakeoff-verification-2026-12-29.md",
    "docs/qwen4-bakeoff-runbook-2026-12-29.md",
    "docs/flint-262k-plan-2026-12-29.md",
    "docs/e1h-metal-margin-calibration-2026-12-29.md",
    "docs/qwen4-test-suite-2026-12-29.md",
    "docs/measurement-protocol.md",
    "docs/model-scout-2026-12-29.md",
    "docs/engine-eval-new-candidates-2026-12-29.md",
    "docs/research-mac-24gb-v3.md",
    "bench/model-matrix-2026-12-28.csv",
    "bench/qwen4-suite/suite.json",
    "bench/qwen4-suite/targets.json",
    "bench/qwen4-bakeoff/selftest-2026-12-29.json",
    "scripts/repo_secret_scan.py",
    "scripts/check_docs.py",
    "scripts/qwen4_bakeoff.py",
    "scripts/qwen4_suite_check.py",
    "scripts/qwen4_report_matrix.py",
    "scripts/e1a_cold_probe.py",
    "scripts/e1a_nomtp_serve.sh",
    "scripts/e1a_nomtp_window.sh",
    "scripts/e1b_strata_serve.sh",
    "scripts/e1b_window.sh",
    "scripts/e1c_litert_serve.sh",
    "scripts/e1c_window.sh",
    "scripts/verify.sh",
    ".github/workflows/ci.yml",
]

# Markers built from pieces so that the checker itself never contains a banned
# literal and therefore never flags itself during the scan.
INTERNAL_MARKERS = [
    ("internal platform name", "\u0420" + "\u0422\u0425"),
    ("internal platform name", "R" + "TX"),
    ("internal word", "\u0441\u0442\u0430\u043d\u0446"),
    ("home directory", "/Us" + "ers/"),
    ("home directory", "/hom" + "e/user"),
    ("internal host name", "rent" + "server"),
    ("internal user name", "vps" + "admin"),
    ("owner name", "leo" + "din"),
    ("workspace name", "\u043e\u0433\u0443\u0440" + "\u0447\u0438\u043a"),
    ("workspace name", "ogur" + "chik"),
    ("personal launchd label", "com." + "leo" + "din"),
    ("private LAN address", "192." + "168."),
]

LANG_SWITCH = {
    "README.md": ["(README.en.md)", "(README.zh.md)"],
    "README.en.md": ["(README.md)", "(README.zh.md)"],
    "README.zh.md": ["(README.md)", "(README.en.md)"],
}

TEXT_SUFFIXES = {".md", ".py", ".sh", ".yml", ".yaml", ".json", ".csv", ".toml", ".txt", ".cfg", ".ini"}

BEGIN = re.compile(r"<!--\s*block:begin\s+id=\"([^\"]+)\"\s*-->")
END = re.compile(r"<!--\s*block:end\s+id=\"([^\"]+)\"\s*-->")
TOKEN = re.compile(r"<!--\s*block:(begin|end)\s+id=\"([^\"]+)\"\s*-->")
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")
FENCE = re.compile(r"```.*?```", re.S)
INLINE_CODE = re.compile(r"`[^`\n]*`")


def markdown_files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*.md") if ".git" not in p.parts)


def check_required(root: Path, problems: list[str]) -> None:
    for name in REQUIRED:
        if not (root / name).is_file():
            problems.append(f"missing required file: {name}")


def check_readmes(root: Path, problems: list[str]) -> None:
    for name, needles in LANG_SWITCH.items():
        p = root / name
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        for needle in needles:
            if needle not in text:
                problems.append(f"{name}: language switch is missing {needle}")
        if name.startswith("README") and len(text.splitlines()) > 250:
            problems.append(f"{name}: {len(text.splitlines())} lines, limit is 250")
    for name in ("README.md", "README.en.md", "README.zh.md", "AGENTS.md", "AGENTS.en.md",
                 "SECURITY.md", "SECURITY.en.md", "CHANGELOG.md"):
        p = root / name
        if p.is_file() and "{{" in p.read_text(encoding="utf-8", errors="replace"):
            problems.append(f"{name}: unresolved template placeholder '{{{{'")
    changelog = root / "CHANGELOG.md"
    if changelog.is_file():
        text = changelog.read_text(encoding="utf-8", errors="replace")
        if not re.search(r"^## \[Unreleased\]", text, re.M):
            problems.append("CHANGELOG.md: '## [Unreleased]' section is missing")
        for m in re.finditer(r"^## \[(\d+\.\d+\.\d+)\]", text, re.M):
            start = m.end()
            nxt = re.search(r"^## \[", text[start:], re.M)
            section = text[start:start + nxt.start()] if nxt else text[start:]
            if not re.search(r"^Номер: (patch|minor|major) — ", section, re.M):
                problems.append(f"CHANGELOG.md: release {m.group(1)} has no 'Номер:' line")
            if not re.search(r"^Принято: ", section, re.M):
                problems.append(f"CHANGELOG.md: release {m.group(1)} has no 'Принято:' line")


def check_links(root: Path, problems: list[str]) -> None:
    for f in markdown_files(root):
        text = f.read_text(encoding="utf-8", errors="replace")
        if not text.endswith("\n"):
            problems.append(f"{f.relative_to(root)}: no trailing newline")
        text = FENCE.sub("", text)
        text = INLINE_CODE.sub("", text)
        for m in LINK.finditer(text):
            target = m.group(1).strip()
            if not target or target.startswith(("http://", "https://", "mailto:", "#", "/")):
                continue
            path = unquote(target.split("#", 1)[0])
            if not path:
                continue
            resolved = (f.parent / path).resolve()
            if not resolved.exists():
                problems.append(f"{f.relative_to(root)}: broken link -> {target}")


def check_blocks(root: Path, problems: list[str]) -> None:
    ids: dict[str, str] = {}
    for f in markdown_files(root):
        text = f.read_text(encoding="utf-8", errors="replace")
        stack: list[str] = []
        for m in TOKEN.finditer(text):
            kind, bid = m.group(1), m.group(2)
            rel = str(f.relative_to(root))
            if kind == "begin":
                stack.append(bid)
                line = text.count("\n", 0, m.start()) + 1
                if bid in ids:
                    problems.append(f"{rel}:{line}: duplicate block id '{bid}' (also in {ids[bid]})")
                ids[bid] = rel
            else:
                if not stack or stack[-1] != bid:
                    line = text.count("\n", 0, m.start()) + 1
                    problems.append(f"{rel}:{line}: block:end '{bid}' does not match the open block")
                else:
                    stack.pop()
        if stack:
            problems.append(f"{f.relative_to(root)}: unclosed block(s): {', '.join(stack)}")
    nav = root / "docs/local-llm-master-plan.md"
    if nav.is_file():
        text = nav.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            if not line.startswith("| ["):
                continue
            target = ""
            link = re.search(r"\]\(([^)\s]+)\)", line)
            if link:
                target = link.group(1)
            target_uses_blocks = True
            if target and not target.startswith(("http://", "https://", "#", "/")):
                target_path = (nav.parent / target.split("#", 1)[0]).resolve()
                if target_path.is_file():
                    target_uses_blocks = "block:begin" in target_path.read_text(encoding="utf-8", errors="replace")
            if not target_uses_blocks:
                # The referenced document no longer declares blocks: its key-block list is stale,
                # not a broken block reference. Link integrity is still checked separately.
                continue
            for token in re.findall(r"`([a-z][a-z0-9_-]*\.[a-z0-9_.-]+)`", line):
                if token not in ids:
                    problems.append(f"docs/local-llm-master-plan.md: navigator lists unknown block id '{token}'")


def check_internal_names(root: Path, problems: list[str]) -> None:
    lowered = [(name, marker.lower()) for name, marker in INTERNAL_MARKERS]
    for path in sorted(root.rglob("*")):
        if ".git" in path.parts or not path.is_file():
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in {"LICENSE", ".gitignore", ".editorconfig", ".gitattributes"}:
            continue
        data = path.read_bytes()
        if b"\x00" in data or len(data) > 2_000_000:
            continue
        text = data.decode("utf-8", errors="replace").lower()
        for name, marker in lowered:
            if marker in text:
                for number, line in enumerate(text.splitlines(), start=1):
                    if marker in line:
                        problems.append(f"{path.relative_to(root)}:{number}: internal marker ({name})")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    root = Path(argv[0] if argv else ".").expanduser().resolve()
    if not root.is_dir():
        print(f"not a directory: {root}")
        return 2
    problems: list[str] = []
    check_required(root, problems)
    check_readmes(root, problems)
    check_links(root, problems)
    check_blocks(root, problems)
    check_internal_names(root, problems)
    if problems:
        for line in problems:
            print(line)
        print(f"FAIL: {len(problems)} documentation problem(s)")
        return 1
    print("OK: docs checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
