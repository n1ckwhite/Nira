# Метрики и планирование

Все показатели имеют unit, period, scope, definition_version, source. Null/«недостаточно данных», а не ноль, если измерение неприменимо. История as-of дня учитывает изменения scope, SP, статусов, mapping workflow. Графики с пустым состоянием, не случайными значениями.

| Показатель | Контракт v1 |
|---|---|
| Velocity | SP уникальных оценённых deliverable items, впервые принятых по DoD в спринте и оставшихся Done на момент закрытия; фиксировать credit при закрытии; reopened after close — отдельный rework, без повторного credit. Не суммировать parent и children одновременно. |
| Burndown | на каждый день сумма SP незавершённых items в scope на тот день; baseline ideal отдельно, scope change видим; единица SP либо count, не смешивать. |
| Burnup | completed SP и total scope SP as-of дня; reopens отражаются в актуальном completed; не переписывать прошлое. |
| CFD | количество issues по semantic status на закрытие каждого дня, одинаковый scope/filter; cancelled отображается отдельно или явно исключается; sum buckets = scope count. |
| Lead time | регистрация до принятия Done (proxy поставки, явно подписать; actual release отдельно), календарные дни; same-day = 0. |
| Cycle time | первый In Progress до последнего принятия Done; includes waiting/blockers; completed cohort, reopens пересчитываются на выбранную as-of дату. |
| Throughput | число уникальных принятых deliverables за период; отдельно rework; count, не SP. |
| WIP | started but not accepted, включая review/QA/blocked; backlog/To Do excluded. |
| Blocked time | объединение интервалов блокировок, без двойного подсчёта перекрытий. |
| Aging WIP | дата отчёта минус first start для незавершённых работ. |
| Utilization | logged minutes / available minutes, denominator >0; overtime отдельно. |
| Risk score | probability (1..5) × impact (1..5), ordinal ranking, не денежное ожидание. |
| Cost | work logs × rate с фиксированным правилом округления + expenses; integer kopecks, без двойного учёта. |
| Budget variance | approved budget minus actual (remaining); planned-to-date minus actual (cost deviation), отдельные labels. |
| EVM | PV baseline value planned by date, EV earned baseline value under explicit completion policy, AC actual; CV=EV−AC, SV=EV−PV, CPI=EV/AC, SPI=EV/PV, EAC=BAC/CPI при допущении продолжения эффективности; undefined zero denominator. No SP-to-money conversion. |

## CPM
Finish-to-Start lag ≥0 в v1; DAG, Kahn topological sort, ES=max(EF predecessors + lag), EF=ES+duration, terminal horizon=max(EF), backward LF=min(LS successors−lag) or horizon, LS=LF−duration, float=LS−ES. Critical nodes float=0, critical edges also tight; multiple paths possible. Durations nonnegative working-day units, milestones zero. Reject cycles and dangling refs. Resource-constrained schedule отдельный от CPM. WBS aggregates leaf packages only, explicit links prevent duplication. Gantt shows planned/actual/baseline dates and critical edges.

## Test fixture
A=2 days, B=3 after A, C=1 after A, D=2 after B,C. Horizon=7, critical A-B-D, C float=2. Sprint baseline 8 SP (3+5), after completion 3 remaining 5; add 2 SP => remaining 7 and scope 10; close with 3+5 Done => velocity 8. Reopening historical item must not mutate closed sprint credit. CFD bucket counts sum to total as-of. Test zero denominators and missing dates.

### Зачёт спринта v1 (NIRA-016)

В Scrum и Scrumban плановые даты задаются по виртуальному календарю. Старт возможен в пределах этих дат. Фактические границы задают события старта и закрытия. В один день порядок задаёт ID события. Базовый объём — сумма известных SP участников при старте, текущий объём учитывает добавления, исключения и переоценки. Если нет оценок, показываем прочерк. Эпики не включаются в спринт.

После настройки DoD переход в Done требует подтверждения действующей версии правил. До настройки действует базовое правило перехода из QA в Done. Зачёт получает оценённая задача без дочерних задач, если её первый переход в Done произошёл после старта и последнего включения в состав и она всё ещё в Done при закрытии. Берём SP на закрытие из sprint_snapshots. Повторное открытие и переоценка не меняют снимок. Незавершённые задачи освобождаются для планирования из бэклога без изменения статуса. Done и отменённые сохраняются в снимке без переноса.

### Scrum и Planning Poker (NIRA-017)

Product Goal хранится отдельно от цели проекта. DoR — дополнительная практика. Если она задана, готовность подтверждают при включении задачи в спринт. Правила меняются только для последующих действий. При закрытии в Increment попадают оставшиеся Done задачи с приёмкой после старта и последнего включения, в том числе без оценки и после доработки. Снимок хранит название на момент закрытия и ссылку на последнюю приёмку с действовавшей DoD. Для спринтов, закрытых до миграции 010, эти данные не восстанавливаются задним числом.

Для Planning Poker 2–12 участников по очереди вводят карты на одном устройстве. После раскрытия Developers могут повторить раунд или согласовать SP вручную. Изменение версии задачи аннулирует незавершённое голосование. Согласование меняет только SP и при необходимости фиксирует переоценку в истории спринта. Плановое время задаётся отдельно в бэклоге.

## Pull в Kanban и Scrumban

Из To Do в In Progress берут первую незаблокированную задачу проекта. Сначала идут Expedite, далее Standard (по умолчанию), Fixed Date и Intangible общей очередью. Внутри каждой из двух групп порядок задаёт позиция в проекте. Срок и приоритет сами по себе порядок не меняют. Класс меняется в деталях задачи с записью в историю.

Спринт не требуется. Фильтры не меняют очередь и WIP. Лимит целевой колонки действует и для Expedite, и при возврате на доработку. Заблокированная активная задача занимает место до выхода из колонки.

## Фазы Waterfall и Hybrid

Каждая фаза завершается одной вехой. Сроки соседних вех могут совпадать. Утверждение фиксирует порядок фаз, вехи, исходные сроки и критерии приёмки. Текущий план учитывает только одобренные переносы. При рассмотрении заявки срок повторно проверяется по соседним вехам и виртуальной дате.

Для перехода к следующей фазе пользователь подтверждает выполнение критерия текстом. Открытая заявка по этой фазе блокирует приёмку. Фактическая дата вехи равна виртуальной дате приёмки, в том числе при досрочном завершении. Спринт не требуется.

## WBS и трудозатраты v1

Текущий план проекта на виртуальную дату. Источник — дерево wbs_nodes и последняя оценка каждого конечного пакета по event_id в wbs_estimates. Событие хранит исходные данные и виртуальную дату. Оценки в целых минутах труда, без пересчёта SP или календарной длительности.

- Экспертная оценка задаётся в минутах.
- Оценка по аналогу = фактические минуты указанной работы × относительный объём в процентах / 100. Например, 51 мин × 150% даёт 77 мин.
- PERT = (оптимистичная + 4 × наиболее вероятная + пессимистичная) / 6. Входы неотрицательны и не убывают. Оба расчёта округляются до ближайшей минуты, половина вверх.
- Итог — сумма по листьям. При неполном покрытии показаны известная часть и число листьев без оценки. Ноль является явной оценкой. Если после переноса детей пакет снова стал листом, учитывается его последняя собственная оценка.
- Корень проекта подразумевается. Нумерация отражает текущую иерархию. Задача связывается максимум с одним пакетом проекта, её часы повторно не прибавляются. Перемещения в WBS не меняют иерархию задач.
