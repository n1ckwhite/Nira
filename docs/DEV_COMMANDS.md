# Local development commands — implementation contract

These commands are planned, not executable yet in the documentation-only repository. NIRA-002 establishes bootstrap, NIRA-003 migrations, NIRA-006 finishes scripts/Makefile and verifies actual commands. Prefer Python scripts as portable source of truth; Makefile thin aliases only if GNU Make available. No mandatory Make installation, sudo, Docker, CI or external runtime besides OpenRouter. README must state actual commands and prerequisites after implementation.

| Alias | Contract / proposed equivalent |
|---|---|
| make setup | python3 scripts/dev.py setup — create .venv, install verified pinned dependencies; explicit network may be required |
| make run | python3 scripts/dev.py run — use venv, localhost Uvicorn, no network except intentional LLM |
| make migrate | python3 scripts/dev.py migrate — explicit configured DB, backup before upgrades |
| make test | python3 scripts/dev.py test — pytest -q, temporary DB, fake LLM |
| make lint | python3 scripts/dev.py lint — verified linter or documented stdlib checks; report limitations |
| make smoke | python3 scripts/dev.py smoke — temporary DB, exercise actual app via HTTP/TestClient and persistence |
| make check | python3 scripts/dev.py check — lint + test + smoke; propagate nonzero failures |
| make backup | python3 scripts/dev.py backup — explicit DB and backup path; SQLite backup API, no destructive restore |

Script uses sys.executable/venv interpreter consistently, subprocess argument lists, exits nonzero on errors, never logs secret. No automatic backup or migration against real data during tests. Test setup twice for idempotence; smoke does not require OpenRouter. Backup/restore full acceptance evolves through F10; do not advertise a target that is not implemented. If environment cannot run a command, record why and remaining gate in STATUS. Do not create a Makefile full of success-printing stubs.

## Optional developer navigation
See docs/CODE_NAVIGATION.md. `rg` is optional if installed; use Git or agent-native search otherwise. Do not add search tooling to requirements.txt, bootstrap or mandatory make targets. No automatic package installation. Python AST symbol listing is deferred until evidence justifies it.
