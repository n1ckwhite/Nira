# Latest checkpoint

- 2026-12-30 · task/NIRA-039 based on local task/NIRA-038 (cc2086f), local only, no push. NIRA-039 DONE, F6 in progress.
- app/modules/metrics/{service,flow}.py, docs/METRICS.md. MetricsService.flow(project_id, start_day, as_of_day) reports daily project CFD/WIP, issue durations and distinct first/repeat acceptances. Flow windows limited to 366 inclusive days before replay.
- tests/test_metric_history.py exit 0 (12). make check exit 0 (237 + repeated smoke). FastAPI telemetry deprecation warning. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-040, reports UI and glossary.
