# Latest checkpoint

- 2026-12-30 · task/NIRA-027, review fixes on 936031a, local only, no push.
- NIRA-027 DONE. F4 in progress. Migration 020 required, no new migration for these fixes. Day rules v2 open nonworking dates with approved overtime. Only affected employees gain minutes. Prior results remain unchanged.
- See app/modules/simulation/{day,service}.py, app/modules/company/repository.py and docs/SIMULATION.md. Projects → Следующий день retains drafts on success and conflict via HTMX or ordinary POST. See app/modules/projects/routes.py and app/templates/pages/projects.html.
- Targeted pytest -k 'test_day or test_calendar' exit 0 (19). make check exit 0 (124 + repeated smoke). Chrome two tabs, success and conflict, both themes, project creation from retained draft checked. No-JS path checked via HTTP tests only. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-028, task execution and quality stages.
