# Latest checkpoint

- 2026-12-30 · task/NIRA-031, local only, no push. NIRA-031 DONE, F5 in progress.
- Apply migration 023 with make migrate before opening /inbox. See migrations/023_conversations.sql, app/modules/communication/, app/templates/pages/inbox.html and docs/DATABASE.md. Existing user database untouched.
- Project DMs and system notifications support explicit read state. Employee replies enter via ConversationService.receive only. No AI, escalation source or meetings yet.
- NIRA-031 FIX P1/P2 in communication/routes.py, service.py and pages/inbox.html. Read skips reply validation and preserves drafts. Validated filters survive POST, errors and redirects.
- Inbox pytest exit 0 (5), make check exit 0 (151 + repeated smoke). Chrome HTMX empty reply reproduced before fix, empty reply and draft with unread filter passed after fix (light/dark, temporary DB). System filter redirect covered in tests/integration/test_projects.py. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-032, group meetings and action items.
