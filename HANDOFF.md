# Latest checkpoint

- 2026-12-30 · task/NIRA-036, local only, no push. NIRA-036 DONE, F5 complete.
- Migration 026 required (make migrate). app/modules/communication/proposals.py and proposal_routes.py, app/templates/pages/proposals.html. Projects → generate scenario, closed meeting → suggest action. See docs/AI.md and docs/adr/0014-proposal-approval.md.
- tests/test_proposals.py exit 0 (15). make check exit 0 (223 + repeated smoke). Chrome offline HTMX approval paths at 1220/375 px, theme switch, exit 0. FastAPI telemetry deprecation warning. OpenRouter via MockTransport only. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-037, metric history queries.
