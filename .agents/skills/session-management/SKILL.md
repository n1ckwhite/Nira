---
name: session-management
description: Restore NIRA development context and produce a reliable checkpoint before stopping or changing sessions.
---
# session-management

Start: read AGENTS, STATUS, HANDOFF, BACKLOG; inspect git status/branch/log and current diff. Compare checkpoint against actual code and tests. Read only relevant task card, docs and skills. Resume active task rather than duplicate. Preserve foreign/dirty edits; no reset/clean/force push. If checkpoint stale reconstruct from Git and actual checks.

Stop at a safe boundary before context exhaustion. Record current task, acceptance met/unmet, exact paths, migration/backup, commands/results/not-run, blockers, next single action and branch/local/push state. Update BACKLOG for task status, STATUS for verified phase/runtime summary, HANDOFF for latest checkpoint. Commit coherent changes plus checkpoint when authorized; partial WIP only on task branch, never falsely Done. No self SHA; git log -1 -- HANDOFF.md locates checkpoint. If forced interruption, next session recovers via Git. Do not rely on conversation memory or claim work continues after closing.

For context loading use context-efficiency: locate BACKLOG active/next row and dependency rows before expanding; use codebase-navigation for bounded source reads. Full file reading is appropriate when state is ambiguous. Never skip required rules. Stop with enough context left to write an honest checkpoint.
