# Changelog — architecture kit

## v1.4 — 2026-12-29
- Enforce UI-specific context budget: one-time shared CSS/layout, targeted screen/component reads, scoped visual verification; no new files, dependencies or benchmark task.
- Approve 17 screen blueprints and navigation groups in docs/UI.md; preserve existing design tokens, five patterns, domain requirements and staged implementation. No new files or dependencies.
- Approve NIRA Design System v1.0 in existing docs/UI.md: Jira functionality + Linear restraint, fixed light/dark tokens, shared shell, components and five page patterns. Align web-ui skill and agent rules. No new files or UI dependencies; CSS implementation remains in Foundation.
- Add nine short agent commands to AGENTS.md; default one command, one task/action, read-only review/status, test without code edits, explicit stop.
- Reduce PROMPT.md to START; align startup/resume/checkpoint documentation.
- Preserve minimal-context rules, all files, skills, tasks, dependencies and runtime architecture. Actual token/cost savings not measured.

## v1.3 — 2026-12-29
- Make minimal-context execution the mandatory default: one task, usually 0–2 skills, no compulsory workflow-skill loading.
- Shorten startup prompt; load HANDOFF and short Git status, then only relevant backlog rows, documents and source ranges.
- Bound retrieval output, avoid duplicate tools, expand only for concrete evidence/risk; retain required tests and safety gates.
- Align skill bodies, task briefs and navigation guidance. No new dependencies, files, tasks or runtime changes. Actual token/cost savings not measured.

## v1.2 — 2026-12-29
- Add five original skills: codebase-navigation, context-efficiency, systematic-debugging, impact-analysis, test-driven-development (17 total).
- Introduce progressive disclosure, optional ripgrep + Git fallback, bounded reads and deferred indexing; record ADR-0003 and research references.
- Strengthen quality with fresh verification, align session/task workflow and startup docs.
- Preserve product requirements, runtime stack, backlog and existing domain contracts. No packages installed, application or performance benchmark claimed.

## v1.1 — 2026-12-29
- Add task backlog with stable IDs/dependencies/acceptance, session handoff and recovery rules.
- Add module contracts, conventions, project map, Git workflow, command contract, task templates, four workflow skills.
- Align root agent instructions, roadmap, status, startup prompt and README.
- No changes to product scope, fixed technology stack, existing domain specifications or initial eight skills.
- Documentation only; no application implementation, runtime tests or Astra compatibility verification claimed.

## v1.0
- Initial product specification, architecture, SQLite model, simulation, metrics, AI, internship, UI, testing, ADR and eight domain skills.
