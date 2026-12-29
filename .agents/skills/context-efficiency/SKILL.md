---
name: context-efficiency
description: Reduce unnecessary NIRA context when task scope, search output or repeated reads become excessive.
---
# Context efficiency

AGENTS.md defines the mandatory minimal workflow; this skill is optional, not startup reading. Use only if context is growing or retrieval is inefficient.

- Maintain task ID, acceptance, current hypothesis, changed paths and unresolved evidence. Do not copy entire specs or outputs into summaries.
- Before a read/search/skill activation ask what specific missing fact it supplies. If known, reuse it; if no concrete need, skip it. Prefer direct path/symbol and one tool. Stop when evidence is sufficient.
- Initial search output 10–20 relevant hits; initial read 30–80 lines around a hit. Expand to complete logical units, necessary contracts and negative cases. These are adjustable retrieval limits, not safety/test limits.
- Load only selected skill bodies; normally 0–2 for a task. Open a referenced doc only for a concrete missing rule. No recursive reading of references, broad repo listings, web research or duplicate tool calls by default.
- For large output request summary, relevant traceback or bounded ranges; never truncate required failure evidence or hide errors. Re-read only materially changed or stale facts.
- If context is tight, finish a coherent checkpoint rather than start another task. Measure actual usage if the agent exposes it; do not estimate savings as measured facts.
