# Latest checkpoint

- 2026-12-30 · task/NIRA-042 based on local task/NIRA-041 (60e5c49), local only, no push. NIRA-042 DONE, F7 in progress.
- Migration 028, app/modules/management/budget*.py and app/templates/pages/budget.html. Project → Бюджет. Cumulative plan, optional PM forecast, actual from historical work costs and unique expenses, shared daily load. See docs/METRICS.md and docs/DATABASE.md.
- tests/test_budget.py and shared work test exit 0 (5). make check exit 0 (251 + repeated smoke). Chrome headless exit 0 on temporary data, 1280px light and 390px dark, plan, invalid/valid expense, duplicate, historical load and issue navigation. FastAPI telemetry deprecation warning. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-043 EVM and project reports.
