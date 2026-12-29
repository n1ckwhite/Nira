---
name: test-driven-development
description: Implement NIRA business rules and bug fixes with failing behavior tests, minimal implementation and verified refactoring.
---
# Test-driven development

Default for deterministic domain rules, metrics, CPM/WBS, capacity, workflow transitions, migration invariants, idempotency, LLM validation and bug fixes. Use pytest with temp DB/fake provider, no network or user data.

1. Translate task acceptance into an observable test, including negative case and boundary where relevant. Establish a baseline; create the smallest regression/behavior test first.
2. RED: run targeted test; confirm it fails for missing/wrong behavior, not import/setup error. For a known defect verify failure before fix when feasible.
3. GREEN: implement the simplest correct production behavior, not a hardcoded fixture; rerun targeted test. Preserve contracts, audit and data integrity.
4. REFACTOR: only improve relevant code with tests green. Run affected integration/regression checks; no test deletion, weakened assertions or mocked-away domain behavior.
5. Record exact commands, outcomes, exit codes and not-run limitations. Follow quality and code-review before DONE.

Examples: fixed CPM DAG and cycle rejection; velocity with reopen and scope change; duplicate day advance and stale version; shared capacity across two projects; rollback with audit; invalid LLM proposal. For documentation-only, environment inspection or UI visual changes use appropriate acceptance/manual checks instead of artificial red tests. If a red test cannot reasonably be executed, explain and use verifiable alternative; mandatory unrun gates remain incomplete.
