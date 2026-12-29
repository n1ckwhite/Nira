# Development status — architecture kit v1.4

## F0 inspection (2026-12-29, task/NIRA-001)

- Started from clean `main...origin/main` at `26245a1` (`git status --short --branch`). `git ls-files` showed 48 documentation/config files. Application, tests, migration and backup scripts, dependency pins and Makefile are absent.
- F0 inspection complete. ADR-0001 has no observed conflict with local checks. ROADMAP also lists layout under F0. The task card excludes application code and docs/DEV_COMMANDS.md assigns bootstrap to NIRA-002. Layout remains pending. Implementation gates are unverified.

### Local agent checks (exit 0)

| Command | Observation |
|---|---|
| `sw_vers`, `uname -sm` | macOS 26.5.1 (25F80), Darwin arm64. No readable /etc/os-release |
| `python3 --version` | Python 3.12.13 |
| `python3 -c "import sqlite3; print(sqlite3.sqlite_version)"` | SQLite 3.53.3 linked to Python |
| `python3 -m venv --help` | CLI available. Environment creation and package installation untested |
| `git --version`, `make --version`, `rg --version` | Apple Git 2.50.1, GNU Make 3.81, ripgrep 16.0.0 |

Local zsh and Git branch creation worked. Session permissions allow filesystem writes and network access. No external connectivity or remote write test performed. Codex automatically listed all 17 tracked project skills. ASTRA 3 skill discovery and permissions remain unknown.

### Target and next step

No Astra Linux host available. Repeat version and venv checks there before claiming compatibility. Python >=3.10 is provisional. Avoid version-specific SQLite features until verified. For NIRA-002 verify and pin FastAPI, Uvicorn, Jinja2 and required dependencies, bind to 127.0.0.1 and support keyless operation with the fake provider. No installations or runtime tests in F0. See BACKLOG.md and HANDOFF.md.
