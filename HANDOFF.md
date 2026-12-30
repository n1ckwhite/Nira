# Latest checkpoint

- 2026-12-30 · task/NIRA-043 based on local task/NIRA-042 (1448ed0), local only, no push. NIRA-043 DONE, F7 in progress.
- Migration 029, app/modules/management/budget*.py, app/modules/metrics/{evm,reports}.py, app/templates/pages/_evm.html. Save a Gantt baseline, value all tasks in Budget, view cumulative EVM in Budget or whole-project Reports. Last valued revision, 0/100 status credit. See docs/adr/0015-evm-baseline.md and docs/METRICS.md.
- NIRA-043 review fixes in app/core/forms.py, management/budget*.py and metrics/{reports,service}.py. Preserve drafts for the same revision on day conflict, size EVM submissions by task count, read flow and EVM in one transaction.
- tests/test_evm.py and tests/test_budget.py exit 0 (13), including HTMX conflict, 4,000 items and concurrent WAL update. make check exit 0 (261 + repeated smoke). FastAPI telemetry deprecation warning. Browser not rerun for server changes. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-044 stakeholders and change control.
