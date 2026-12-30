# Latest checkpoint

- 2026-12-30 · task/NIRA-023 from task/NIRA-022 (202138b), local only, no push.
- NIRA-023 DONE. F3 gate passed locally. Migrate 016_gantt.sql before use. See app/modules/planning/{gantt,repository,service}.py, projects/routes.py, templates/pages/gantt.html, docs/METRICS.md and docs/adr/0004-gantt.md.
- Gantt compares current CPM, versioned snapshots and actual status history. Phase milestones keep their own baseline. CPM starts at project creation, Mon–Fri without holidays pending calendar integration.
- NIRA-023 FIX in planning/service.py, projects/routes.py and pages/gantt.html. Linked actuals survive missing durations. Historical comparison survives 409/422. Regression tests in tests/integration/test_projects.py failed before fix (3, exit 1), then targeted Gantt pytest passed (8, exit 0). make check exit 0 (81 tests + repeated smoke). Temporary Chrome HTMX 409/422 checks passed in light/dark themes. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-024, company, roles and employee profiles (F4).
