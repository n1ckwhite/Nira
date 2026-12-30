# Latest checkpoint

- 2026-12-30 · main, pushed through 912346b to origin/main. NIRA-035 DONE, F5 in progress.
- FIX NIRA-035 P1/P2. app/modules/communication/replies.py checks the full saved snapshot before retry and inside delivery. Changed context requires a new question. HTMX retries preserve the composer in app/templates/pages/inbox.html and meetings.html. See docs/AI.md. No schema change.
- tests/test_llm.py and tests/integration/test_projects.py regression selection failed before fix (5, exit 1), passed after (5, exit 0), including Chrome DM and meeting drafts. make check exit 0 (208 + repeated smoke). FastAPI telemetry deprecation warning. Live OpenRouter, Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-036, typed proposals and scenario generation.
