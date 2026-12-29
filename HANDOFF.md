# Latest checkpoint

- 2026-12-29 · task/NIRA-015 from task/NIRA-014 (6ea0ce1), local only, no push.
- NIRA-015 DONE. Migration 008, app/modules/projects, app/templates/components/filters.html, issue details, board/backlog, layouts/base.html, components.css and tests/integration/test_projects.py.
- Apply migrations before starting on an older database. Assignee is the local user or unassigned until employee profiles in NIRA-024. Switching projects clears the project-specific epic.
- F2 local gate passed. make check exited 0 (45 tests + repeated smoke). Headless Chrome verified HTMX project switch, search, assignment, filters and reload in light desktop and dark mobile layouts. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-016, sprint lifecycle and scope history.
