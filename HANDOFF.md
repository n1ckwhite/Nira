# Latest checkpoint

- 2026-12-30 · task/NIRA-028, local only, no push. NIRA-028 DONE, F4 in progress.
- Run make migrate for 021. Day rules v3 execute explicit plans in Карточка задачи → Работа команды. Move to To Do to start. Configured DoD needs manual acceptance in QA.
- See app/modules/projects/work.py, app/modules/simulation/execution.py, migrations/021_execution.sql, app/templates/components/work.html and docs/SIMULATION.md.
- Targeted pytest exit 0 (6). make check exit 0 (129 + repeated smoke). Upgrade and restore, rollback after work, retry, restart, dependencies, WIP, shared capacity, costs, DoD and rework checked. Chrome HTMX and filters at 1200px light and 390px dark. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-029, event rules and consequences.
