# Latest checkpoint

- 2026-12-30 · task/NIRA-025 from task/NIRA-024 (1aa4028), local only, no push.
- NIRA-025 DONE. F4 in progress. Run make migrate before use (018_capacity.sql). See app/modules/company/, projects/routes.py, templates/pages/calendar.html, planning/gantt.py and docs/adr/0006-company-calendar.md.
- NIRA-025 review fixes: guard last membership against pending other commitments and overtime, sum both deficits, preserve calendar drafts with refreshed version on conflict. Five regressions in tests/integration/test_projects.py failed before fixes (exit 1), then passed. Full and HTMX responses tested via ASGI.
- Targeted pytest -k 'calendar or gantt or test_team or test_company' exit 0 (26). make check exit 0 (99 + repeated smoke). Chrome desktop light / mobile dark checked before review fixes only. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-026, scenario schema and offline SaaS example.
