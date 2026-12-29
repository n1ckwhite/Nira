# Latest checkpoint

- 2026-12-29 · task/NIRA-003 from task/NIRA-002 (f1a472b), local only, no push.
- NIRA-003 DONE. app/db/{connection,uow,migrate}.py, Settings.database_path, migrations/001_foundation.sql, README.md, tests/integration/test_database.py.
- .venv/bin/pytest -q exited 0, 9 passed, existing FastAPI/OpenTelemetry warning. Temporary CLI migration twice exited 0, integrity and FK checks clean.
- Tested atomic rollback, checksum/newer DB rejection, synthetic upgrade, backup and separate restore. No user data touched. Astra and Python 3.10 unverified. No local blocker.
- Next NIRA-004. Create/list/read projects and issues with validation and atomic domain_events. Copy the projectless workflow template into each project, remapping state IDs. Use unit_of_work(settings.database_path) for writes. Keep 001 immutable.
