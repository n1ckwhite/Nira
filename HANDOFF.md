# Latest checkpoint

- 2026-12-29 · task/NIRA-011 from task/NIRA-010 (ea3e6f2), local only, no push.
- NIRA-011 DONE. migrations/005_board.sql, app/modules/projects, app/templates/pages/board.html, components/filters.html and moves.html. Run make migrate before using existing databases.
- /projects/{project_id}/board uses workflow order and issue rank. Active lanes default to unlimited. Limits use workflow version and project audit. IssueService.move checks all destination occupants under the write lock, including blocked and filtered cards.
- make check exited 0 (36 tests + repeated smoke). Chrome HTMX, focus, WIP rejection and responsive checks passed on temporary data. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-012, Drag & Drop with server validation, rollback and keyboard fallback.
