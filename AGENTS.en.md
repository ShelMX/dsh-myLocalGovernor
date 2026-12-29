# Agent rules: dsh-myLocalGovernor

Product: a governor-first local LLM runtime for DSH on macOS — one owner of residency, memory, placement, leases and TTL. Environment: macOS 14+ on Apple Silicon (24 GB reference), DSH Desktop 0.4.0-rc.1, Python 3.12. Section order follows the repository-formatting standard (§6, an internal workspace document). A step is skipped only with the note "not applicable because …".

**Current stage: plan / M0.** The repository contains documents, protocols, the Qwen4 bake-off test suite and harness, and documentation checks. There is no installer, plugin, service, daemon or code test suite.

## 1. Conformance check

| What | Command | Expected |
|---|---|---|
| OS | `sw_vers -productVersion` | macOS 14+; verified on 26.5.2 (Apple Silicon, 24 GB) |
| DSH | `dsh --version` | not applicable at M0: the product is not installed; target version ≥ 0.4.0-rc.1 |
| Python | `python3 --version` | 3.11+ for the documentation checks; target runtime is 3.12 |
| Repository | `git rev-parse --is-inside-work-tree` | `true` |
| Installer | `test -f install.sh` | not applicable: the file does not exist until M7 |
| Secrets | `python3 scripts/repo_secret_scan.py .` | `OK: секретов не найдено` |
| Documents | `python3 scripts/check_docs.py .` | `OK: docs checks passed` |
| Qwen4 suite | `python3 scripts/qwen4_suite_check.py` | `OK …: tasks=32 …` |

If any applicable item does not match → **stop**, name the item and what was expected. Items marked "not applicable" are not a failure at stage M0.

## 2. Porting

Not applicable at stage M0: there is nothing to install. Target platforms are macOS 14+ on Apple Silicon; Linux, Windows and other memory sizes have not been verified and are considered unknown. When an installer exists, this section will name the file and line for another OS/DSH; there are no such files today.

## 3. Installation

Not applicable because the product cannot be installed yet: `install.sh`, the `@local/local-models` plugin, the governor service and `scripts/install.sh` will appear no earlier than M7. The planned post-install check is `scripts/verify.sh`; today it checks secrets, documents and the Qwen4 suite and prints `verify: OK`.

Checking the repository itself (this is not a product installation):

```bash
git clone https://github.com/ShelMX/dsh-myLocalGovernor.git
cd dsh-myLocalGovernor
bash scripts/verify.sh   # expected: verify: OK
```

After a future installation: the DSH profile must show a single provider `local-hub`, and `~/.dsh/local-llm/` must contain the socket and ledger; plugin load is confirmed through DSH status. Those steps will arrive with the code and will be verified on a clean machine.

## 4. Dependencies

Not applicable because there is no dependency manifest and no installable product. Target external components: DSH Desktop 0.4.0-rc.1, Python 3.12, llama.cpp/llama-swap, Ollama and LM Studio (see `docs/local-llm/03-engines-models.md`). When adding a dependency: record the minimum verified version, check the licence (no AGPL in the product) and run the post-install check.

## 5. Configuration

Not applicable because there is no configuration file or service yet; the plan values are listed in `docs/CONFIG.md` and README §5. Once it exists: values are entered by the human; secrets (chat/admin tokens) are in the DSH credential store or a `0600` file, and the agent receives only a path or variable name, never the value. Success checks and rollback will be documented here after implementation.

## 6. Update and rollback

- Today (documents): `git pull --ff-only`; rollback — `git checkout <previous commit>`; run `bash scripts/verify.sh` after rollback.
- Plan sync: replace `docs/local-llm-master-plan.md`, `docs/local-llm/*.md`, `docs/decision-log.md` and the protocols with the versions from the project working directory; then check block markers and links with `python3 scripts/check_docs.py .`.
- Product: update and rollback are not applicable until a version and installer exist; migrations and returning to a previous tag will arrive with M7.

## 7. Behaviour rules

- Never read or print secrets; the human enters values.
- Do not change the live `~/.dsh/profiles/**` profile, services, launchd or local models as part of this repository.
- Any live model load/unload happens only in an agreed window with an explicit "yes" and according to `docs/measurement-protocol.md`.
- Read the plan and the decision log first; if something conflicts, report it instead of choosing silently.
- Gate: `bash scripts/verify.sh` (secrets, internal names, documents, Qwen4 suite). On failure — stop, name the item, publish nothing.
- Do not create a tag or Release before the first owner acceptance; changes accumulate in `[Unreleased]`.
- Never kill external processes or foreign loads; the governor reports them as foreign.
- Internal workspace artefacts (baseline, hardening, provider-probe, migration table, guard) must not be copied into the public repository without filtering per standard §7.

## 8. What must not be changed

- The owner's live DSH profile, home patch, services, launchd and models.
- Public contracts: provider id `local-hub`, operation names and API kinds (`chat`, `decision`, `embedding`, `rerank`), error format and lease states.
- Canonical plan decisions without a separate owner decision (A-*, AP-*, SCOUT-1).
- The data/ledger schema without a migration and without updating the protocol.
- Secrets and personal data: they do not belong in the repository.
- Other people's files and the wording of the task.

Verified: macOS 26.5.2 (Apple Silicon, 24 GB), 2026-12-29 — `bash scripts/verify.sh` and `python3 scripts/check_docs.py .`; installation was not tested because the product is not installable at stage M0.
