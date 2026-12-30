# Latest checkpoint

- 2026-12-30 · task/NIRA-034, local only, no push. NIRA-034 DONE, F5 in progress.
- app/main.py selects OpenRouterProvider with OPENROUTER_API_KEY, otherwise FakeProvider. See app/config.py, app/integrations/llm/openrouter.py, docs/AI.md and docs/adr/0012-openrouter-client.md. Existing migration 025 required. No schema change.
- tests/test_llm.py + tests/test_bootstrap.py exit 0 (40). make check exit 0 (193 + repeated smoke). MockTransport covered validation, private errors, timeout, retries and SQLite write access during HTTP. FastAPI telemetry deprecation warning. Live smoke not run. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-035, scoped role context and meeting orchestration. No automatic chat delivery yet.
