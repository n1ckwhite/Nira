# Latest checkpoint

- 2026-12-29 · task/NIRA-010 from task/NIRA-009 (e4e53f0), local only, no push.
- NIRA-010 DONE. migrations/004_backlog.sql, app/modules/projects, app/templates/pages/backlog.html. Run make migrate before using existing databases.
- /projects/{project_id}/backlog uses dense project-wide ranks starting at 1 even when filtered. IssueService.refine versions and audits every shifted issue in the same transaction. SP and planned_minutes are independently nullable. epic_id is a same-project Epic link.
- make check exited 0 (33 tests + repeated smoke). Chrome HTMX and responsive checks passed on temporary data. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-011, Board and WIP feedback.
