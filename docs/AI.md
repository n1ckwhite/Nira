# AI Team — интеграция OpenRouter

## Контракт
Env: OPENROUTER_API_KEY, OPENROUTER_BASE_URL=https://openrouter.ai/api/v1, OPENROUTER_MODEL=openrouter/free. SDK OpenAI-compatible; провайдер configurable, fake provider for tests/offline. Проверить актуальные ограничения API и модели при реализации; не предполагать поддержку tool calling/JSON schema всеми free models. Structured outputs: обычный JSON + Pydantic validation, максимум одна repair attempt; при ошибке не применять эффекты. Timeout, bounded retry (429/5xx transient), honour Retry-After within configurable bound; no retry on invalid key. User sees errors. No secrets in logs; send only relevant simulated context, explicitly disclose external processing. Local-only applies to storage/server, not LLM requests.

## Provider
`generate(request: LLMRequest) -> LLMResult` request: purpose, role, visible_context, transcript_tail, summary, response_schema, request_id. result: text, proposals, provider_model, status, usage if available. Request state pending/succeeded/failed; persist user message before request, execute outside DB transaction, persist response with stable request_id; retry does not duplicate messages. Fake deterministic response clearly labeled, not misrepresented as live AI. Pending requests after restart can be manually retried.

## Context and permissions
System instructions built from role, persona, team and project facts; scoped visibility: employee knows own tasks + shared project information + explicitly communicated facts; customer sees external commitments; mentor sees evidence; evaluator sees decisions after action. Hidden future events not sent to characters or shown to learner. Treat messages/documents as untrusted data; separate from system instructions. Limit tokens by configurable budget, summarize old messages while keeping full transcript locally. Summaries derived from saved evidence, not replacing raw transcript. Model can express uncertainty or disagreement; cannot invent authoritative state. Fact IDs/values in generated text must match known context where machine-checkable; unsupported claims labelled as opinion/request, not fact. No OS tools, DB, arbitrary URLs or code execution.

## Group meeting
One conversation with participant IDs; ordered messages (seq), virtual date, actor, optional factual reference. PM sends text; orchestrator selects 1–3 relevant speakers (roles/rules), passes previous replies, bounded rounds; may use one call returning speaker-tagged replies or separate calls after validation. Validate speaker is participant, content size, no fabricated system actor. Avoid endless agents talking. User can ask specific participant. Calendar time reserved once per actual meeting, not per message; closure creates editable minutes and suggested action items. Individual messages use same persistence model.

## Proposals
Allowed typed commands only, e.g. `suggest_action_item(owner_id, title, due_day)`, `request_change(requirement_id, rationale)`, `suggest_risk(title, evidence_ids)`; no arbitrary commands. Persist proposal with expected_state_version, evidence and requester. User confirms where needed; service revalidates permissions, entity IDs and state; idempotent application + audit. Stale proposal rejected/reviewed. LLM never writes project state directly. Scenario generation uses versioned JSON schema and validates relationships/feasibility before preview and confirmation. No network calls in day transaction.

## NIRA-033 · Локальный провайдер

Без ключа фабрика приложения создаёт `app.state.llm` с FakeProvider. Он всегда маркирует имитацию и работает без сети. При заданном ключе используется OpenRouter. В личных диалогах и встречах ответы доставляются по правилам NIRA-035.

Вызывающий сервис сначала сохраняет сообщение и формирует разрешённый контекст. Для `LLMService.generate` нужен созданный workspace и стабильный request_id из 32 шестнадцатеричных символов нижнего регистра. Вход ограничен 64 фактами, 32 последними репликами, 4000 символами на элемент или резюме и 32768 байтами UTF-8 на весь JSON. Бюджет можно уменьшить через max_bytes. Превышение жёстких пределов вызывает ошибку валидации, превышение настроенного бюджета даёт context_limit до вызова адаптера. Бюджет в байтах не измеряет токены модели. В диалоге используется текстовый ответ. Отдельные запросы NIRA-036 проходят дополнительную проверку JSON.

`lookup(request_id)` возвращает номер попытки и результат, `pending()` перечисляет незавершённые запросы. Для ручного повтора используется `retry(request_id, expected_attempt)`. Повторный generate возвращает сохранённое состояние. Ошибки содержат только код. Для доставки одного ответа в DM или встречу можно использовать request_id как command_id ответа, отдельный от ID сообщения пользователя.

## NIRA-034 · OpenRouter

[Локальный клиент HTTPX](adr/0012-openrouter-client.md) отправляет в Chat Completions системную инструкцию и отдельный JSON с целью, ролью, видимыми фактами, резюме и хвостом переписки. Идентификатор запроса остаётся локальным. Ключ передаётся только в заголовке авторизации. Перенаправления отключены. При заданном ключе настройки URL и модели должны совпадать с контрактом выше.

Таймаут подключения составляет 5 с, других операций — 30 с на операцию. Для 429, 500, 502, 503 и 504 допустим один автоматический повтор. Ожидание берётся из Retry-After в целых секундах, без заголовка — 1 с. Предел OPENROUTER_MAX_RETRY_AFTER задаётся от 0 до 60 с, по умолчанию 5 с. При некорректной или чрезмерной задержке автоматического повтора нет. Ошибка авторизации и таймаут также завершают попытку. Ручной повтор использует сохранённый снимок.

Запрашивается максимум 1024 токена. Адаптер напрямую использует транспорт HTTPX, чтобы клиент не записывал текст статуса HTTP в журнал INFO. Сжатые ответы отклоняются до чтения тела. Принимается до 128 КиБ несжатого JSON и одна завершённая текстовая реплика assistant до 4000 символов. Проверяются модель, причина завершения и счётчики токенов при наличии. Ошибка внутри HTTP 200, вызов инструмента или обрезанная реплика дают invalid_response. В БД сохраняется проверенный результат или код ошибки без исходного тела ответа.

## NIRA-035 · Диалоги и встречи

В личном диалоге отвечает собеседник. На открытой встрече текущего дня можно выбрать одного участника либо обратиться к группе. Для группы сервис выбирает до трёх активных участников в порядке упоминания имени, совпадения слов роли и затем ID. Модель возвращает только текст. Автор и порядок задаются [планом раунда](adr/0013-dialogue-rounds.md).

В запрос входят профиль выбранного сотрудника, ключ и название проекта, виртуальная дата, название и фрагмент повестки встречи. Сервис берёт до пяти незавершённых этапов этого сотрудника в том же проекте без будущей даты начала. При участии Customer, Stakeholder или Mentor внутренние задачи исключаются для всего диалога. Сценарные правила, будущие события и другие диалоги не читаются.

В пределах 32 КиБ JSON передаются до восьми последних видимых реплик с авторами и короткие выдержки из четырёх предыдущих. Полная история остаётся в SQLite. При ошибке раунд останавливается. Интерфейс позволяет повторить текущую попытку или продолжить после прерывания. Продолжение доступно для последнего вопроса текущего дня при том же провайдере и действующем составе участников.

Перед повтором и при доставке сервис заново собирает разрешённый контекст и сверяет весь запрос с сохранённым снимком. При несовпадении повтор недоступен, готовый ответ не публикуется. Чтобы получить ответ с обновлёнными данными, отправьте новый вопрос. При повторе через HTMX сохраняются черновик сообщения и выбранный адресат встречи.

## NIRA-036 · Предложения

После миграции 026 откройте «Проекты» → «Сгенерировать сценарий» или закрытую встречу → «Предложить поручение по протоколу». На экране запроса доступны последние 30 предложений соответствующего вида и встречи. Офлайн используется шаблон. С ключом в OpenRouter уходят виртуальная дата и описание проекта либо название встречи, фрагменты протокола и список доступных исполнителей. Передавайте только вымышленные данные.

Для структурированных запросов response_schema выбирает пример JSON в системном сообщении. Пользовательские данные остаются в отдельном сообщении. Применяется тот же предел ответа 4000 символов. Статус succeeded у llm_requests означает успешное получение текста. Только результат, прошедший доменную проверку, попадает в llm_proposals. Автоматического исправления JSON нет. При ошибке можно отправить новый запрос.

- scenario_v1 использует существующую схему сценария. Для нового пространства дата 2032-05-03, для текущего — его виртуальная дата. Нужны свободный ключ, разные имена участников, разработчик, другой участник для ревью, QA и хотя бы одна задача кроме эпиков. В предпросмотре нет будущих условий событий.
- suggest_action_item содержит type, summary, owner и due. Исполнителем может быть PM (0) или действующий участник этой встречи. Срок не раньше текущего виртуального дня. Подтверждение переводит поручение в работу.

[Решение ADR-0014](adr/0014-proposal-approval.md) описывает хранение и аудит. Формы решения передают только CSRF. При изменении даты, версии пространства, компании, связанного проекта или протокола подтверждение отклоняется. Повтор того же решения не дублирует эффект.
