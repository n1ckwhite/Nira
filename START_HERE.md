# Запуск работы над NIRA — kit v1.2

Открой/клонируй актуальный репозиторий (сохрани скрытый каталог .agents). Передай агенту текст PROMPT.md. Это проектная документация, не готовое приложение. Не запускай предполагаемые make targets, пока Foundation не реализован.

## Каждая сессия
AGENTS.md → STATUS.md → HANDOFF.md → нужные строки BACKLOG.md → нужный этап ROADMAP.md → Git inspection → task card и применимые docs/skills. MASTER_SPEC.md определяет требования; CONTRACTS.md и docs/ARCHITECTURE.md — технические границы. Не загружай все документы, если задача локальна. Используй progressive disclosure и scoped search из docs/CODE_NAVIGATION.md: rg опционален, Git fallback обязателен при отсутствии rg и наличии Git. 17 skills находятся в .agents/skills; при отсутствии автоматического обнаружения ASTRA 3 читай SKILL.md вручную.

Первая задача NIRA-001. После реализации каждого среза следуй AGENTS.md и docs/GIT_WORKFLOW.md, обновляй checkpoint. Для следующей сессии достаточно команды «Продолжай NIRA по AGENTS.md и HANDOFF.md». Если предыдущая оборвалась, проверь diff/log и тесты; не сбрасывай изменения.
