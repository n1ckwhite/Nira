# NIRA

Локальный симулятор IT Project Management: Jira-подобная среда, виртуальная компания, 12 месяцев практики и подготовка к Middle IT PM.

## Локальный запуск

Готов каркас FastAPI с проверкой работоспособности. Интерфейс и БД ещё не реализованы. Проверено на macOS arm64 с Python 3.12.13. Совместимость с Astra Linux предстоит проверить. Для установки нужен доступ к пакетам Python.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
pytest -q
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Откройте [GET /health](http://127.0.0.1:8000/health). Ожидается HTTP 200 и `{"status":"ok"}`. Остановка через Ctrl+C.

Настройки читаются из окружения процесса. Файл `.env.example` служит образцом, автоматической загрузки нет. По умолчанию `NIRA_DATA_DIR` указывает на `data/` в корне проекта. Без `OPENROUTER_API_KEY` выбран режим `fake`. Проверка работоспособности не обращается к LLM.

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

Команды агенту: `START`, `RESUME`, `NEXT`, `TASK NIRA-XXX`, `FIX описание`, `REVIEW`, `TEST`, `STATUS`, `STOP`. Правила в AGENTS.md. Не коммитьте .env, локальную БД, персональные данные или ключи.
