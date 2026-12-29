# Security policy

**Status:** applies to the repository and the target product (plan / M0). The product is not implemented yet; reports about documentation and protocols are welcome as well.

## How to report

A private GitHub security advisory (`Security` → `Report a vulnerability`). Do not use a public issue: it discloses the problem before a fix. Describe the affected file or component, reproduction steps and impact; do not attach real tokens or personal data.

## What counts as a secret

- tokens, API keys, passwords, session cookies, private keys (`-----BEGIN … PRIVATE KEY-----`);
- connection strings containing a login and password;
- values from the DSH credential store, `~/.dsh/profiles/**` and the local state directory `~/.dsh/local-llm/`;
- governor chat and admin tokens, ledger and journal contents if request bodies or headers leaked into them;
- `.env`, `*.pem`, `*.key`, `*.p12` files, dumps and backups.

## What we promise

- Secrets never leave the owner's machine; they are not in the repository or in logs. The target CLI prints field names and state, never values.
- The target governor listens only on loopback and a Unix socket; the state directory is `0700`, the socket and admin token are `0600`; chat and admin tokens are separate. No ports are opened outward; external access is configured by the owner.
- Request bodies, images, headers, tokens and prompts are never written to logs, journals or measurement artefacts.
- CI runs `scripts/repo_secret_scan.py`; a match fails the build. In addition, `scripts/check_docs.py` looks for internal names and personal paths.
- Foreign processes and loads are never killed; the governor reports them as foreign.

## What is not a vulnerability

- Local access to a key or token file with `0600` permissions by the same user, or to the state directory `0700`.
- A model being evicted by an external client, including a direct call to llama-swap `:8081`: this is a documented boundary, not a vulnerability. The `active` guarantee applies only inside the governor perimeter.
- Weights, licences and vulnerabilities of third-party models and engines (llama.cpp, llama-swap, Ollama, LM Studio, DSH): report those to their authors; we track them in dependencies and the licence table.
- A bug in the memory admission formula alone, without bypassing access limits.
