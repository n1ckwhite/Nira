# Latest checkpoint

- 2026-12-29 · task/NIRA-004 from task/NIRA-003 (4bd4cd5), local only, no push.
- NIRA-004 DONE. app/main.py, app/modules/projects/{routes,schemas,service,repository}.py, app/templates/, app/static/css/, tests/integration/test_projects.py, README.md. Migration 001 unchanged.
- /projects → /projects/{id} → /projects/{id}/issues/{number}. Workspace 1 initialized on first project with local calendar date, actor user. Subsequent events use stored virtual date. Per-process CSRF for full forms.
- .venv/bin/pytest -q tests/integration/test_projects.py exited 0 (7 passed). .venv/bin/pytest -q exited 0 (16 passed, existing FastAPI/OpenTelemetry warning). Concurrent numbers, rollback, scoped reads and restart covered.
- Temporary HTTP smoke with NIRA_DATA_DIR isolated, .venv/bin/python -m app.db.migrate and .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 51842. POST both forms, restart process, GET listings/detail and CSS passed (script exit 0). Saved HTML inspected in headless Chrome, light/dark. No user DB touched.
- No local blocker. Astra and Python 3.10 unverified. Next NIRA-005, reuse base.html and CSS, consolidate security and implement local licensed HTMX, partial/full forms and navigation.
