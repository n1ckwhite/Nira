# Roadmap — vertical slices

Implement in order; each stage is runnable, tests pass before claiming Done. First slice intentionally includes project + issue rather than a shell-only dashboard. No placeholders presented as completed features. F0–F10 denote development stages; F01–F20 in MASTER_SPEC are requirement IDs, not stage IDs. Detailed task IDs, dependencies and status are owned by BACKLOG.md. Do not duplicate status here.

| Stage | Deliverable | Acceptance |
|---|---|---|
| F0 | inspect repository/OS/Python/SQLite, confirm ADRs or document blocker, setup layout | actual environment recorded; preserve existing files |
| F1 | app factory, config, migrations, local layout, project + issue create/list, history, smoke | start via README, two real forms persist, restart, tests |
| F2 | workflow, board, backlog, comments, filters, DnD/keyboard, issue drawer | move valid issue, reject invalid, order persists, audit |
| F3 | scrum sprint lifecycle, scope history, Kanban WIP, Scrumban, Waterfall phases, requirements, WBS, CPM/Gantt | close sprint; known DAG fixture; no sprint dependency for Kanban |
| F4 | company, calendar, employee, capacity, scenarios, day runner, events, notifications | deterministic 3-day fixture and shared resource test, no LLM |
| F5 | inbox, meeting, DM, fake/live provider, proposals, AI-generated scenarios | group/individual history, errors, safe confirmation, offline |
| F6 | metrics queries, snapshots and graphs | fixed metrics fixture; as-of historical accuracy |
| F7 | risk, budget, quality, stakeholders, release, docs, resource views | risk realization, cost consistency, change approvals, closure |
| F8 | 12-month internship, mentor, onboarding, knowledge, progressive cases | start employment, complete milestones, two projects on Middle, no hints |
| F9 | competency evidence, rubrics, interview, final report | evidence links, honest simulation labels, no automatic Middle |
| F10 | stability, migration/backup, security, full acceptance, launch guide | full offline path, measured target smoke where accessible |

## Task execution
Use BACKLOG.md (NIRA-001…NIRA-057). Initial next task: NIRA-001. A phase closes only after all required slices and its acceptance gate pass; if a product requirement lacks a slice, add one before closing. A DONE task is not evidence that the whole phase is complete. Detailed cards in docs/tasks/ as needed; checkpoint per AGENTS.md. F1 includes implementing and verifying local developer commands from docs/DEV_COMMANDS.md; no command is assumed available until implemented.
