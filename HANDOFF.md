# Latest checkpoint

- 2026-12-29 · task/NIRA-018 from task/NIRA-017 (ac56555), local only, no push.
- NIRA-018 DONE. Migration 011, app/modules/projects, board and issue templates, tests/integration/test_projects.py, docs/METRICS.md.
- Migrate existing databases before use. Kanban/Scrumban pull skips blocked To Do items, takes Expedite first then project rank, respects WIP across filters. Existing issues default to Standard.
- make check exit 0 (54 tests + repeated smoke). Temporary 010 upgrade and restore from pre-011 backup exit 0. Headless Chrome desktop board and mobile drawer in both themes, HTMX class edit and pull exit 0. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-019, Waterfall/Hybrid phases. F3 in progress.
