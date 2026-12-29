# Latest checkpoint

- 2026-12-29 · task/NIRA-012 from task/NIRA-011 (fc946d7), local only, no push.
- NIRA-012 DONE. app/static/js/board.js, app/templates/pages/board.html, components/moves.html and app/modules/projects. No new migration.
- BoardMove submits status, project rank and expected version. IssueService.move shares rank shifting with backlog edits. Combined changes use one issue version and event, same-lane reorders preserve blockers. Cards stay in place until the server responds.
- make check exited 0 (39 tests + repeated smoke). Headless Chrome native drag, rejection, filtered order and keyboard rank passed on temporary data. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-013, issue drawer and links.
