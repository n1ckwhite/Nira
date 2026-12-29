# Local development commands

Run from the checkout root. GNU Make is optional. Each alias calls the same Python script. See [README](../README.md) for prerequisites and the manual restart check.

| Alias | Python command and behavior |
|---|---|
| make setup | `python3 scripts/dev.py setup` creates or reuses .venv, installs pins and runs pip check. Installation may require network access. |
| make migrate | `python3 scripts/dev.py migrate` applies migrations in NIRA_DATA_DIR (default data/) with pre-upgrade backup. |
| make run | `python3 scripts/dev.py run` starts Uvicorn at 127.0.0.1:8000. Migrate first. |
| make lint | `python3 scripts/dev.py lint` forces compileall on app, scripts and tests. Syntax only. |
| make test | `python3 scripts/dev.py test` runs pytest -q. |
| make smoke | `python3 scripts/dev.py smoke` runs the HTTPX ASGI project and issue restart test, including history checks. |
| make check | `python3 scripts/dev.py check` runs lint, test and smoke in order and stops on failure. |
| make backup DB=data/nira.sqlite3 OUTPUT=data/snapshot.bak | `python3 scripts/dev.py backup --db data/nira.sqlite3 --output data/snapshot.bak` |

Test and smoke override the data directory and clear the OpenRouter key in child processes. Backup opens the explicit source read-only and uses SQLite backup and integrity_check. The output directory must exist and support hard links for publication without overwrite. Restore to a separate file is tested. Full restore tooling remains deferred to F10.

## Optional developer navigation
See docs/CODE_NAVIGATION.md. `rg` is optional if installed; use Git or agent-native search otherwise. Do not add search tooling to requirements.txt, bootstrap or mandatory make targets. No automatic package installation. Python AST symbol listing is deferred until evidence justifies it.
