---
name: context-efficiency
description: Minimize repeated reading and oversized tool output while retaining enough evidence to implement and resume NIRA tasks safely.
---
# Context efficiency

Progressive disclosure (docs/CODE_NAVIGATION.md):
- L1 startup: AGENTS, STATUS, HANDOFF and short Git state; load this skill and the applicable session workflow instructions.
- L2 task: locate active/next eligible BACKLOG row and prerequisite rows; read phase gate, task card if present, only relevant skill bodies and domain docs. MASTER_SPEC is authoritative; retrieve relevant sections. Read full required rules where scope cannot be determined from excerpts.
- L3 source: exact symbol search, bounded ranges, direct callers, tests and necessary migrations/templates. Start with paths/line numbers rather than large file dumps. For large logs start with failure summary/tail, then relevant traceback. Do not truncate away needed evidence.
- L4 deep: wider dependency graph, ADRs, history, performance evidence only when required. For unfamiliar architecture or high-risk changes expand scope deliberately.

Use metadata/name/description to select skills, then read the selected SKILL.md and its references. Do not load all 17 bodies by default. Keep a working set of task ID, acceptance, facts, unresolved questions and touched paths. Reuse confirmed information within the session; re-read changed files. Summarize conclusions, not entire tool outputs; no invented token budget or guaranteed savings. If context becomes tight, checkpoint using session-management before starting another slice. Never omit security checks, business rules or failing tests for brevity.
