# Latest checkpoint

- 2026-12-29 · task/NIRA-006 from task/NIRA-005 (7c4f805), local only, no push.
- NIRA-006 DONE. scripts/dev.py, Makefile, tests/integration/test_dev.py, README.md, docs/DEV_COMMANDS.md. Backup requires explicit paths and a destination directory supporting hard links.
- Clean make setup twice, targeted backup tests (2), make check (syntax, 21 tests and 1 smoke), temporary HTTP restart harness with migrate and backup all exited 0. Existing FastAPI/OpenTelemetry warning. See STATUS.md for commands. Servers stopped, no user DB used.
- No local blocker. Astra and Python 3.10 unverified. Next NIRA-007, review F1 acceptance and ADRs before closing the stage.
