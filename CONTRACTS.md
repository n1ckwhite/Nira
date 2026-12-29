# Module contracts — v1.1

Design contracts, not implemented interfaces. Extend only as a task needs; record breaking changes in ADR and update callers/tests in same slice. ARCHITECTURE.md defines ownership; DATABASE.md defines schema and METRICS.md defines calculations.

## Dependency and transaction rules
Routes → application service → domain rules and repository ports/implementations. Domain is pure Python; no FastAPI, SQLite, network or LLM imports. Service owns use case and UoW. Repository uses passed connection and never commits. Cross-domain mutations coordinate via one application service and shared UoW, not nested independently committed transactions; no imports of another module's private repository from a route. Composition in main/app factory. No generic event bus, DI framework or distributed transactions.

## Command / query conventions
Command DTO: workspace_id when applicable, actor_id or system actor, payload, expected_version for mutable entities, command_id for repeat-sensitive commands, virtual date resolved from workspace by service (not trusted client). Validate Pydantic at boundary; validate domain invariants inside transaction. Response DTO: entity IDs, updated version, relevant event IDs; no DB row leakage. GET queries never write; use as_of_day for history. Errors: NotFound→404, invalid input/domain rule→422, stale/conflict→409; HTMX returns visible error and restores state. CSRF/Host/Origin checks on mutations. Real audit timestamp UTC, virtual day separate. Money integer kopecks, effort integer minutes, SP independent.

| Owner | Public use cases (names illustrative, consistent with ARCHITECTURE) | Invariants / consumer |
|---|---|---|
| projects | ProjectService.create; IssueService.create/move/assign/update; SprintService.start/close | scope, valid workflow/version, immutable closed credits, same-transaction audit; board/metrics |
| planning | PlanningService.link_dependency/validate_wbs/compute_cpm | acyclic graph, WBS independent, deterministic CPM; timeline/simulation |
| company | availability(employee, day), allocate(command), reserve_meeting(command) | shared capacity across projects, no duplicate reservation; simulation/comms |
| simulation | SimulationService.advance(workspace_id, expected_day, command_id) → DayResult | one atomic day; duplicate returns prior result; stale day rejects; no network; metrics/inbox |
| communication | CommunicationService.send_message/request_replies/confirm_proposal/close_meeting | transcript order, participant scope, typed proposal + version check; company/AI |
| LLM adapter | generate(LLMRequest) → LLMResult | bounded input, validated result, outside UoW, fake adapter; comms/scenario/assessment |
| management | register_risk, realise_risk, record_expense, request_change, approve_change, close_release | owner/trigger/audit, unique costs, approval rules; reports |
| metrics | MetricsService.report(project_id, as_of_day, filters) → immutable DTO | read-only, versioned formulas, no live mutable values for past days, null if inapplicable |
| internship | AssessmentService.record_evidence/evaluate/finalize | evidence references, rubric version, no project mutations, mentor policy; assessment UI |

## Integration patterns
- Day advance: application service opens UoW, asks company for capacity and projects/planning for eligible work, applies domain rules, persists work logs/events/costs/snapshot/notification, commits once. Pure engine accepts deterministic input. Never call provider while DB transaction open.
- AI reply: persist request + user message, commit; network outside UoW; validate speaker/context/result; persist reply or failed state in new UoW; proposed business action applied only via command after confirmation and version validation.
- Issue move: validate workflow/permission/WIP/expected version, update state and history together; UI refresh from server. Metrics read immutable history/snapshot. No UI-only state change.
- Public contracts are covered by integration tests; do not mock away domain invariants. Add fixture for repeated command and stale version when applicable.
