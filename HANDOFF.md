# Latest checkpoint

- 2026-12-30 · task/NIRA-030, local only, no push. NIRA-030 DONE, F4 gate passed offline. Schema 022 unchanged.
- Open / for Рабочий день. See app/modules/simulation/{service,repository}.py, app/modules/projects/routes.py, app/templates/pages/home.html and docs/SIMULATION.md.
- NIRA-030 FIX in projects/routes.py, simulation/{service,repository}.py, company/repository.py and pages/home.html. Pre-018 Home falls back to Projects for full and HTMX requests. Totals include open dated issues and all upcoming meeting entries before the five-row limit.
- tests/integration/test_projects.py regressions failed before fix, then passed (3, exit 0). make check exit 0 (146 + repeated smoke). Home checked in browser in both themes. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-031, conversation persistence and Inbox with read/unread.
