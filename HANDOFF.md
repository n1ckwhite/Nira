# Latest checkpoint

- 2026-12-30 · task/NIRA-030, local only, no push. NIRA-030 DONE, F4 gate passed offline. Schema 022 unchanged.
- Open / for Рабочий день. See app/modules/simulation/{service,repository}.py, app/modules/projects/routes.py, app/templates/pages/home.html and docs/SIMULATION.md.
- NIRA-030 P2/P3 fixed in app/modules/simulation/repository.py. Closed events ordered by resolution, pending first. Both regressions in tests/test_event_rules.py failed before the fix and passed afterward.
- Targeted pytest exit 0 (13), make check exit 0 (145 + repeated smoke). Browser not rerun for SQL-only fix. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-031, conversation persistence and Inbox with read/unread.
