# NIRA-001 — inspect environment and repository

Stage F0; requirements: fixed stack and local launch. Read AGENTS.md, docs/ARCHITECTURE.md, docs/adr/0001-core-decisions.md, docs/DEV_COMMANDS.md. Skills: session-management, architecture, quality.

Inspect branch/status/log and actual tracked files; do not overwrite. Record actual OS (`cat /etc/os-release` where available), `python3 --version`, `python3 -c "import sqlite3; print(sqlite3.sqlite_version)"`, `python3 -m venv --help`, `git --version`, optional `make --version`. Distinguish agent sandbox from user's Astra target. No sudo or installation here; no API key needed. Identify dependency constraints and actual shell/network permissions. If target inaccessible record as unverified, don't claim compatibility. Check whether agent automatically discovers skills; manual reading works regardless. Inspect ADRs for contradictions only, don't restart architecture.

Acceptance: STATUS contains actual observations/commands and limitations; BACKLOG NIRA-001 Done only when available environment inspected and target limitations clearly recorded; if blocked from any inspection mark blocked. HANDOFF next NIRA-002 with specific constraints. Do not create application code as part of this task.
