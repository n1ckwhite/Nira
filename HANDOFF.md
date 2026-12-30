# Latest checkpoint

- 2026-12-30 · task/NIRA-040 based on local task/NIRA-039 (93be719), local only, no push. NIRA-040 DONE, F6 complete.
- GET /projects/{project_id}/reports in app/modules/projects/routes.py, app/modules/metrics/reports.py, app/templates/pages/reports.html and components/flow_report.html. Project flow or Scrum/Scrumban sprint, 14 days by default, 366 maximum. See docs/METRICS.md.
- Review fix in reports.py and pages/reports.html clarifies Velocity eligibility and combines coincident Burnup/Burndown markers with both labels.
- tests/test_metric_history.py exit 0 (15). make check exit 0 (240 + repeated smoke). Chrome headless static one-day sprint fixture in both themes. FastAPI telemetry deprecation warning. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-041 risk register and matrix.
