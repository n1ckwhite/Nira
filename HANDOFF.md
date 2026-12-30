# Latest checkpoint

- 2026-12-30 · task/NIRA-041 based on local task/NIRA-040 (ed0dfd7), local only, no push. NIRA-041 DONE, F7 in progress.
- Migration 027, app/modules/management/, app/templates/pages/risks.html and components/risk.html. Project → Риски. Active team member required to register or revise. Realisation creates one linked Task in the same transaction. See docs/METRICS.md.
- tests/test_risks.py and three affected upgrade tests exit 0 (8). make check exit 0 (245 + repeated smoke). Chrome headless on temporary data, 1280px light and 390px dark, matrix filtering, Escape focus, registration, realisation and issue navigation. FastAPI telemetry deprecation warning. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-042 budget and resource views.
