# Latest checkpoint

- 2026-12-29 · task/NIRA-014 from task/NIRA-013 (4f3b416), local only, no push.
- NIRA-014 DONE. Migration 007, app/modules/projects, app/templates/components/{issue,comments}.html and tests/integration/test_projects.py. Apply migrations before starting on an older database.
- Comments use server actor and virtual date, ordered by audit event ID. Command IDs prevent duplicate submissions. Issue facts and version stay unchanged.
- make check exited 0 (43 tests + repeated smoke). Headless Chrome checked validation, escaping, retained drafts and reload on light desktop board drawer and dark mobile issue page. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-015, search and filters.
