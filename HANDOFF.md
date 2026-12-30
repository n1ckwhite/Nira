# Latest checkpoint

- 2026-12-30 · task/NIRA-038 based on local task/NIRA-037 (97f1ca6), local only, no push. NIRA-038 DONE, F6 in progress.
- app/modules/metrics/{service,repository}.py, docs/METRICS.md. NIRA-038 FIX. MetricsService.scrum reconstructs leaf SP at start_event for burndown, including closed sprints. Planning totals and frozen credit unchanged. No schema change after 026.
- tests/test_metric_history.py exit 0 (8, hierarchy regression initially failed with 8 vs 3 SP). make check exit 0 (233 + repeated smoke). FastAPI telemetry deprecation warning. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-039, Flow metrics.
