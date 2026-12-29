# Testing and release gates

Use pytest + HTTPX/TestClient with temp DB per test; fake LLM. Tests never need network/key; production DB must not be used. No CI required. `pytest -q` target, plus smoke script and documented browser manual checks. Optional browser automation only if compatible and not mandatory infrastructure.

| Gate | Expected result |
|---|---|
| bootstrap | clean venv + pinned deps + migrate + server localhost, elapsed <=10 min on prepared Astra (measure on target, not assumed) |
| persistence | project/issue created through UI, state after restart same |
| data | FK, unique key, migration clean/upgrade, rollback, backup restore/integrity |
| workflow | invalid transition rejected, DnD rollback, history atomic, closed sprint historical records immutable |
| calendar | day advance idempotent, stale day conflict, rollback on injected error, no wall clock progression |
| resources | shared employee minutes capped, holidays/meetings/absence/overtime, blockers/dependencies |
| metrics | fixed fixtures in METRICS, historical as-of, no double count, zero/null |
| AI | timeout/429/invalid JSON/unknown participant/stale proposal, no DB lock during network, no secret in HTML/logs |
| risk/CPM | bounds 1..5, realised risk linked issue, cycle rejected, known DAG results |
| security | localhost bind, CSRF/Origin/Host, escaped script text, SQL parameters, path traversal/import size, no secret export |
| internship | onboarding, day events, evidence from actions, mentor gating, multi-project, 12-month progression without network |
| UX | no dead buttons in completed scope, errors visible, keyboard fallback, theme, local assets |

## Final acceptance
Start with prepared SaaS scenario offline, create project and issue, estimate/assign, sprint start, meeting, advance day, see blocker, record mitigation, resolve dependency, verify cost and chart history, restart, verify state, close sprint, export backup and restore separate file. Repeat with two projects sharing employee. Complete accelerated deterministic 12-month test fixture, inspect competency evidence and final report. Live OpenRouter smoke optional with user key and explicit network request. Record actual commands, exit codes, environment, failures in STATUS.

## Per-task checkpoint (v1.1)
Before marking a BACKLOG task DONE, verify its acceptance and relevant negative/regression tests, review actual diff using code-review skill, record executed commands and exit codes (or reason not run) in HANDOFF/STATUS or task card. Required checks that could not run keep the task incomplete; target OS limitations must remain explicit. Planned aliases and portable Python equivalents in docs/DEV_COMMANDS.md are implemented by Foundation, not assumed present. No CI required. Use temp DB/fake provider, never local user data for tests.

## Test-first and fresh evidence (v1.2)
For deterministic behavior and regressions apply test-driven-development; use systematic-debugging on failures and impact-analysis on cross-module changes. Documentation-only and visual checks use suitable acceptance, not artificial RED tests. After final material change run fresh required checks and record commands/exit codes or limitations. Do not mark DONE using stale test results. No new test/runtime dependencies are mandated.
