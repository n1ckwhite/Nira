# NIRA-013 — Issue drawer and links

F2 · F03/F04 · after NIRA-012. Board and backlog open the same editor as the issue page.
Keep filters and keyboard focus. Reuse workflow blockers and versioned refinement history.
Comments belong to NIRA-014.

Migration 006 adds optional planning dates, criteria, labels, parent and predecessor links.
Existing epic grouping stays independent. Reject foreign, self and cyclic links in the
projects service inside the write transaction. Test invalid dates, stale edits, escaped
history, rollback and restart in tests/integration/test_projects.py. Check both themes.
