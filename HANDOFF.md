# Latest checkpoint

- 2026-12-30 · task/NIRA-025 from task/NIRA-024 (1aa4028), local only, no push.
- NIRA-025 DONE. F4 in progress. Run make migrate before use (018_capacity.sql). See app/modules/company/, projects/routes.py, templates/pages/calendar.html, planning/gantt.py and docs/adr/0006-company-calendar.md.
- Shared employee minutes across projects, daily calendar exceptions, absences, reservations and overtime. Team shows today's totals. Gantt preserves captured dates. Group conversations and advancing the virtual day are later tasks.
- Targeted pytest -k 'calendar or gantt or test_team or test_company' exit 0 (21). make check exit 0 (94 + repeated smoke). Temporary upgrade/restore, rollback, restart, cross-project and Chrome desktop light / mobile dark checks passed. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-026, scenario schema and offline SaaS example.
