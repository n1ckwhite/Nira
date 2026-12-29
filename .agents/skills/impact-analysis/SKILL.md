---
name: impact-analysis
description: Identify direct and indirect callers, data contracts, migrations, UI fragments, tests and historical metrics affected by a proposed NIRA change.
---
# Impact analysis

Use before changing public service contracts, shared DTOs, workflow semantics, schema, metrics, day runner, security or AI proposal types.

- Define changed behavior and affected contract; locate definition and usages with codebase-navigation. Check dynamic references (Jinja names, HTMX routes, SQL strings, scenario JSON, event types), not only Python imports.
- Build a short impact list: owner module, direct callers, tables/migrations and persisted data, domain invariants, API/forms/templates, relevant tests and docs. Mark confirmed vs suspected; text search is not proof of no dynamic callers.
- Check historical compatibility: immutable migrations, previous snapshots, closed sprint credits, virtual dates, shared capacity, WBS/dependency integrity, risk/budget units and audit atomicity. A semantic change to metrics requires versioned definition and explicit policy; do not silently rewrite history.
- Check backwards compatibility and rollback/backup; prefer additive contracts and minimal diff. Update consumers and tests together, record ADR if architectural decision changes. Do not expand scope to unrelated refactors.
- After patch, repeat relevant searches and review diff; run affected unit/integration tests and required phase gates. Record unresolved downstream risk and next action.

No dependency graph server, indexing service or mandatory AST tool. Optional ast-grep is only for structural queries when already available; static analysis cannot prove runtime behavior.
