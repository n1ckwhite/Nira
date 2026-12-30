# Latest checkpoint

- 2026-12-30 · task/NIRA-035, local only, no push. NIRA-035 DONE, F5 in progress.
- app/modules/communication/replies.py coordinates scoped DM and meeting replies. See app/templates/pages/_reply.html, docs/AI.md and docs/adr/0013-dialogue-rounds.md. Existing migration 025 required. No schema change.
- tests/test_llm.py and tests/integration/test_projects.py targeted exit 0 (14). make check exit 0 (203 + repeated smoke). Chrome offline checks for inbox and meetings at 375/1220 px, both themes, addressed HTMX reply. FastAPI telemetry deprecation warning. Live OpenRouter, Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-036, typed proposals and scenario generation.
