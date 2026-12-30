# Latest checkpoint

- 2026-12-30 · task/NIRA-031, local only, no push. NIRA-031 DONE, F5 in progress.
- Apply migration 023 with make migrate before opening /inbox. See migrations/023_conversations.sql, app/modules/communication/, app/templates/pages/inbox.html and docs/DATABASE.md. Existing user database untouched.
- Project DMs and system notifications support explicit read state. Employee replies enter via ConversationService.receive only. No AI, escalation source or meetings yet.
- Inbox pytest exit 0 (4), make check exit 0 (150 + repeated smoke). Upgrade/restore, rollback, concurrent retries, restart and scope checked. Browser light/dark, HTMX send/read, draft retention and reload checked. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-032, group meetings and action items.
