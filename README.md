# NIRA

Локальный симулятор IT Project Management: Jira-подобная среда, виртуальная компания, 12 месяцев практики и подготовка к Middle IT PM.

**Architecture Kit v1.4 — documentation only.** Приложение ещё не реализовано, команды запуска и тестирования будут добавлены в Foundation. Стек: Python, FastAPI, SQLite, Jinja2, HTMX, OpenRouter (openrouter/free), локально на Astra Linux.

## Для разработчика / AI agent
- [START_HERE.md](START_HERE.md) — начало и возобновление работы.
- [PROMPT.md](PROMPT.md) — стартовая команда.
- [AGENTS.md](AGENTS.md) — обязательные правила.
- [MASTER_SPEC.md](MASTER_SPEC.md) — продукт.
- [ROADMAP.md](ROADMAP.md) / [BACKLOG.md](BACKLOG.md) — этапы и задачи.
- [STATUS.md](STATUS.md) / [HANDOFF.md](HANDOFF.md) — проверенный прогресс и checkpoint.
- [PROJECT_MAP.md](PROJECT_MAP.md) / [CONTRACTS.md](CONTRACTS.md) — карта и контракты.
- [docs/DEV_COMMANDS.md](docs/DEV_COMMANDS.md) — планируемые команды.
- [docs/CODE_NAVIGATION.md](docs/CODE_NAVIGATION.md) — точечный поиск и выборочная загрузка 17 skills.
- [docs/UI.md](docs/UI.md) — утверждённая дизайн-система NIRA v1.0 (Jira + Linear).
- [CHANGELOG.md](CHANGELOG.md) — изменения комплекта.

Команды агенту: `START`, `RESUME`, `NEXT`, `TASK NIRA-XXX`, `FIX описание`, `REVIEW`, `TEST`, `STATUS`, `STOP`. Правила в AGENTS.md. Первая задача: NIRA-001. Проверка целевого окружения и запуск приложения ещё не выполнялись. Не коммитьте .env, локальную БД, персональные данные или ключи.
