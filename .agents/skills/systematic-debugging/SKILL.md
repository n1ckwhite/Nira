---
name: systematic-debugging
description: Reproduce NIRA failures, isolate root causes and verify targeted fixes with regression tests rather than speculative patches.
---
# Systematic debugging

Use when tests fail, state is inconsistent, HTMX misbehaves, metrics differ, or AI calls fail. Do not start with random code changes.

1. Capture exact failure, expected vs actual, command, exit code, relevant traceback, environment, task/seed/virtual date if applicable; redact secrets. Use temporary DB and fake LLM. Never debug by mutating user data.
2. Reproduce the smallest failing case. If intermittent, record seed, ordering, concurrency or input conditions; distinguish observation from hypothesis.
3. Trace the boundary: route → service → domain/repository → SQLite, or response → HTMX DOM; for LLM trace request state, validation and proposal boundary without logging secret/raw private context. Compare known-good path and recent diff.
4. Form one falsifiable hypothesis, run smallest discriminating experiment, then reassess. Inspect state/history and transaction boundaries; avoid swallowing exceptions, adding retries to deterministic bugs, weakening assertions or changing expected results to make tests pass.
5. Add regression test that fails for the actual defect (see test-driven-development), implement smallest root-cause fix, rerun it and affected suites. If repeated hypotheses fail, widen investigation and record what was ruled out; do not keep applying blind patches.
6. Verify side effects and restart/idempotency where appropriate; record evidence in HANDOFF. If unable to reproduce or verify, report uncertainty and leave required gate incomplete.

Use codebase-navigation for search and impact-analysis for blast radius. Escalate destructive recovery, migration changes or unresolved architecture conflicts instead of silently bypassing safeguards.
