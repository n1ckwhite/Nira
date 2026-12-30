# Latest checkpoint

- 2026-12-30 · task/NIRA-021 from task/NIRA-020 (3ec88cf), local only, no push.
- NIRA-021 DONE. migrations/014_wbs.sql, app/modules/planning, projects/routes.py, templates/pages/wbs.html, layouts/base.html, components.css, tests/integration/test_projects.py, docs/METRICS.md.
- Migrate before use. PlanningService validates moves and guards writes with project version. Leaf effort in minutes is independent of task hierarchy and schedule duration. Issue links are unique per project and issue.
- FIX NIRA-021 keeps the selected WBS package and current saved values on 409, including add. Two-package regression for full and HTMX requests failed before fix (exit 1). WBS tests exit 0 (4). make check exit 0 (64 tests + repeated smoke).
- Previous checks. Temporary 013 upgrade and restore exit 0. Headless Chrome HTMX add, estimates, validation, link, select, reload and light/dark desktop/mobile checks exit 0. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-022, dependencies and CPM. F3 in progress.
