# UX/UI

Desktop-first, Jira-inspired, собственный бренд. Слева глобальная и проектная навигация, сверху поиск/контекст/дата/уведомления/«Следующий рабочий день», центральная рабочая область, drawer для issue. Русский интерфейс, английские термины; компактные таблицы, клавиатурное управление, видимый focus, контраст, labels. CSS variables для light/dark, без обязательных внешних шрифтов/иконок/CDN. Не копировать бренд Atlassian. Mobile fallback: горизонтальный board scroll, collapsible nav.

## Экраны и действия
- Home: активные проекты, поручения, просрочки, блокеры, встречи, capacity, inbox, deadlines. No fabricated numbers.
- Projects: list/create (manual/template/AI preview), project summary, switch, archive.
- Backlog: rank, epic filter, sprint assignment, inline estimate, create/edit, refinement; Board: DnD + доступная кнопка смены статуса, WIP feedback; issue drawer: details, comments, history, dependencies, blockers, AC.
- Planning: sprint start/close/goal, WBS tree, requirements/version, milestone/Gantt/CPM.
- Team: employees, calendar, allocation, workload, profiles; risk table/matrix; budget plan/fact; quality/release; docs.
- Communications: inbox, direct thread, meeting list, calendar, participant roster, agenda, ordered chat, action item review, close and minutes. Pending/failed AI visible, retry available. No fake messages.
- Reports: filter by project/sprint/range; charts + table + formula tooltip, empty state.
- Internship: onboarding, workday, manager requests, monthly progress and feedback; Middle no unsolicited solution hints; assessment/interview separate from work.
- Settings: theme, calendar, model, connection test (explicit), backup/import/export, destructive confirmation.

## HTMX contracts
Full pages GET; partial GET routes or HX-Request negotiated response with Vary header; POST forms for mutations, server-generated CSRF tokens, redirect or fragment response. Preserve filters on partial refresh. DnD sends target state/rank and expected version; on reject restore DOM from server and show reason. No client-only mutation. Use event delegation/htmx lifecycle to avoid duplicate listeners after swaps. Load scripts locally. Render untrusted text escaped; Markdown sanitized. Loading/error/empty states per screen. Hide unfinished navigation or mark disabled honestly.
