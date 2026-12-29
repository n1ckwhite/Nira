# Project map

Observed at v1.2 preparation: repository contains documentation only; app/, tests/, migrations/, scenarios/, scripts/, Makefile are planned, not present. This map indexes ownership rather than duplicating every filename. Update actual paths when a slice lands; inspect actual tree before relying on this map.

| Area | Actual now / planned | Owner and reference |
|---|---|---|
| Product and governance | MASTER_SPEC.md, AGENTS.md, ROADMAP.md, BACKLOG.md, STATUS.md, HANDOFF.md | root |
| Architecture and rules | docs/ARCHITECTURE.md, CONTRACTS.md, CONVENTIONS.md, docs/adr/ | architecture |
| Implementation briefs | docs/tasks/ | task execution |
| App entry/config | planned app/main.py, app/config.py | foundation |
| DB and UoW | planned app/db/, migrations/ | docs/DATABASE.md |
| Project, issues, sprint | planned app/modules/projects/ | MASTER_SPEC F02–F05 |
| Planning | planned app/modules/planning/ | docs/METRICS.md |
| Company | planned app/modules/company/ | docs/SIMULATION.md |
| Simulation | planned app/modules/simulation/, scenarios/ | docs/SIMULATION.md |
| AI and comms | planned app/integrations/llm/, app/modules/communication/ | docs/AI.md |
| Management | planned app/modules/management/ | MASTER_SPEC F13–F16 |
| Reports | planned app/modules/metrics/ | docs/METRICS.md |
| Internship and knowledge | planned app/modules/internship/, knowledge/ and app/modules/knowledge/ | docs/INTERNSHIP.md |
| Frontend | planned app/templates/, app/static/ | docs/UI.md |
| Checks and local commands | planned tests/, scripts/, Makefile or Python equivalents | docs/TESTING.md, docs/DEV_COMMANDS.md |
| Skills | .agents/skills/ (17) | AGENTS.md, docs/CODE_NAVIGATION.md |

Use git ls-files / git status and scoped search; never read the whole repo by default. Local data/ and .env remain ignored.
