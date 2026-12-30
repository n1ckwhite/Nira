# Latest checkpoint

- 2026-12-30 · task/NIRA-023 from task/NIRA-022 (202138b), local only, no push.
- NIRA-023 DONE. F3 gate passed locally. Migrate 016_gantt.sql before use. See app/modules/planning/{gantt,repository,service}.py, projects/routes.py, templates/pages/gantt.html, docs/METRICS.md and docs/adr/0004-gantt.md.
- Gantt compares current CPM, versioned snapshots and actual status history. Phase milestones keep their own baseline. CPM starts at project creation, Mon–Fri without holidays pending calendar integration.
- Targeted pytest (Gantt, CPM, sprint close and flow without sprint) exit 0 (17). make check exit 0 (78 tests + repeated smoke). Temporary 015 upgrade/restore, rollback, restart, Chrome HTMX save and light/dark checks passed. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-024, company, roles and employee profiles (F4).
