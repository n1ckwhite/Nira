# Latest checkpoint

- 2026-12-30 · task/NIRA-033, local only, no push. NIRA-033 DONE, F5 in progress.
- Apply migration 025 with make migrate before using request storage. Existing user database untouched. See app/integrations/llm/, migrations/025_llm_requests.sql, docs/AI.md and docs/adr/0011-llm-requests.md.
- Without a key app.state.llm uses the deterministic offline fake. Input is bounded by UTF-8 bytes and field sizes. Only text responses are accepted. With a key the adapter remains unset until NIRA-034. No automatic chat delivery yet.
- NIRA-033 P2 fixed in app/integrations/llm/provider.py. Both Usage counters capped at 2^63-1. Oversized counts yield invalid_response and allow retry after restart. Regression exit 1 before fix (2 failures). tests/test_llm.py exit 0 (15), make check exit 0 (170 + repeated smoke). FastAPI telemetry deprecation warning. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-034, OpenRouter adapter.
