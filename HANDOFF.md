# Latest checkpoint

- 2026-12-30 · task/NIRA-026 from task/NIRA-025 (b2c664c), local only, no push.
- NIRA-026 DONE. F4 in progress. Run make migrate before use (019_scenarios.sql). Projects → Сценарий SaaS. Fixed SAAS key, seed 26001, existing company and virtual date preserved.
- See scenarios/saas.json, app/modules/simulation/, app/modules/projects/routes.py, app/templates/pages/scenario.html and docs/adr/0007-scenario-instances.md.
- Targeted pytest -k 'saas or scenario or test_company or test_team' exit 0 (24). make check exit 0 (114 + repeated smoke). Temporary upgrade/restore, rollback, restart, stale preview, full/HTMX responses and Chrome preview at 1150/390px checked. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-027, atomic day runner.
