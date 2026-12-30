# Latest checkpoint

- 2026-12-30 · task/NIRA-029, local only, no push. NIRA-029 DONE, F4 in progress.
- Run make migrate for 022. New SaaS project → Проекты → Следующий день → Принять → Следующий день creates one linked Story. Existing templates remain unchanged.
- See app/modules/simulation/{rules,events,service}.py, migrations/022_simulation_events.sql, app/templates/components/simulation_events.html, docs/SIMULATION.md and ADR-0009.
- Targeted pytest exit 0 (40), upgrade regression exit 0 (5), make check exit 0 (140 + repeated smoke). Chrome 1200px light and 390px dark, HTMX decision and consequence checked. Astra and Python 3.10 unverified.
- No local blocker. Next NIRA-030, Home and notifications.
