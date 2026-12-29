# NIRA — продуктовая спецификация v1

## Цель и границы
Локальная рабочая среда виртуальной IT-компании, Jira-подобное ядро + 12 календарных месяцев виртуальной стажировки PM + текстовые коммуникации с ИИ + справочник + оценка и тренировочные собеседования. Цель: подготовка к Middle IT PM российского рынка (HH.ru), не гарантия трудоустройства и не коммерческий опыт. Один пользователь с опытом разработки/техлида. Интерфейс русский с английской терминологией. Пользователь должен ощущать настоящую работу, а не тест или игру.

Два режима: Workspace — ручное управление проектами; Internship — управление как PM, техническое исполнение принадлежит сотрудникам и движку. Сценарии готовые и генерируемые LLM, с предварительным просмотром и валидацией. Методология задаётся сценарием либо выбирается пользователем там, где сценарий допускает выбор. Время ручное, единый рабочий календарь компании, «Следующий рабочий день». Сотрудники автоматически выполняют задачи с учётом ёмкости и сложности. События сценарные, случайные и обусловленные решениями. Индивидуальные и групповые текстовые встречи. Наставник помогает на ранних этапах, на Middle только оценивает. С Middle — несколько проектов и общие ресурсы. Сотрудники имеют характеры, ошибки, конфликты, отпуска, болезни, переработки, увольнения.

## Функциональный каталог
| ID | Область | Требования |
|---|---|---|
| F01 | Workspace | Home, My Work, Projects, Inbox, Calendar, Meetings, Team, Documents, Internship, Knowledge, Settings; поиск, фильтры, уведомления |
| F02 | Projects | создание вручную/из сценария/LLM, архивирование, цели, сроки, бюджет, состав, статусы Draft/Planning/Active/On Hold/Completed/Cancelled/Archived |
| F03 | Issues | Epic, Story, Task, Subtask, Bug, Spike; ключ, описание, приоритет, исполнитель, родитель, sprint, SP, часы план/факт/остаток, даты, acceptance criteria, метки, комментарии, зависимости, блокеры, история |
| F04 | Board | Backlog, To Do, In Progress, Code Review, QA, Done; настраиваемый workflow, блокер отдельно, reopen/cancel; DnD, WIP, swimlanes, сортировка, drawer, фильтры |
| F05 | Scrum | Product Goal, Product Backlog, Sprint Goal, Sprint Backlog, Planning, Daily, Review, Retro, Increment, DoD, DoR (доп. практика), refinement, planning poker; PO/SM/Developers сохраняют свою ответственность |
| F06 | Flow | Kanban pull, WIP, continuous flow, classes of service, Scrumban; без обязательных спринтов |
| F07 | Waterfall | фазы, baseline, milestones, согласования, change requests, Gantt, CPM, план-факт; Hybrid допускается |
| F08 | Planning | SMART, WBS отдельная от issue hierarchy, требования ФТ/НФТ/business, user stories, acceptance criteria, traceability, версии, экспертные/аналоговые/трёхточечные оценки, planning poker, ресурсы |
| F09 | Company | роли CEO/CTO/Head PM/Mentor/PO/Product Manager/SM/BA/SA/Tech Lead/BE/FE/QA/QA Lead/UX/DevOps/Customer/Stakeholder; роли по сценарию, персональные свойства, календарь и ставки |
| F10 | Simulation | ручные дни, общий ресурсный пул, автоматическое исполнение, seed, события, последствия, уведомления, сохранение после рестарта |
| F11 | Communications | Inbox, DM, групповые встречи, agenda, участники, реплики, протокол, решения, action items, дедлайны, встречи расходуют ёмкость |
| F12 | Metrics | velocity, burndown, burnup, CFD, lead/cycle time, throughput, WIP, blocked time, aging, план-факт, качество, ресурсы, scope changes |
| F13 | Risks | register, матрица 5×5, owner, trigger, probability/impact, mitigation, contingency, стратегии avoid/mitigate/transfer/accept, связь риска с проблемой |
| F14 | Budget | RUB, approved/planned/actual/forecast, ставки, расходы, переработка, variance, EVM при наличии baseline и денежной ценности работ |
| F15 | Quality | DoR/DoD, дефекты, quality gates, технический долг, release readiness, RCA, blameless postmortem, lessons learned, scope/time/cost/quality |
| F16 | Documents | версии, шаблоны Charter, plan, roadmap, stakeholder register, communication plan, RACI, status report, minutes, change request, release plan, closure, postmortem; виртуальные согласования |
| F17 | Internship | onboarding, рабочие поручения, 12 месяцев, постепенная сложность, наставник, независимое управление, сценарии SaaS/e-commerce/mobile/CRM/portal/integration/AI/legacy/проблемная команда/малый бюджет |
| F18 | Assessment | evidence-based рубрики, история решений, промежуточный и итоговый разбор, пробелы, интервью HR/методология/кейсы/техническое/коммуникация, отчёт с пометкой симуляции |
| F19 | Knowledge | локальный глоссарий всех терминов F05–F18, определения, примеры, ошибки, формулы, связанные термины, tooltip |
| F20 | Settings | тема, рабочий календарь, длительность дня, LLM timeout/model/лимиты, тест соединения, импорт сценариев, экспорт/backup, подтверждение удаления |

Agile — принципы, не обязательный workflow. Story Points не конвертируются в часы и не используются для оценки отдельных людей. Тестовое покрытие и дефекты виртуального продукта — симулированные показатели, не результаты выполнения реального кода. Все графики строятся по состоянию симуляции, без вымышленных демонстрационных данных в рабочих отчётах.

## Нефункциональные требования
Стек фиксирован, без авторизации и multi-user, без Docker; README-запуск ≤10 минут на подготовленной совместимой Astra Linux при доступных зависимостях. Offline работает всё ядро, кроме живых LLM-ответов. Секреты только серверные env, localhost, защита от CSRF/XSS/SQL injection, резервное копирование, миграции, тесты без ключа. Никаких обязательных платных сервисов. Сценарии и текст LLM не исполняются как код. Приложение не требует CI. Данные не теряются при перезапуске.

Подробные правила в docs/*.md. Сначала реализовать вертикальный срез, не создавать пустые разделы ради полноты меню.
