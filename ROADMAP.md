# Roadmap — vertical slices

Implement in order; each stage is runnable, tests pass before claiming Done. First slice intentionally includes project + issue rather than a shell-only dashboard. No placeholders presented as completed features. IDs correspond to MASTER_SPEC.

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

## Initial backlog F0/F1
- NIRA-001 inspect current repo, target Python/SQLite and OS; record constraints.
- NIRA-002 initialize project structure, dependency list, .gitignore, .env.example, app factory.
- NIRA-003 implement connection/UoW/migration runner, migration 001 workspace/projects/workflow/issues/history; seed default states.
- NIRA-004 implement project creation/list, issue creation/list and persisted event; constraints and input DTOs.
- NIRA-005 implement Jira-like layout, local HTMX asset with license, CSRF/Host/Origin checks, full-page and partial forms, visible errors.
- NIRA-006 tests: temp DB, migrations, persistence, invalid data, audit, smoke; write README actual commands.
- NIRA-007 update STATUS and ADR; proceed F2 only after acceptance or explain blocker.
