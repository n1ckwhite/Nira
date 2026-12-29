# ADR-0001 — baseline decisions
Status: accepted for the implemented F1 scope (NIRA-007). Later choices remain provisional.

F1 uses one FastAPI process, SQLite repositories and numbered SQL migrations. Project and issue creation write state and journal events in one transaction. Jinja2 renders full pages and HTMX 2.0.11 fragments from the same forms. The local HTMX distribution includes its license. Drag and drop, charts, day processing and LLM proposals remain outside F1.

| Decision | Alternatives | Selected and rationale | Risks / verification |
|---|---|---|---|
| Architecture | modular monolith, layered single module, microservices | modular monolith: clear domains, one process, minimum infrastructure | boundaries can erode; test service contracts |
| Persistence | sqlite3, SQLAlchemy Core, ORM | sqlite3 + repositories: stdlib, transparent queries, no ORM setup | SQL duplication; parameterized queries, integration tests; revisit only with evidence |
| Migrations | numbered SQL, Alembic, ad hoc schema create | numbered SQL: minimal, versioned, reversible via backup | transaction pitfalls; checksum/upgrade tests |
| History | current-only, full event sourcing, state + journal/snapshots | hybrid state + journal: historic metrics without replay complexity | dual-write drift; same transaction, reconciliation tests |
| Time | real-time scheduler, LLM-driven, manual day transaction | manual day: replay, simplicity, no workers | coarse grain; documented stage policy |
| LLM | direct tool writes, text-only, typed proposals | typed proposals + deterministic domain: safe and realistic | invalid outputs; validation/fake provider |
| Frontend | native drag, SortableJS, heavyweight SPA | provisional SortableJS, local vendor; keyboard fallback | license/version/compatibility verify; no unverified latest claims |
| Charts | SVG, Chart.js, external dashboard | provisional Chart.js local vendor or SVG if sufficient; server data | verify library and accessibility, table fallback |

Local verification of the pinned dependencies is recorded in [STATUS.md](../../STATUS.md). Astra Linux, Python 3.10 execution and ASTRA 3 skill loading remain unverified. If target environment contradicts selection, document options using AGENTS criteria and choose smallest compatible adjustment without replacing agreed stack.
