# Development backlog — v1.1

Единственный источник статусов задач разработки (не пользовательских задач внутри NIRA). Порядок ROADMAP; зависимости обязательны. Все начальные статусы TODO: проверен только комплект документов, продукт не реализован. Идентификаторы NIRA-001…007 сохранены, последующие стабильны. Новые задачи получают следующий свободный ID; не перенумеровывать. Перед работой выбрать одну готовую задачу, уточнить её acceptance и затрагиваемые файлы в docs/tasks/NIRA-XXX.md при существенной сложности.

Статусы: TODO → IN_PROGRESS → DONE; BLOCKED с причиной и способом разблокировки. Только одна IN_PROGRESS на ветку/исполнителя. DONE требует коммита, evidence тестов в HANDOFF/STATUS или task card и выполненных критериев. Если проверка обязательна и недоступна, оставить IN_PROGRESS/BLOCKED; не отмечать всю фазу DONE. Декомпозиция не отменяет MASTER_SPEC: если обнаружен непокрытый пункт, добавить задачу до закрытия фазы. Нельзя считать все будущие детали окончательно спроектированными.

| ID | Stage | Status | Slice | Depends on | Acceptance |
|---|---|---|---|---|---|
| NIRA-001 | F0 | DONE | Проверить репозиторий и целевое окружение | — | Записаны фактические OS/Python/SQLite, ограничения и доступные команды; неизвестное помечено. |
| NIRA-002 | F1 | DONE | App factory, config и bootstrap | NIRA-001 | Приложение импортируется; локальный запуск и health endpoint; зависимости закреплены после проверки. |
| NIRA-003 | F1 | DONE | SQLite, UoW и migration 001 | NIRA-002 | Чистая база, seed workflow, FK, rollback, migration checksum и повторный запуск проверены. |
| NIRA-004 | F1 | DONE | Создание проекта и задачи | NIRA-003 | Две рабочие HTML-формы, list/read, валидация, уникальный ключ и audit; данные сохраняются после рестарта. |
| NIRA-005 | F1 | TODO | Jira layout и HTMX | NIRA-004 | Локальный HTMX с лицензией, partial/full forms, Host/Origin/CSRF, видимые ошибки, навигация только к рабочим экранам. |
| NIRA-006 | F1 | TODO | Команды разработки и приёмка F1 | NIRA-005 | setup/run/test/lint/migrate/smoke/check/backup или явные отложенные gates; temp DB, README, тест рестарта. |
| NIRA-007 | F1 | TODO | Закрыть F1 | NIRA-006 | Фактические результаты acceptance, ADR и состояние обновлены; нет критических заглушек. |
| NIRA-008 | F2 | TODO | Issue workflow | NIRA-007 | Допустимый переход выполняется; недопустимый и stale version отклонены; blocked/reopen/cancel семантика. |
| NIRA-009 | F2 | TODO | История статусов и изменений | NIRA-008 | Аудит той же транзакцией, старое/новое состояние, последовательность, виртуальная дата. |
| NIRA-010 | F2 | TODO | Product Backlog и rank | NIRA-009 | Порядок сохраняется; эпики, приоритеты, типы, SP и часы раздельно. |
| NIRA-011 | F2 | TODO | Board и WIP feedback | NIRA-010 | Колонки по workflow, фильтрация, блокеры и явный WIP; клавиатурное перемещение. |
| NIRA-012 | F2 | TODO | Drag & Drop | NIRA-011 | Сервер подтверждает move/rank; ошибочный перенос откатывается, keyboard fallback остаётся. |
| NIRA-013 | F2 | TODO | Issue drawer и связи | NIRA-012 | Редактирование деталей, AC, parent, labels, даты и blockers; без циклов. |
| NIRA-014 | F2 | TODO | Комментарии | NIRA-013 | Автор, порядок, история и escaping; комментарий не изменяет факты. |
| NIRA-015 | F2 | TODO | Поиск и фильтры | NIRA-014 | Поиск и фильтры по проекту, статусу, приоритету, исполнителю; сохранение при HTMX swap. |
| NIRA-016 | F3 | TODO | Sprint lifecycle и scope history | NIRA-015 | Goal, даты, start/close, scope changes, closed credit, перенос незавершённых. |
| NIRA-017 | F3 | TODO | Scrum артефакты и оценки | NIRA-016 | Product Goal, DoR/DoD, Increment, planning poker/estimates с раздельными SP/часами. |
| NIRA-018 | F3 | TODO | Kanban/Scrumban policies | NIRA-015 | Pull, WIP, классы сервиса; Kanban работает без sprint. |
| NIRA-019 | F3 | TODO | Waterfall/Hybrid phases | NIRA-015 | Milestones, baseline, phase gates, change request; без обязательных sprint. |
| NIRA-020 | F3 | TODO | Requirements и SMART | NIRA-015 | Версии ФТ/НФТ, AC, traceability, approval, цель. |
| NIRA-021 | F3 | TODO | WBS и оценки | NIRA-020 | Отдельное дерево, no cycles, leaf aggregation, expert/analog/three-point estimates. |
| NIRA-022 | F3 | TODO | Dependencies и CPM | NIRA-021 | DAG, FS, float и critical paths; fixture из METRICS. |
| NIRA-023 | F3 | TODO | Gantt и baseline | NIRA-022, NIRA-019 | План/факт, зависимости, milestone, критический путь; historical baseline. |
| NIRA-024 | F4 | TODO | Company, roles и employee profiles | NIRA-023, NIRA-017, NIRA-018 | Роли, характеристики, ставки, project membership, сохранение. |
| NIRA-025 | F4 | TODO | Calendar и shared capacity | NIRA-024 | Отпуска, встречи, overtime, несколько проектов; единицы минут. |
| NIRA-026 | F4 | TODO | Scenario schema и готовый SaaS | NIRA-025 | Валидируемый versioned JSON, seed, preview, offline instantiation. |
| NIRA-027 | F4 | TODO | Atomic day runner | NIRA-026 | Идемпотентность, stale day, rollback, restart и snapshot. |
| NIRA-028 | F4 | TODO | Task execution и quality stages | NIRA-027 | Progress, dependencies, blockers, WIP, DoD и work logs. |
| NIRA-029 | F4 | TODO | Event rules и consequences | NIRA-028 | Сценарные/случайные/decision events, seed, видимость и разрешение. |
| NIRA-030 | F4 | TODO | Home и notifications | NIRA-029 | Рабочий день, реальные inbox events, поручения и блокеры; 3-day fixture. |
| NIRA-031 | F5 | TODO | Conversation persistence и Inbox | NIRA-030 | DM, участники, последовательность, read/unread, scope. |
| NIRA-032 | F5 | TODO | Group meetings и action items | NIRA-031 | Agenda, duration, roster, transcript, minutes, capacity reserved once. |
| NIRA-033 | F5 | TODO | Provider interface и fake LLM | NIRA-032 | Request states, bounded context, errors; offline deterministic fake. |
| NIRA-034 | F5 | TODO | OpenRouter adapter | NIRA-033 | Env key, timeout/retry/429, validation, no transaction across network; live optional. |
| NIRA-035 | F5 | TODO | Role context и meeting orchestration | NIRA-034 | Scoped persona, bounded replies, participant validation, no hidden future data. |
| NIRA-036 | F5 | TODO | Typed proposals и scenario generation | NIRA-035 | Preview, approval, stale rejection, audit, schema validation; no arbitrary code. |
| NIRA-037 | F6 | TODO | Metric history queries | NIRA-036 | As-of scope/status snapshots, versioned definitions, empty/null. |
| NIRA-038 | F6 | TODO | Scrum metrics | NIRA-037 | Velocity, burndown, burnup, goal; fixture and reopen policy. |
| NIRA-039 | F6 | TODO | Flow metrics | NIRA-037 | CFD, lead/cycle, throughput, WIP, aging/blocked; cohort fixture. |
| NIRA-040 | F6 | TODO | Reports UI и glossary | NIRA-038, NIRA-039 | Реальные графики, filters, table fallback, формулы, без fake values. |
| NIRA-041 | F7 | TODO | Risk register/matrix | NIRA-040 | 1..5 scores, mitigation/trigger/owner, realised risk связан с issue. |
| NIRA-042 | F7 | TODO | Budget и resource views | NIRA-041 | Копейки, logs+expenses, approved/planned/actual/forecast, shared load. |
| NIRA-043 | F7 | TODO | EVM и project reports | NIRA-042 | Baseline, PV/EV/AC, null divisions, без SP-to-money. |
| NIRA-044 | F7 | TODO | Stakeholders и change control | NIRA-043 | Approval, communication, CR, traceability, scope/baseline history. |
| NIRA-045 | F7 | TODO | Quality, releases и incidents | NIRA-044 | Gates, defects, technical debt, release acceptance, RCA/postmortem. |
| NIRA-046 | F7 | TODO | Documents и closure | NIRA-045 | Versioned templates, virtual approvals, closure, lessons learned. |
| NIRA-047 | F8 | TODO | Internship onboarding | NIRA-046 | Вымышленная компания, первая встреча, документы, поручения, первый день. |
| NIRA-048 | F8 | TODO | Программа 12 месяцев и сценарии | NIRA-047 | Month progression, calendar, varied methodologies, difficulty/evidence gates. |
| NIRA-049 | F8 | TODO | Mentor policy и knowledge base | NIRA-048 | Ранние подсказки, Middle только post-action assessment, offline glossary. |
| NIRA-050 | F8 | TODO | Multi-project и workplace realism | NIRA-049 | Два проекта, shared resource conflicts, эскалации, отпуск/уход, причинные эффекты. |
| NIRA-051 | F9 | TODO | Evidence и competency rubric | NIRA-050 | 24 области, versioned evidence, no automatic Middle; missing AI analysis pending. |
| NIRA-052 | F9 | TODO | Feedback и final report | NIRA-051 | Decision rationale, gaps, progress and honest simulation labels. |
| NIRA-053 | F9 | TODO | Interview simulator | NIRA-052 | HR, methods, case, technical, stakeholder; open questions and follow-ups, no hints mid-assessment. |
| NIRA-054 | F10 | TODO | Settings и backup/restore | NIRA-053 | Theme, calendar, LLM config, import/export, confirmation, restore verified. |
| NIRA-055 | F10 | TODO | Security и migration regression | NIRA-054 | CSRF/XSS/SQL/path tests, upgrade, restart, backup and no secrets. |
| NIRA-056 | F10 | TODO | Full offline acceptance | NIRA-055 | 12-month accelerated fixture and 2-project path, metrics, persistence, no network. |
| NIRA-057 | F10 | TODO | Release and Astra verification | NIRA-056 | Measured launch where target available, actual commands, UX audit, README and limitations. |
