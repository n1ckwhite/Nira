# Latest checkpoint

- 2026-12-30 · task/NIRA-034, local only, no push. NIRA-034 DONE, F5 in progress.
- app/main.py selects OpenRouterProvider with OPENROUTER_API_KEY, otherwise FakeProvider. See app/config.py, app/integrations/llm/openrouter.py, docs/AI.md and docs/adr/0012-openrouter-client.md. Existing migration 025 required. No schema change.
- NIRA-034 P2 fixes in app/integrations/llm/openrouter.py. Direct HTTPX transport avoids INFO reason-phrase logs. Reject encoded bodies before reading and cap raw JSON at 128 KiB.
- Regression tests failed before fix (2, exit 1). tests/test_llm.py + tests/test_bootstrap.py exit 0 (44). Local HTTPTransport 401 with test key at INFO exit 0. make check exit 0 (197 + repeated smoke). FastAPI telemetry deprecation warning. Live smoke not run. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-035, scoped role context and meeting orchestration. No automatic chat delivery yet.
