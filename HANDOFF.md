# Latest checkpoint

- 2026-12-30 · task/NIRA-036, local only, no push. NIRA-036 DONE, F5 complete.
- Review fixes in app/modules/communication/{proposals,proposal_routes}.py and app/integrations/llm/{provider,openrouter}.py. Request hashes bind local proposal versions before generation. Open meetings return 409. Migration 026 remains current.
- Both regressions failed before fix (exit 1). tests/test_proposals.py + tests/test_llm.py exit 0 (66). make check exit 0 (225 + repeated smoke). FastAPI telemetry deprecation warning. OpenRouter via MockTransport only. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-037, metric history queries.
