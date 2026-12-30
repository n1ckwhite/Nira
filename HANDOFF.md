# Latest checkpoint

- 2026-12-30 · task/NIRA-041 based on local task/NIRA-040 (ed0dfd7), local only, no push. NIRA-041 DONE, F7 in progress.
- Migration 027, app/modules/management/, app/templates/pages/risks.html and components/risk.html. Project → Риски. Active team member required to register or revise. Realisation creates one linked Task in the same transaction. See docs/METRICS.md.
- NIRA-041 FIX · app/templates/components/risk.html preserves the draft version after 422. app/modules/management/routes.py restores validated HTMX filters on 422/409 from the current project's risks URL.
- tests/test_risks.py exit 0 (6). make check exit 0 (246 + repeated smoke). Chrome headless exit 0 on temporary data, 1280px light and 390px dark, two tabs, invalid edit → conflict → Escape with filters intact. FastAPI telemetry deprecation warning. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-042 budget and resource views.
