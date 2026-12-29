---
name: web-ui
description: Build NIRA FastAPI/Jinja2/HTMX interfaces using the approved fixed design tokens and reusable screen patterns.
---
# web-ui

Read only the target screen heading or component rule in docs/UI.md and relevant service contracts. Follow UI context budget: Foundation implements shared tokens/layout once; subsequent screens reuse them; component fixes inspect direct usages only. Never read all screen blueprints by default. Reuse tokens.css, base.css, components.css and existing Jinja components. No new palette, design references, UI framework, fonts, CDN, or speculative screens; implement the current task only. For Foundation create the token files from UI.md, do not redesign. Keep actual workflow statuses distinct, use semantic labels and accessible controls. Full/partial render, server validation, CSRF, local assets, keyboard fallback for drag, meaningful empty/error/loading states. Never create dead controls or fake data. Test relevant mutations, stale versions and partial errors. Visual checks cover changed screen/component in both themes and affected consumers of shared changes, not all tabs without a regression reason or phase gate. Record unavailable browser checks honestly. No extra skills or web search unless a concrete missing fact/risk requires it.
