# Архитектура NIRA

## Решение
Модульный монолит, один процесс Uvicorn, синхронные доменные операции и короткие транзакции SQLite, HTML server-side rendering. Стандартный sqlite3 + SQL migrations; Pydantic для DTO/сценариев; OpenAI-compatible SDK для LLM; pytest + HTTPX для тестов; локальные HTMX, SortableJS (после проверки лицензии/совместимости), Chart.js либо SVG для графиков (решение ADR при внедрении). Версии закрепить после проверки на целевой ОС. Не использовать ORM на первом этапе: явные запросы и миграции проще для одного разработчика, но repository boundary позволит смену реализации при необходимости.

```mermaid
flowchart TD
  B[Browser Jinja2 HTMX] --> R[FastAPI routers]
  R --> S[Application services]
  S --> D[Domain rules]
  S --> P[Repositories and transactions]
  P --> Q[(SQLite)]
  S --> E[Simulation engine]
  E --> D
  S --> A[LLM adapter]
  A --> O[OpenRouter]
  A --> V[Validated proposals]
  V --> S
```

## Каталоги и границы
```text
app/main.py                 # app factory, lifespan, router wiring
app/config.py               # env, paths, feature flags
app/db/{connection,migrate,uow}.py
app/core/                   # errors, ids, clocks, security
app/modules/
  projects/                 # project, workflow, issue, backlog, sprint
  planning/                 # requirements, WBS, dependencies, CPM
  company/                  # employees, calendar, allocation
  simulation/               # day runner, event rules, scenarios
  communication/            # inbox, meetings, decisions, action items
  management/               # risks, budget, quality, releases, docs
  metrics/                  # queries and computations
  internship/               # milestones, competency, mentor, interview
  knowledge/                # local articles
app/integrations/llm/       # provider, DTO, context, fake
app/templates/{layouts,components,pages,partials}/
app/static/{css,js,vendor}/
migrations/                # numbered SQL
scenarios/                 # versioned JSON templates
knowledge/                 # offline articles
scripts/                   # bootstrap, backup, smoke
 tests/                    # unit/integration/acceptance
 data/                     # ignored, local DB
```
Within each module use routes.py, service.py, repository.py, schemas.py, domain.py only when necessary. Cross-module operations use service contracts and common UoW, not route calls. Domain does not import FastAPI, SQLite or LLM. One connection per operation/request, never global shared connection; do not share across threads. UoW owns commit/rollback. Repository never commits. Route parses input, invokes service, returns full HTML or fragment. LLM adapter not imported by deterministic engine. Service extracts authorized context before request; checks state version before applying proposals.

## Contracts
- ProjectService.create(command), IssueService.create/move/assign/update(command), SprintService.start/close(command).
- PlanningService.link_dependency, validate_wbs, compute_cpm.
- SimulationService.advance(workspace_id, expected_day, command_id) -> DayResult.
- CommunicationService.send_message, request_replies, confirm_proposal, close_meeting.
- MetricsService.report(project_id, as_of_day, filters) -> immutable DTO.
- AssessmentService.record_evidence, evaluate, finalize; no mutation of project facts.

Commands carry actor, workspace, expected version where relevant, command_id for repeat-sensitive commands. Validate relationships and workspace ownership. Business errors map to 409 conflicts, 422 invalid values, 404 missing; HTMX fragment errors visibly render. Use POST for mutations, GET for reads; PRG for full page, HTMX for partial. Avoid large JS state; server is source of truth.

## Read/write separation
Current relational state + append-only domain change journal + daily/sprint snapshots. Not full event sourcing. Historical metrics read snapshots/history, not mutable current SP/sprint membership. Audit record and state committed atomically. Real UTC timestamp and virtual date separate.

## Bootstrap target
`python3 -m venv .venv; . .venv/bin/activate; pip install -r requirements.txt; python -m app.db.migrate; uvicorn app.main:app --host 127.0.0.1 --port 8000`. Commands are proposed implementation contract, not existing code. Provide `.env.example`, offline seed, `pytest -q`, backup script. No system package installation without approval. Target Python >=3.10 subject to actual Astra version; avoid unnecessary modern SQLite-only syntax until version is known. Vendor frontend assets with license notices. Keep dependency versions pinned in generated requirements/lock.

## Session-independent implementation (kit v1.1)
Runtime architecture unchanged. CONTRACTS.md extends use-case and ownership contracts; docs/CONVENTIONS.md establishes implementation style. BACKLOG.md owns task state, STATUS.md owns verified phase/environment summary, HANDOFF.md owns latest session checkpoint. PROJECT_MAP.md indexes actual/planned paths. Follow ADR-0002 and docs/GIT_WORKFLOW.md. Implement developer commands from docs/DEV_COMMANDS.md in Foundation; they are not yet runnable. Avoid speculative modules and new infrastructure.
