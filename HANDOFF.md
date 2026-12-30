# Latest checkpoint

- 2026-12-30 · task/NIRA-022 from task/NIRA-021 (bbed53e), local only, no push.
- NIRA-022 DONE. migrations/015_cpm.sql, app/modules/{planning,projects}, templates/pages/cpm.html, layouts/base.html, components.css, docs/METRICS.md, tests/test_cpm.py and tests/integration/test_projects.py.
- Migrate before use. PlanningService.compute_cpm uses explicit working days. Issue cards share FS edges with CPM. Missing linked durations block calculation. UI lists up to 20 paths and all critical edges.
- NIRA-022 FIX in app/templates/pages/cpm.html. Incomplete plans retain scheduled rows and removal controls. Regression in tests/integration/test_projects.py failed before fix (exit 1), then CPM tests (9) and make check (73 + repeated smoke) passed (exit 0). Static Chrome light/dark checked. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-023, Gantt and baseline. F3 in progress.
