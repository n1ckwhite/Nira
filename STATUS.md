# Development status — architecture kit v1.4

## F7 in progress (2026-12-30, NIRA-044)

- Migration 027 adds risks and versioned history. The project register and 5×5 matrix support filtering, revision, closure and atomic realisation with a linked backlog task.
- Migration 028 adds versioned budgets and project expenses. The budget view reports costs through a virtual date and daily shared load across projects.
- Migration 029 adds immutable monetary values per Gantt revision. Budget and whole-project reports show historical EVM with 0/100 credit and project-wide costs.
- Migration 030 adds a stakeholder register, communication records and change requests. Approval creates one backlog task with traceability to the request, optional approved requirement and Gantt revisions.
- make check exit 0 (266 tests + repeated smoke). Remaining F7 gates pending.

## F6 complete (2026-12-30, NIRA-040)

- Read-only MetricsService.report returns versioned project and sprint snapshots by virtual day. Uses existing history and frozen sprint snapshots. No new migration.
- MetricsService.scrum returns the sprint goal, daily burnup and burndown, ideal line and frozen velocity. Goal achievement is not inferred.
- MetricsService.flow returns daily project CFD and WIP, per-issue durations, throughput and rework.
- Reports UI includes project flow and sprint charts, filters, tables and formula glossary. F6 gate passed on deterministic fixtures with historical cutoffs, reopens and frozen sprint credit. make check exit 0 (240 tests + repeated smoke).

## F5 complete (2026-12-30, NIRA-036)

- Migration 023 adds project DMs, participants, ordered messages and read state. /inbox lists conversations and visible simulation events. DM sends trigger one reply.
- Migration 024 adds /meetings, shared calendar reservations, ordered transcripts, editable minutes, decisions and action item review.
- Migration 025 adds persisted LLM request states and manual retry. Offline fake available through app.state.llm without a key. OpenRouter adapter enabled with a key, tested via HTTPX MockTransport. Live smoke not run. Meeting questions support a selected speaker or up to three sequential replies. Failed and interrupted rounds can resume while the saved request still matches the visible context.
- Migration 026 links approved or rejected scenario and meeting proposals to validated requests. Preview survives restart. Stale approvals fail before effects. Chrome offline generation and approval checked at desktop and mobile widths.
- make check exit 0 (225 tests + repeated smoke). Astra and Python 3.10 unverified.

## F4 complete (2026-12-30, NIRA-030)

- Home at / shows assignments, blockers, deadlines, calendar capacity, meetings and persisted notifications. Decision and day actions share the Projects services. No schema change after 022.
- Deterministic three-day HTTP fixture and shared resource tests passed offline. make check exit 0 (144 tests + repeated smoke). Chrome 1200px light and 390px dark checked. Astra and Python 3.10 unverified.

### NIRA-029

- Migration 022 and day rules v5 add deterministic scenario, random and decision events. New SaaS instances include a product decision. Existing templates stay unchanged. Home and notifications remain pending.
- make check exit 0 (140 tests + repeated smoke). Chrome checked HTMX event decisions at 1200px light and 390px dark. Astra and Python 3.10 unverified.

### NIRA-028

- Migration 021 and day rules v3 add team plans, development, review, QA, capacity sharing, work logs and cost. Day rules v4 prevent self-review within a work cycle and retry deferred WIP transitions at day close. Events and notifications remain pending.
- make check exit 0 (132 tests + repeated smoke). Chrome checked HTMX plan submission and team filters at 1200px light and 390px dark. Astra and Python 3.10 unverified.

### NIRA-027

- Migration 020 adds workspace day runs and daily snapshots. Projects → Следующий день closes the shared date and advances to the next company workday. Task execution, events and notifications remain pending.
- Day rules v2 include approved overtime on nonworking dates. Project drafts survive day changes and conflicts. Targeted pytest exit 0 (19). make check exit 0 (124 tests + repeated smoke). Temporary upgrade from 019, restore, rollback, concurrent retries and competing commands, restart and shared capacity passed. Chrome checked at 1502px light and 390px dark. Astra and Python 3.10 unverified.

### NIRA-026

- Migration 019 stores validated scenario templates, instance seed, start day and project audit links. Projects offers an offline SaaS preview and atomic creation with team and backlog.
- Targeted pytest exit 0 (24). make check exit 0 (114 tests + repeated smoke). Temporary upgrade from 018, restore, rollback, stale preview and restart passed. Chrome preview checked at 1150 and 390px. Astra and Python 3.10 unverified.

### NIRA-025

- Migration 018 adds shared calendar exceptions, absences, meetings, other commitments, approved overtime and project allocations in minutes. Team shows current capacity. Gantt uses company workdays and keeps baseline dates.
- Targeted pytest exit 0 (26). make check exit 0 (99 tests + repeated smoke). Temporary upgrade from 017, restore, rollback, restart and cross-project limits passed. Chrome checked calendar, team and Gantt in light desktop and dark 390px views. Astra and Python 3.10 unverified.

### NIRA-024

- Migration 017 adds a shared company directory, 18 roles, employee profiles, hourly rates and project membership history. Team is available from project navigation.
- Targeted pytest exit 0 (4). make check exit 0 (85 tests + repeated smoke). Temporary upgrade from 016, restore, rollback, restart and cross-workspace checks passed. Headless Chrome verified HTMX creation and validation, desktop light and 390px dark profile. Astra and Python 3.10 unverified.

## F3 complete (2026-12-30, NIRA-023)

- Migration 016 adds versioned CPM dates, milestones and critical FS edges. Gantt compares a chosen version to the current plan and issue history, with independent phase approval dates. Weekdays only until company calendar integration (ADR-0004).
- F3 gate passed locally. Targeted pytest exit 0 (17 tests including sprint close, DAG and Kanban without sprint). make check exit 0 (78 tests and repeated smoke). Temporary upgrade from 015, backup restore, rollback and restart passed. Headless Chrome verified HTMX save and responsive light/dark layouts. Astra and Python 3.10 unverified.

## F3 in progress (2026-12-30, NIRA-022)

- Migration 015 extends existing issue dependencies with FS lag and adds explicit working-day durations. CPM reports early/late offsets, float, critical edges and paths.
- make check exited 0 (72 tests + repeated smoke). Temporary 014 upgrade and restore passed. Headless Chrome verified CPM inputs, cycle rejection, reload and responsive light/dark layouts. Astra and Python 3.10 remain unverified.

## F3 in progress (2026-12-29, NIRA-021)

- Migration 014 adds a separate WBS, project-scoped issue links and historical expert, analogous and PERT estimates. Only leaf effort contributes to totals.
- make check exited 0 (62 tests + repeated smoke). Temporary 013 upgrade and restore passed. Headless Chrome verified WBS on desktop and mobile in both themes. Astra and Python 3.10 remain unverified.

## F3 in progress (2026-12-29, NIRA-020)

- Migration 013 adds SMART goal history and requirement revisions with acceptance criteria, approval and issue links. The project overview shows the specific goal.
- make check exited 0 (60 tests + repeated smoke). Temporary 012 upgrade and restore passed. Headless Chrome verified requirements on desktop and mobile in both themes. Astra and Python 3.10 remain unverified.

## F3 in progress (2026-12-29, NIRA-019)

- Migration 012 adds sequential Waterfall/Hybrid phases, milestone deadlines, baseline approval, gate evidence and schedule change decisions.
- make check exited 0 (58 tests + repeated smoke). Temporary 011 upgrade and restore passed. Headless Chrome verified planning on desktop and mobile, including HTMX and reload. Astra and Python 3.10 remain unverified.

## F3 in progress (2026-12-29, NIRA-018)

- Migration 011 adds service classes. Kanban and Scrumban pull from To Do within project WIP limits without requiring a sprint.
- make check exited 0 (54 tests + repeated smoke). Temporary 010 upgrade and backup restore passed. Headless Chrome verified the board and drawer in both themes. Astra and Python 3.10 remain unverified.

## F3 in progress (2026-12-29, NIRA-017)

- Migration 010 stores versioned Product Goal, optional DoR, DoD, Increment evidence and local Planning Poker rounds. Existing closed credits are preserved.
- make check exited 0 (52 tests + repeated smoke). Temporary upgrade from 009, backup restore and headless Chrome desktop/mobile workflow passed. Astra and Python 3.10 remain unverified.

## F3 in progress (2026-12-29, NIRA-016)

- Migration 009 adds Scrum/Scrumban sprint planning, start, scope events, close snapshots and return of unfinished work to the backlog. First Done is the current acceptance proxy pending NIRA-017.
- Initial make check exposed a missing sprint_id on the migration 002 fixture. Fixed legacy moves. Final make check exited 0 (48 tests + repeated smoke). Temporary 008 upgrade, backup restore and headless Chrome desktop/mobile lifecycle passed. Astra and Python 3.10 remain unverified.

## F2 local gate (2026-12-29, NIRA-015)

- Migration 008 adds optional assignment to the workspace user. Board and backlog share project, search, workflow status, priority and assignee filters. Employee profiles and membership remain in NIRA-024.
- make check exited 0 with 45 tests and repeated restart smoke, including accepted and rejected moves, persistent order and atomic audit history. Headless Chrome verified project switching, filters, assignment and reload on the light desktop board and dark mobile backlog. Astra and Python 3.10 remain unverified.

## F2 in progress (2026-12-29, NIRA-014)

- Migration 007 stores issue comments linked to audit events. Posting preserves issue facts and version. HTMX replaces only the comments section.
- make check exited 0 with 43 tests and repeated restart smoke. Headless Chrome verified light desktop board drawer and dark mobile issue page, validation, escaping, draft preservation and reload.

## F2 in progress (2026-12-29, NIRA-013)

- Migration 006 adds issue details and project dependencies. Board and backlog share the issue editor and blocker controls.
- make check exited 0 with 41 tests and repeated restart smoke. Headless Chrome verified light desktop board and dark mobile backlog editing, rejection, filter retention and focus restoration.

## F2 in progress (2026-12-29, NIRA-012)

- Board drag and drop and keyboard controls submit versioned status and project rank together. The server validates and audits the full update before replacing the board.
- make check exited 0 with 39 tests and repeated restart smoke. Headless Chrome verified native drag within and across columns, filtered ordering, rejection and keyboard rank changes in light and dark layouts.

## F2 in progress (2026-12-29, NIRA-011)

- Board uses project workflow order, shared filters and keyboard forms. Migration 005 adds optional active-state WIP limits. All issue moves check capacity transactionally.
- make check exited 0 with 36 tests and repeated restart smoke. Headless Chrome verified HTMX limit changes, movement, focus and rejection at capacity. Light desktop and dark 390px mobile layouts inspected.

## F2 in progress (2026-12-29, NIRA-010)

- Project backlog supports keyboard ranking, epic assignment, priority, independent SP and planned time, search and filters. Migration 004 enforces unique project ranks and validates epic links.
- make check exited 0 with 33 tests and repeated restart smoke. Headless Chrome passed HTMX filter/edit/save with retained filters. Light desktop and dark 390px mobile layouts inspected.

## F2 in progress (2026-12-29, NIRA-009)

- Migration 003 rebuilds issue history from existing workflow events and records new changes atomically. Issue cards show the latest changes first.
- make check exited 0 with 29 tests and repeated restart smoke. Checked rendered cards in headless Chrome with light desktop and dark mobile layouts. SQLite JSON functions required by migration 003. Astra remains unverified.

## F2 started locally (2026-12-29, NIRA-008)

- Issue page supports versioned project workflow moves, reopen, cancel and one active blocker. Migration 002 adds blocker intervals. Changes and domain events share a transaction.
- make check exited 0 (26 tests and repeated restart smoke, existing OpenTelemetry warning). Chromium HTMX move/block/unblock passed with temporary data, light desktop and dark mobile layouts inspected.

## F1 closed locally (2026-12-29, NIRA-007)

- Tested tracked files from `git archive 47f8346` in a fresh temporary directory on macOS arm64, Python 3.12.13. Temporary NIRA_DATA_DIR, empty OPENROUTER_API_KEY.
- `python3 scripts/dev.py setup`, `check` and two `migrate` runs exited 0. Syntax checks, 21 tests and the repeated restart smoke passed. FastAPI emitted the existing OpenTelemetry deprecation warning.
- HTTPX acceptance harness exited 0. Two `python3 scripts/dev.py run` processes in succession on 127.0.0.1:8000 returned health 200. Both form submissions returned 303. After restart the list, project and issue pages returned 200 with the saved data. Two user events persisted, integrity_check returned ok and foreign_key_check returned no rows. Both servers stopped.
- Reviewed routes, templates, controls and developer commands. No critical F1 placeholders found. Browser checks are recorded under NIRA-005. ADR-0001 reflects the implemented scope. Astra bootstrap timing and Python 3.10 execution remain unverified.

## F1 developer commands and local acceptance (2026-12-29, task/NIRA-006)

- macOS arm64, Python 3.12.13. Clean temporary checkout of setup inputs, make setup twice exited 0. Existing environment setup twice also exited 0.
- Backup test initially failed with missing script (pytest exit 1). OPENROUTER_API_KEY='' .venv/bin/python -m pytest -q tests/integration/test_dev.py exited 0 (2 passed). Separate restore, integrity, invalid input and overwrite protection verified.
- make check exited 0 (compileall, 21 tests, 1 repeated ASGI restart smoke, existing FastAPI/OpenTelemetry deprecation warning).
- Temporary NIRA_DATA_DIR, empty OpenRouter key. make migrate twice and make backup with explicit DB and OUTPUT exited 0. HTTPX harness exited 0 after two python3 scripts/dev.py run launches on 127.0.0.1:8000, health 200, project and issue POST 303, persisted list and detail after process restart. Both servers stopped via SIGTERM (-15).
- Astra bootstrap timing and Python 3.10 execution unverified. F1 closure review pending NIRA-007.

## F1 shell and HTMX (2026-12-29, task/NIRA-005)

- Responsive navigation, theme persistence and server virtual date. Local HTMX 2.0.11 (0BSD), verified archive integrity. Full forms use 303 and HTMX returns fragments. Host middleware and shared Origin/CSRF checks cover both.
- Three initial HTMX tests failed before implementation. Final targeted 10 and full 19 passed (exit 0, existing FastAPI/OpenTelemetry warning).
- Headless Chrome with temporary Playwright and isolated Uvicorn DB. Fixed history restoration JS error and stale theme label, reran both creation flows with JS on/off, back navigation, mobile menu, 403/409/422 feedback (exit 0). Astra and Python 3.10 unverified. F1 gate pending NIRA-006.

## F1 projects and issues (2026-12-29, task/NIRA-004)

- Full-page HTML create/list/read, transactional workflow copies and audit. Baseline Host/Origin/CSRF checks. Shared navigation and HTMX remain in F1.
- Initial GET /projects returned 404 before implementation. Oversized ID regression reproduced and fixed. Final targeted 7 and full 16 tests passed (exit 0, existing FastAPI/OpenTelemetry warning).
- Uvicorn restart on a temporary database verified via HTTP. Headless Chrome inspected saved HTML for project list/conflict, project detail and issue detail in both themes. Astra and Python 3.10 unverified.

## F1 persistence (2026-12-29, task/NIRA-003)

- SQLite 3.53.3, explicit per-operation connections, transactional writes, migration 001 and default workflow template. Project and issue creation are pending.
- pytest -q exited 0 (9 passed, same FastAPI warning). Two CLI runs on a temporary database exited 0, version 1 once, integrity and FK checks clean.
- Synthetic upgrade, pre-upgrade SQLite backup and restore to a separate file verified. No user DB accessed. Standalone backup tooling remains pending.

## F1 bootstrap (2026-12-29, task/NIRA-002)

- FastAPI factory, environment settings, local Uvicorn startup and GET /health implemented. See README.md for commands. Provider selection only, no LLM calls.
- Fresh Python 3.12.13 venv on macOS arm64. Installation from requirements.txt, pip check, import and pytest -q exited 0. Two tests passed with one FastAPI deprecation warning about opentelemetry._logs. Local HTTP check without key returned 200 and `{"status":"ok"}`. Server stopped.
- Pins verified locally. pip resolution targeted Python 3.10, execution there and on Astra remains unverified. F1 in progress. Database work followed in NIRA-003.

## F0 inspection (2026-12-29, task/NIRA-001)

- Started from clean `main...origin/main` at `26245a1` (`git status --short --branch`). `git ls-files` showed 48 documentation/config files. At that revision application, tests, migration and backup scripts, dependency pins and Makefile were absent.
- F0 inspection complete. ADR-0001 has no observed conflict with local checks. ROADMAP also lists layout under F0. The task card excludes application code and docs/DEV_COMMANDS.md assigns bootstrap to NIRA-002. Initial layout added in F1.

### Local agent checks (exit 0)

| Command | Observation |
|---|---|
| `sw_vers`, `uname -sm` | macOS 26.5.1 (25F80), Darwin arm64. No readable /etc/os-release |
| `python3 --version` | Python 3.12.13 |
| `python3 -c "import sqlite3; print(sqlite3.sqlite_version)"` | SQLite 3.53.3 linked to Python |
| `python3 -m venv --help` | CLI available. Environment creation and package installation untested |
| `git --version`, `make --version`, `rg --version` | Apple Git 2.50.1, GNU Make 3.81, ripgrep 16.0.0 |

Local zsh and Git branch creation worked. Session permissions allow filesystem writes and network access. Package downloads worked in F1. Remote Git writes untested. Codex automatically listed all 17 tracked project skills. ASTRA 3 skill discovery and permissions remain unknown.

### Target

No Astra Linux host available. Repeat version, venv and bootstrap checks there before claiming compatibility. Avoid version-specific SQLite features until verified.
