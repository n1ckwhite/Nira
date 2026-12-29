# NIRA-004 — first usable vertical slice

Stage F1, depends on NIRA-003. Requirements F02/F03 and history. Read CONTRACTS.md, docs/DATABASE.md, docs/UI.md, docs/TESTING.md. Skills database, web-ui, pm-domain, quality, task-execution.

Implement project create/list/detail and issue create/list scoped to project, minimal HTML forms/full pages with progressive HTMX where available. Use real SQLite/UoW and default workflow. Project key unique; issue number unique within project, generated atomically. Validate title/type/project/key; default state valid; create audit event with actual workspace/actor/date, no fake metrics. Repository doesn't commit. Use current schema or new numbered migration only if required. No sprint, employee AI, drag/drop, fake dashboard or full issue editor in this task. NIRA-005 handles consolidated layout/security/partial behavior; mutations must already have baseline protection or remain inaccessible until it lands.

Acceptance: browser/TestClient creates project then issue, both appear in listing after app restart; invalid/duplicate inputs are visible, DB constraints enforced, failed operation rolls back audit and state together; tests temporary DB, no key. Verify exact commands and paths in checkpoint; defer broader board/workflow to F2. If interrupted preserve working edits and identify next smallest test.
