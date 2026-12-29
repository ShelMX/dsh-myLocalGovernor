# dsh-myLocalGovernor

A governor-first local LLM runtime for DSH on macOS: one owner of model residency, memory, placement, leases and TTL.

[![ci](https://github.com/ShelMX/dsh-myLocalGovernor/actions/workflows/ci.yml/badge.svg)](https://github.com/ShelMX/dsh-myLocalGovernor/actions/workflows/ci.yml)
[![release](https://img.shields.io/github/v/release/ShelMX/dsh-myLocalGovernor)](https://github.com/ShelMX/dsh-myLocalGovernor/releases)
[![license](https://img.shields.io/badge/license-MIT%20%2F%20CC%20BY%204.0-blue)](LICENSE)

[Русский](README.md) · English · [中文](README.zh.md)

**Contents:** [Status and platforms](#status-and-platforms) · [Features](#features) · [Diagram](#diagram) · [Installation](#installation) · [Configuration](#configuration) · [Dependencies](#dependencies) · [Security](#security) · [Development](#development) · [Releases](#releases) · [Limitations](#limitations) · [License](#license)

> **Warning: this is not working software.** The repository contains plan v1.1 (approved by the user on 2026-12-29), protocols, research and a test suite for stage M0. The governor code, plugin, installer and tests have not been written yet; everything below describes the target behaviour unless stated otherwise.

## Status and platforms

| Parameter | Value |
|---|---|
| State | plan / M0; plan v1.1 approved by the user on 2026-12-29; no working software yet |
| OS | macOS 14+ on Apple Silicon; target reference is 24 GB unified memory; documentation checks were run on macOS 26.5.2 |
| DSH | Desktop 0.4.0-rc.1 (target; DSH is not required at stage M0) |
| Runtime | Python 3.12 (planned; the documentation checks run on Python 3.11+) |
| Data | state in `~/.dsh/local-llm/`; engines are llama-swap, Ollama and LM Studio; cloud providers stay outside the contour |
| Ports | `127.0.0.1` only: governor 8790 (dev) / 8080 (after cutover), llama-swap 8081, Ollama 11434, LM Studio 1234 |
| Version | no manifest yet; a release, a tag and `version-tag.yml` appear only after the first owner acceptance |
| Qwen4 bake-off | completed 2026-12-29: E1b recommended (GSQ-RCO IQ3_XXS + Strata-Metal, 262 144; Quality 96.61, Total 84.98); AP-08 pending; not exposed in DSH |

## Features

Target behaviour from the plan; none of these items is implemented or verified at stage M0:

| Feature | What it does | Limit |
|---|---|---|
| One `local-hub` in DSH | DSH sees a single local chat provider; only models with `expose_to_dsh` enter the catalogue | cloud providers, decision and embedding stay outside `local-hub` |
| `active` / `job` / `warm` leases | TTL, renew, idempotency, `acquire_set`, preempt only for opt-in `job`, `suspended` auto-restores | `active` is not interrupted within the governor perimeter |
| Memory admission | `usable = min(RAM − base − margin, Metal − margin)`; one heavy model at a time; after load the prediction is compared with actuals | unmeasured configurations are fail-closed |
| Roles and hot sets | the client asks for a role; the governor picks the model, engine and placement; fallback returns `selected_model` | the hot-set reserve is protected, other `warm` models are evictable |
| API kinds | chat over HTTP `/v1`; decision, embedding and rerank over a Unix socket | decision and embedding are not exposed to DSH |
| Engine adapters | llama-swap (llama.cpp and Fermion-runner), Ollama, LM Studio | Qwen4: E1b (Strata-Metal) recommended, AP-08 pending; DSH exposure, MLX, native Fermion and rerank are gated M8 |
| Secure by default | loopback and Unix socket, state directory `0700`, socket and admin token `0600`, separate chat/admin tokens, JSON ≤ 2 MiB | request bodies, images, headers and secrets are never logged |
| Observability | `/health`, `/status`, a JSONL journal of leases and consumers | no request bodies and no token values |
| Zero-downtime migration | a two-phase cutover while the old bridge is alive; rollback removes only our own insert | external clients are never killed; foreign loads are only displayed |

## Diagram

Not applicable: there is no UI and no implemented diagram yet. The target architecture and data-flow diagram are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), with details in [chapter 02](docs/local-llm/02-architecture.md).

## Installation

Not applicable because the product is at the plan/M0 stage and cannot be installed yet: there is no plugin, service, installer or manifest. `install.sh` and an installation check will appear no earlier than M7.

To check the repository itself (documents and secrets):

```bash
git clone https://github.com/ShelMX/dsh-myLocalGovernor.git
cd dsh-myLocalGovernor
bash scripts/verify.sh   # expected: verify: OK
```

The full protocol for an agent is in [`AGENTS.md`](AGENTS.md); target parameters are in [`docs/CONFIG.md`](docs/CONFIG.md).

## Configuration

Target values from the plan; there is no configuration file in the repository yet. The full list is in [`docs/CONFIG.md`](docs/CONFIG.md).

| Parameter | Default (plan) | Meaning |
|---|---|---|
| Governor HTTP | `127.0.0.1:8790` (dev), `127.0.0.1:8080` (prod after cutover) | OpenAI-compatible `/v1` for local chat only |
| `llama-swap` | `127.0.0.1:8081` | existing llama.cpp/Fermion engine; the governor uses it as an adapter |
| `Ollama` / `LM Studio` | `127.0.0.1:11434` / `127.0.0.1:1234` | additional engines; loopback is mandatory |
| `metal_margin` / `ram_margin` | 1 GiB / 2 GiB | initial admission defaults; calibration is a separate decision |
| `state_dir` | `~/.dsh/local-llm/` | `daemon.sock`, ledger and journal; permissions `0700` |
| `engine_ttl` | 900 s | llama-swap engine TTL until M7; lease TTL belongs to the governor |
| `LOCAL_HUB_CHAT_TOKEN` | value from the DSH credential store | chat token; never written to the repository or the home patch |
| `json_body_limit` | 2 MiB | request body limit; images follow the open A/B decision |

## Dependencies

Not applicable at the plan stage: there is no dependency manifest and no installable product. The target contour relies on DSH Desktop 0.4.0-rc.1, Python 3.12, llama.cpp/llama-swap, Ollama and LM Studio; their roles and limits are described in [chapter 03](docs/local-llm/03-engines-models.md). Whenever a dependency is added, its minimum verified version and licence are recorded; AGPL packages are not accepted into the product.

## Security

- There are no secrets in the repository; CI runs `scripts/repo_secret_scan.py` and fails on a match.
- The target contour listens only on loopback and a Unix socket; no ports are opened to the outside.
- The state directory `~/.dsh/local-llm/` is `0700`; the socket and admin token are `0600`; the chat token lives in the DSH credential store.
- Chat and admin tokens are separate; requests without a token, with a foreign Origin or from outside loopback are rejected.
- Request bodies, images, headers, tokens and prompts never reach logs or journals.
- Foreign processes and loads are never killed; the governor reports them as foreign.
- Report vulnerabilities through a private GitHub security advisory, not a public issue: [`SECURITY.md`](SECURITY.md).

## Development

```bash
python3 scripts/repo_secret_scan.py .   # OK: секретов не найдено
python3 scripts/check_docs.py .         # OK: docs checks passed
python3 scripts/qwen4_suite_check.py     # suite check: 32 tasks
bash scripts/verify.sh                  # all of the above: verify: OK
```

CI — [`.github/workflows/ci.yml`](.github/workflows/ci.yml): secret scan, internal-name scan, documentation checks (required files, links, plan block markers, language switch). Release gates are the repository-formatting standard checklist (§9, an internal workspace document). The agent procedure is in [`AGENTS.md`](AGENTS.md); the document map is in [`docs/README.md`](docs/README.md). Qwen4 bake-off is complete: the report, verifier memo and runbook are in `docs/`; E1b is recommended and AP-08 is pending; raw artefacts are not in the repository.

## Releases

[`CHANGELOG.md`](CHANGELOG.md) and [Releases](https://github.com/ShelMX/dsh-myLocalGovernor/releases).

There are no releases or tags yet: a version number, a tag and a GitHub Release appear only after the first owner acceptance. Until then changes accumulate in `[Unreleased]`.

## Limitations

- Not working software: the product is not implemented; the repository holds only documents, protocols, the test suite, harness and Qwen4 bake-off report, and documentation checks; there is no installer, plugin or daemon.
- Memory and speed numbers in the plan are estimates or individual historical observations marked as such in the text; measured bake-off results are in the report, with AP-08 pending.
- The target platform is macOS 14+ on Apple Silicon with 24 GB; Linux, Windows and other memory sizes have not been verified.
- An external client, including a direct call to llama-swap `:8081`, can evict a model; the `active` guarantee applies only inside the governor perimeter.
- A 1M context, two heavy models at once and unmeasured hot sets on 24 GB are not promised; unmeasured configurations are rejected until calibration.
- DSH exposure of Strata-Metal/LiteRT-LM, MLX, native Fermion and rerank require a separate M8 decision; ComfyUI/diffusion is out of scope.

## License

MIT (code) / [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (docs).
Full text — [`LICENSE`](LICENSE).
