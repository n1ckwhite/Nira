# Latest checkpoint

- 2026-12-29 · task/NIRA-020 from task/NIRA-019 (5dcab03), local only, no push.
- NIRA-020 DONE. migrations/013_requirements.sql, app/modules/projects, app/templates/{layouts/base,components/issue,pages/requirements}.html, tests/integration/test_projects.py.
- Migrate before use. Project version guards SMART and requirement changes. Each revision starts as a draft with its own acceptance criteria and links. Issue cards show current links only. SMART specific text updates the project goal.
- Targeted tests exit 0 (2). make check exit 0 (60 tests + repeated smoke). Temporary 012 upgrade and restore from verified 012 backup exit 0. Headless Chrome HTMX add, approve, goal, reload and light/dark desktop/mobile checks exit 0. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-021, WBS and estimates. F3 in progress.
