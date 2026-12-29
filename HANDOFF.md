# Latest checkpoint

- 2026-12-29 · task/NIRA-008 from task/NIRA-007 (9239f91), local only, no push.
- NIRA-008 DONE. app/modules/projects, app/templates/pages/issue.html, migrations/002_issue_blockers.sql. Run migrate before using an existing F1 database.
- Project transitions govern moves and reopen. One open blocker preserves status and allows only unblock or permitted cancellation, which resolves it. Cancelled is terminal. Domain events record changes atomically.
- make check exited 0 (26 tests + repeated smoke). Chromium HTMX check exited 0. Temporary databases only. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-009, status and change history linked to events in the same transaction.
