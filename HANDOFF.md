# Latest checkpoint

- 2026-12-30 · task/NIRA-037 based on local task/NIRA-036 (c96fb94), local only, no push. NIRA-037 DONE, F6 in progress.
- app/modules/metrics/{service,repository}.py, docs/METRICS.md. MetricsService.report(project_id, as_of_day, filters) reads project or sprint history. No schema change after 026.
- tests/test_metric_history.py exit 0 (4). make check exit 0 (229 + repeated smoke). FastAPI telemetry deprecation warning. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-038, Scrum metrics.
