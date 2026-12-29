# ADR-0001 — baseline decisions
Status: proposed implementation baseline; product stack confirmed by user, concrete library choices require environment verification.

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

No dependency version or ASTRA 3 skill loader compatibility is asserted verified. If target environment contradicts selection, document options using AGENTS criteria and choose smallest compatible adjustment without replacing agreed stack.
