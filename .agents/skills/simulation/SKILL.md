---
name: simulation
description: Implement deterministic virtual day execution and causal events.
---
# simulation

Read SIMULATION and DATABASE. Keep day runner atomic and idempotent, use seed + stable ordering, shared capacity, explicit task stages, blockers and dependency checks. No network or LLM in transaction. Verify progress/cost/availability with fixed fixtures, two projects, retries, restart and injected rollback.
