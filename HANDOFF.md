# Latest checkpoint

- 2026-12-30 · task/NIRA-024 from task/NIRA-023 (7e4b6ea), local only, no push.
- NIRA-024 DONE. F4 in progress. Migrate 017_company.sql before use. See app/modules/company/, projects/routes.py, templates/pages/team.html, docs/DATABASE.md and docs/adr/0005-company-version.md.
- Shared workspace profiles and project membership history. Rates in kopecks per hour. Issue assignee remains unchanged. Calendar and allocation pending.
- Targeted pytest -k 'test_team or test_company' exit 0 (4), make check exit 0 (85 + repeated smoke). Temporary 016 upgrade/restore, rollback, restart and Chrome HTMX light/dark checks passed. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-025, calendar and shared capacity.
