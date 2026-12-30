# SQLite — схема и инварианты

## Общие соглашения
INTEGER PK; human issue key UNIQUE(project_id, number). FK enabled on every connection. Money integer kopecks; durations integer minutes; SP separate nonnegative numeric (prefer integer values in initial scale). Virtual dates ISO YYYY-MM-DD, real timestamps UTC ISO-8601. Version integer for optimistic updates. All project-linked rows scoped via project/workspace; validate cross-project dependencies only when explicitly supported. Use restrictive FK for historical records; archive rather than delete. Cascades only for truly owned disposable rows. JSON text for extensible metadata, not core relations. `BEGIN IMMEDIATE` for day advance, short writes; WAL/busy_timeout after testing. No LLM/network inside transactions.

## Entity map (logical, migrations staged)
| Tables | Required fields/relationships |
|---|---|
| workspaces, companies | mode, current virtual date, day index, calendar, seed, state_version, company profile |
| projects | workspace_id, key, methodology, state, goal, dates, version, archived flag |
| workflows, workflow_states, workflow_transitions | project, stable state IDs, position, semantic category, allowed transitions |
| employees, skills, employee_skills | workspace, role, name, seniority, productivity, morale/fatigue, persona, rate, employment state |
| project_members, allocations, absences, calendar_days | project/employee, valid dates, allocation minutes, absence interval, workday minutes |
| issues | project, number, parent_id, type, state_id, priority, assignee, title, description, rank, sprint_id, SP, planned/remaining minutes, due/start/done, version |
| issue_dependencies, issue_blockers | predecessor/successor, type, lag; blocker reason, opened/resolved date |
| issue_comments, issue_work_logs | author, message; employee, day, minutes, cost, issue |
| issue_status_history, issue_change_history | issue, old/new, event_id, virtual_date, sequence |
| sprints, sprint_scope_history, sprint_snapshots | goal, dates, baseline SP, lifecycle, scope event (add/remove/reestimate), completion state |
| requirements, requirement_versions, requirement_issue_links | type, version, acceptance criteria, approval state, links |
| wbs_nodes, wbs_issue_links, milestones, baselines | parent, work package, estimate, schedule, baseline version |
| stakeholders, change_requests | role, influence, interest, approval, decision and rationale |
| risks, risk_history | probability/impact 1..5, owner, response, trigger, mitigation, contingency, status |
| budgets, expenses, cost_entries | approved amount, currency, baseline, source, amount, dates; unique source key |
| quality_rules, defects, releases | DoR/DoD, gate, defect issue link, acceptance, release date |
| documents, document_versions | kind, project, Markdown, author, approval, revision |
| scenarios, scenario_instances | schema_version, template JSON, validated initial data, seed, instance |
| simulation_day_runs, domain_events, simulation_daily_snapshots | workspace, from_day, to_day, command_id, state version; event type/payload/actor/sequence; snapshot day |
| notifications, conversations, conversation_participants, messages | workspace/project, recipient, read, speaker, message order, visible date, delivery state |
| meetings, meeting_participants, meeting_decisions, action_items | date, minutes, agenda, attendance, transcript conversation_id, owner, due, status |
| llm_requests, llm_proposals | status, context hash, model, attempts, response/error, expected_state_version, approval state |
| competency_profiles, assessments, assessment_evidence, decision_log | rubric version, skill, score/level, evidence references, rationale, actor, date |
| internship_progress, interview_sessions, interview_questions, interview_answers | month, competency gates, phase, rubric, answer and feedback |
| knowledge_articles, settings | slug/version, local content, non-secret preferences |

## Invariants
- Unique(workspace_id, from_day) and unique(workspace_id, command_id) on simulation_day_runs; duplicate command returns saved result; stale expected_day rejects.
- One active sprint per Scrum team/project in v1; sprint start/end validated; no silent reassignment of closed sprint history. Reopen policy documented in METRICS.
- No cycles in WBS/issue parent/dependency graph. No self-dependency. WBS is separate from issue tree. Avoid double-counting work packages and linked tasks.
- No negative hours/cost/points. Capacity shared across projects. Work logs unique by deterministic operation/source as appropriate.
- All mutating business operations add audit history in same transaction. Order events by monotonic sequence, not timestamps alone.
- Snapshots include scope, status buckets and SP/estimates as of virtual day; retain definitions/workflow mapping version. No future leakage.
- Index all frequently queried FKs; composite indexes for project/status/rank, issue/history sequence, workspace/day, recipient/read, employee/day. Avoid speculative indexes.

## Migrations and backup
Numbered immutable SQL files, schema_migrations(version, checksum, applied_at). Apply each in an explicit transaction; avoid sqlite3 executescript implicit commit surprises (runner must deliberately control transaction). Reject checksum mismatch and DB newer than app. Back up before migration via SQLite backup API (not copying active WAL database blindly). Test clean install and upgrade from prior fixture; restore to separate path, integrity_check and foreign_key_check. No destructive migration without approval and tested backup.

## Сотрудники и команды (017)

Справочник компании общий для проектов рабочего пространства. Профиль хранит роль F09, уровень, навыки, описание характера и целочисленные проценты. Продуктивность 60–140 и коэффициент работоспособности с учётом усталости 50–100 соответствуют диапазонам SIMULATION. Для обоих 100 означает множитель 1. Настрой 0–100 хранится отдельно. Ставка в рублях за час вводится с точностью до двух знаков и хранится в копейках за час без округления.

Создание сотрудника включает его в текущий проект. Участие действует с joined_event до left_event, порядок определяется ID события. Повторное вступление открывает новую запись. Деактивация доступна после выхода из всех команд. Даты берутся из domain_events. Версионирование описано в [ADR-0005](adr/0005-company-version.md).

## 018 · Календарь и общая ёмкость

`calendar_days` хранит исключения рабочего календаря компании по датам. `capacity_entries` хранит минуты отпуска, болезни, прочей занятости и согласованной переработки для сотрудника, встречи и распределение привязаны к проекту. Время встречи задаётся минутами с полуночи. Запись интервала, проверка всех затронутых дней, изменение версии и событие `calendar.*` выполняются в одной транзакции. Дата события берётся из рабочего пространства, планируемая дата хранится в payload. См. [ADR-0006](adr/0006-company-calendar.md).

## 019 — встроенные сценарии

`scenarios` хранит проверенный исходный JSON с версией схемы. `scenario_instances` связывает его с единственным запуском для данного проекта, фактической виртуальной датой старта, seed и событием `scenario.created`. Событие фиксирует ID новых сотрудников и задач в порядке шаблона. Изменения рабочего проекта не меняют исходный JSON. См. ADR-0007.

## 020 · Закрытие дня

`simulation_day_runs` хранит поля DayResult и ссылку на событие `simulation.day_closed` в том же пространстве. Уникальны пары пространства с исходной датой и с ключом команды. `workspaces.day_index` считает закрытые дни с нуля, независимо от числа пропущенных выходных. Дата, индекс и state_version обновляются вместе с журналом и снимком в BEGIN IMMEDIATE.

`simulation_daily_snapshots` имеет один ключ на запуск. Снимок v1 включает минуты дня и доступность активных сотрудников, проекты, версии workflow, категории статусов с количеством задач и состав с ID спринта, эпика, состоянием, SP и минутами. Неизвестные оценки остаются null. Исторический снимок читается через запуск по workspace_id и from_day. См. [ADR-0008](adr/0008-day-result.md).

## Исполнение · 021

`issue_stages` хранит сотрудника, оценку, остаток и коэффициент контекста по этапу задачи. `issue_work_logs` фиксирует одну запись на задачу и дату с фактическими минутами, эффективным прогрессом, ставкой и стоимостью в копейках. События плана и списания входят в версионную историю задачи. Переходы, остатки и журнал записываются до снимка в транзакции закрытия дня. Старые дни не пересчитываются.

## События симуляции · 022

`simulation_events` связывает срабатывание правила с проектом экземпляра, событием аудита, задачей и итогом. В проекте уникальны пары правила с датой и с номером срабатывания. Причина хранится в payload события simulation.event, включая ссылку на запуск сценария или решение, результат случайной проверки и ID фактического изменения задачи по применимости. Триггер закрывает блокер при снятии или отмене задачи. Снимок v2 добавляет массив ID событий закрытого дня. События пропущенных дат сохраняются отдельно на своих датах. См. [ADR-0009](adr/0009-simulation-events.md).

## 023 · Личная переписка

Один диалог на пару проект–сотрудник. Участники — пользователь (speaker 0) и сотрудник (speaker равен employee_id). История остаётся доступной после выхода сотрудника из команды. Новые сообщения разрешены только действующим участникам. ConversationService.send принимает текст пользователя, receive проверяет автора входящего ответа и доступен только внутри приложения.

Порядок задаёт messages.seq внутри диалога. Команда с тем же command_id в пространстве повторно не записывается. Дата и время берутся из связанного domain_events. Сообщение и событие сохраняются в общей транзакции. read_through продвигается только по явной команде до показанного номера. Во входящих учитываются только ответы сотрудника после этой позиции. notification_reads хранит прочтение видимого события симуляции отдельно от решения по нему.

## 024 · Групповые встречи

Миграция переносит conversations, conversation_participants и messages с сохранением ID, порядка и read_through. Для встреч dm_employee_id равен NULL. meetings.id совпадает с ID диалога, состав хранится в conversation_participants. Уникальная пара meeting_id и employee_id в capacity_entries защищает от повторного резерва. Старые календарные записи остаются самостоятельными.

action_items ссылается на участника встречи, где 0 обозначает пользователя. Статусы proposed → confirmed → done или proposed → rejected. Обновления протокола, решений и поручений используют общую версию встречи и журнал domain_events. См. [ADR-0010](adr/0010-group-meetings.md).

## 025 · Запросы к провайдеру

`llm_requests` хранит снимок разрешённого контекста, SHA-256, провайдера, номер попытки, состояние и проверенный результат в пределах рабочего пространства. Время начала и завершения записывается в UTC. В состоянии pending результат и время завершения пусты. Обновление результата сверяет попытку и статус в транзакции. При ручном повторе сохраняются ID и входные данные. См. [ADR-0011](adr/0011-llm-requests.md).

## NIRA-042 · Миграция 028

В budgets хранятся последовательные редакции лимита, накопительного плана и необязательного прогноза в копейках. Версия 1 соответствует отсутствию плана. В expenses пара (project_id, source) служит ключом операции. Повтор с теми же данными не создаёт вторую запись, несовпадение возвращает конфликт. Дата каждой записи берётся из связанного события проекта в той же транзакции. Журнал объединяет расходы и issue_work_logs при чтении, без копирования стоимости труда.

## NIRA-043 · Миграция 029

В evm_baselines хранится одна запись на оценённую версию gantt_baselines. В evm_values каждая сумма в целых копейках связана с задачей той же версии и проекта через составной ключ gantt_items. Сервис сверяет дату, версию, полный набор задач и положительную сумму в пределах знакового 64-битного целого. Записи и событие evm.valued сохраняются в одной транзакции. Дата события определяет начало действия оценок. Для отчёта используются issue_status_history и журнал бюджета. См. [ADR-0015](adr/0015-evm-baseline.md).

## NIRA-044 · Миграция 030

Реестр stakeholders хранит роль, влияние, интерес, право согласования, канал и периодичность связи в пределах проекта. Запрос change_requests ссылается на инициатора, согласующего и при наличии на конкретные версии требования и Ганта. У каждой записи общения change_contacts собственное событие. Первичный ключ change_decisions ограничивает запрос одним решением. Составные внешние ключи проверяют принадлежность объектов проекту.

ChangeService сверяет версию проекта и виртуальный день внутри BEGIN IMMEDIATE. Решение, новая задача при одобрении, события и увеличение версии проекта фиксируются вместе. История включения задачи в планы читается из gantt_items. См. [ADR-0016](adr/0016-change-control.md).
