# Latest checkpoint

- 2026-12-30 · task/NIRA-032, local only, no push. NIRA-032 DONE, F5 in progress.
- Apply migration 024 with make migrate before opening /meetings. Existing user database untouched. See migrations/024_meetings.sql, app/modules/communication/meetings.py, app/templates/pages/meetings.html and docs/adr/0010-group-meetings.md.
- Group reservations use the company calendar once per employee. MeetingService.receive accepts participant replies internally. Minutes and decisions are versioned. Action items require explicit review after closure.
- NIRA-032 FIX · app/modules/communication/meeting_routes.py and app/templates/pages/meetings.html preserve the open minutes and decisions draft on HTMX sends. The version updates outside the preserved form. Reloading the page discards unsaved drafts.
- tests/integration/test_projects.py · Chrome regression failed before fix (exit 1), passed after validation failure, two sends and closure in wide/light and narrow/dark layouts. Browser test skips without Chrome/Chromium. make check exit 0 (155 + repeated smoke). Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-033, provider interface and offline fake.
