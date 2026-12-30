# Latest checkpoint

- 2026-12-30 · task/NIRA-027 from task/NIRA-026 (0c928fa), local only, no push.
- NIRA-027 DONE. F4 in progress. Run make migrate before use (020_day_runs.sql). Projects → Следующий день closes one workspace day and snapshots projects, issues and shared capacity. No task progress yet.
- See app/modules/simulation/{day,service,repository}.py, app/modules/company/service.py, app/modules/projects/routes.py, docs/adr/0008-day-result.md and tests/test_day_runner.py.
- Targeted pytest -k test_day exit 0 (6). make check exit 0 (120 + repeated smoke). Temporary 019 upgrade/restore, concurrent commands, stale date, rollback, restart, calendar overrides, full/HTMX and Chrome light desktop/dark 390px checked. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-028, task execution and quality stages.
