---
name: session-management
description: Recover interrupted or complex NIRA sessions and preserve a reliable checkpoint.
---
# Session management

Optional: routine start/stop is fully specified in AGENTS.md. Use this skill for dirty/divergent branches, stale handoff, interruption or context exhaustion.

Start from AGENTS/HANDOFF and short Git status. Inspect relevant diff/staged diff and bounded log only when needed. Locate current BACKLOG row/dependencies, read STATUS only for conflicting or needed facts. Preserve foreign changes; never reset/clean/force push. Reconstruct from actual evidence if checkpoint stale.

Stop before context exhaustion. Record task, acceptance met/unmet, paths, exact relevant checks/exit codes, migration/backup if applicable, blockers, branch/local/push state and next concrete action. Update BACKLOG only for changed status and STATUS only for changed verified facts. HANDOFF replaces the last checkpoint, not a transcript. Commit when authorized, incomplete WIP only on task branch. No self SHA; git log -1 -- HANDOFF.md locates checkpoint. Do not claim background work.
