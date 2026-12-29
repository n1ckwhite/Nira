---
name: quality
description: Test, secure, document and release NIRA on local Astra Linux.
---
# quality

Read TESTING and AGENTS. Run pytest with temporary DB/fake LLM, migration and restart smoke, validate localhost security and backup restore. Record exact commands/results and target environment; do not claim unrun tests. Check no dead buttons, no paid dependencies, no keys in logs. Update STATUS and README with actual steps.

## Verification before completion
For each acceptance claim identify the specific evidence. Run fresh relevant checks after the final production/test change (targeted tests and required regression/phase gate), capture command and exit code, inspect actual output including failures/skips. A prior green run or successful unrelated command is not evidence for the final diff. Never use a pipeline that masks failure, infer success from silence, suppress a failing test or report tests passed if not executed. Distinguish code inspection, documentation validation, automated tests, manual checks and target-OS verification. Review actual diff and staged files with code-review; re-run affected checks after material fixes. Record incomplete/unavailable gates honestly; BACKLOG cannot be DONE if required acceptance unmet. Use systematic-debugging for failures, test-driven-development for domain behavior, impact-analysis for cross-cutting changes. No real API key or user DB for tests. Checkpoint via session-management; no duplicate verification skill needed.
