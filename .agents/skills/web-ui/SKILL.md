---
name: web-ui
description: Build NIRA FastAPI/Jinja2/HTMX interfaces using the approved fixed design tokens and reusable screen patterns.
---
# web-ui

Read only needed sections of docs/UI.md (approved Design System v1.0) and relevant service contracts. Reuse tokens.css, base.css, components.css and existing Jinja components. No new palette, design references, UI framework, fonts, CDN, or speculative screens; implement the current task only. For Foundation create the token files from UI.md, do not redesign. Keep actual workflow statuses distinct, use semantic labels and accessible controls. Full/partial render, server validation, CSRF, local assets, keyboard fallback for drag, meaningful empty/error/loading states. Never create dead controls or fake data. Test relevant mutations, stale versions, partial errors and both themes when changed. No extra skills or web search unless a concrete missing fact/risk requires it.
