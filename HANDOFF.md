# Latest checkpoint

- 2026-12-30 · task/NIRA-029, local only, no push. NIRA-029 DONE, F4 in progress.
- Run make migrate for 022. New SaaS project → Проекты → Следующий день → Принять → Следующий день creates one linked Story. Existing templates remain unchanged.
- See app/modules/simulation/{rules,events,service}.py, migrations/022_simulation_events.sql, app/templates/components/simulation_events.html, docs/SIMULATION.md and ADR-0009.
- NIRA-029 review fixes P2/P3 in projects/{routes,service}.py, simulation/repository.py and project templates. Native decisions retain drafts. Overview reads date and events in one transaction. Regressions in tests/integration/test_projects.py failed before fixes, passed after.
- Targeted pytest exit 0 (5), make check exit 0 (142 + repeated smoke). Chrome 1200px light without JS and 390px dark HTMX retained drafts on accept. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-030, Home and notifications.
