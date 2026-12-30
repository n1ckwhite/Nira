# Latest checkpoint

- 2026-12-30 · task/NIRA-032, local only, no push. NIRA-032 DONE, F5 in progress.
- Apply migration 024 with make migrate before opening /meetings. Existing user database untouched. See migrations/024_meetings.sql, app/modules/communication/meetings.py, app/templates/pages/meetings.html and docs/adr/0010-group-meetings.md.
- Group reservations use the company calendar once per employee. MeetingService.receive accepts participant replies internally. Minutes and decisions are versioned. Action items require explicit review after closure.
- Meeting/Inbox pytest exit 0 (10), make check exit 0 (154 + repeated smoke). Verified upgrade from 023, DM history, rollback, cancellation, daily capacity and restart. Chrome desktop light and narrow dark HTMX workflow exit 0. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-033, provider interface and offline fake.
