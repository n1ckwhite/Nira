# Latest checkpoint

- 2026-12-30 · task/NIRA-042 local only, no push. NIRA-042 DONE, F7 in progress.
- FIX after c1cd1a7 · app/modules/management/budget*.py and app/templates/pages/budget.html. Work ledger uses profile events at posting and employee ID, team uses names at report date. Plan conflicts retain drafts and require confirmation against the displayed revision. No migration.
- tests/test_budget.py and tests/test_day_runner.py budget selection 7 passed. make check exit 0 (253 + repeated smoke). Chrome headless exit 0 on temporary data, light desktop and 390px dark, HTMX conflict and required confirmation. FastAPI telemetry deprecation warning. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-043 EVM and project reports.
