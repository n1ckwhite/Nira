# Latest checkpoint

- 2026-12-29 · task/NIRA-009 from task/NIRA-008 (26b752a), local only, no push.
- NIRA-009 DONE. migrations/003_issue_history.sql, app/modules/projects, app/templates/pages/issue.html. Run make migrate before using an existing database. SQLite json_extract required.
- Workflow events populate change history in the same transaction. Status history includes creation and actual transitions. Sequence is the issue version. Extend the event projection for future issue mutations.
- make check exited 0 (29 tests + repeated smoke). Upgrade, rollback and restart covered. Headless Chrome rendered temporary HTML in light desktop and dark mobile layouts. Temporary databases only. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-010, Product Backlog and rank.
