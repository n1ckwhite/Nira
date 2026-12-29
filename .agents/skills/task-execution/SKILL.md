---
name: task-execution
description: Deliver one independently verifiable vertical slice using dependency-aware backlog and acceptance tests.
---
# task-execution

Read BACKLOG, task card if any, relevant specs/contracts and skills. Select next TODO with dependencies DONE, or resume IN_PROGRESS. Refine observable acceptance, scope, negative cases and files; split oversized tasks retaining stable IDs. Mark IN_PROGRESS. Implement smallest real end-to-end path: domain/service/repository/route/template only as needed. Add migrations only when necessary. Run targeted and relevant regression tests, then checkpoint. Mark DONE only with acceptance evidence; blocked or unrun required tests remain not Done. Avoid speculative features, dead controls, artificial metrics or unrelated refactors. Keep ROADMAP phase gate separate from task status.

Locate existing implementations with codebase-navigation. Apply impact-analysis to cross-cutting changes, test-driven-development to domain rules and bug fixes, systematic-debugging to failures. Use context-efficiency to narrow context and quality for fresh verification after final changes. These skills complement, not replace, acceptance and existing domain skills.
