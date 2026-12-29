# Latest checkpoint

- 2026-12-29 · task/NIRA-002 based on task/NIRA-001 (8c3bc06), local only, no push.
- NIRA-002 DONE. app/main.py, app/config.py, .env.example, requirements.txt, pytest.ini, tests/test_bootstrap.py and README.md. Local .venv ready.
- Fresh macOS Python 3.12.13 venv install, pip check, import, pytest -q and HTTP smoke exited 0. Two tests passed. FastAPI warns about deprecated opentelemetry._logs.
- GET http://127.0.0.1:8000/health returned 200 without key. Server stopped. No DB or migrations yet.
- Astra Linux and Python 3.10 runtime unverified. No local blocker.
- Next NIRA-003, SQLite, UoW and migration 001. Use temporary DB tests for seed, keys, rollback, checksum and repeated startup.
