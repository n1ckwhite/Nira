# UX/UI — NIRA Design System v1.0 (approved)

Desktop-first; Jira functionality + Linear visual restraint; own NIRA brand. Fixed visual baseline, not a request for new design exploration. Russian UI, established English PM terms. Do not copy Atlassian/Linear logos or proprietary assets. No external fonts/CDN/UI frameworks. Implement only screens required by current task; no fake data or dead controls. Read only the relevant section of this file.

## 1. Tokens — exact CSS baseline
Create these files when implementing Foundation (not in the documentation kit): app/static/css/tokens.css, base.css, components.css. Import in that order. Use variables rather than per-screen hex values. Default Light, optional Dark via data-theme on root; persist preference locally, no change to domain state. Same component structure in both themes.

```css
:root {
  color-scheme: light;
  --bg: #F7F8FA;
  --surface: #FFFFFF;
  --hover: #F1F3F6;
  --border: #E2E5EA;
  --text: #20242C;
  --text-secondary: #565D6B;
  --text-muted: #687386;
  --primary: #4F46E5;
  --primary-hover: #4338CA;
  --on-primary: #FFFFFF;
  --selected: #EEF2FF;
  --accent-text: #4F46E5;
  --focus: #4F46E5;
  --control-border: #8A94A5;
  --neutral: #475569;
  --info: #1D4ED8;
  --review: #6D28D9;
  --warning: #92400E;
  --success: #166534;
  --danger: #B91C1C;
  --neutral-bg: #F1F5F9;
  --info-bg: #DBEAFE;
  --review-bg: #EDE9FE;
  --warning-bg: #FEF3C7;
  --success-bg: #DCFCE7;
  --danger-bg: #FEE2E2;
  --font: system-ui, Arial, sans-serif;
  --text-base: 14px;
  --text-small: 12px;
  --title: 24px;
  --section-title: 16px;
  --sidebar: 232px;
  --topbar: 48px;
  --drawer: 440px;
  --column: 280px;
  --row: 40px;
  --control: 32px;
  --radius-control: 6px;
  --radius-card: 8px;
  --border-width: 1px;
  --s1: 4px; --s2: 8px; --s3: 12px;
  --s4: 16px; --s6: 24px; --s8: 32px;
  --icon: 16px; --icon-lg: 20px;
  --transition: 150ms;
}
[data-theme="dark"] {
  color-scheme: dark;
  --bg: #101114;
  --surface: #17181C;
  --hover: #1E2025;
  --border: #2B2D34;
  --text: #F1F2F4;
  --text-secondary: #B0B5C0;
  --text-muted: #969DAA;
  --primary: #4F46E5;
  --primary-hover: #4338CA;
  --selected: #252747;
  --accent-text: #A5B4FC;
  --focus: #A5B4FC;
  --control-border: #707786;
  --neutral: #CBD5E1;
  --info: #93C5FD;
  --review: #C4B5FD;
  --warning: #FCD34D;
  --success: #86EFAC;
  --danger: #FCA5A5;
  --neutral-bg: #26303D;
  --info-bg: #172D4D;
  --review-bg: #30234D;
  --warning-bg: #3D2D13;
  --success-bg: #183527;
  --danger-bg: #422226;
}
```

Use 14px/1.5 body, 12px/1.4 metadata, 24px/600 page title, 16px/600 section title. Cards: 12px internal padding, 8px gap; main page padding 24px; toolbar gap 8px; board column gap 12px. Keep spacing on token scale. No gradients, glass, oversized shadows, decorative hero panels, oversized headings or pills everywhere. Use local inline SVG 16/20px icons when needed, consistent outline style; meaningful labels, no icon package required. Simple NIRA text wordmark with optional indigo square and N mark.

Status marker palette (small dots/icons, not body text): neutral #64748B = Backlog/To Do, info #2563EB = In Progress, review #7C3AED = Code Review, warning #D97706 = QA/At Risk, success #16A34A = Done/Completed, danger #DC2626 = Blocked/Overdue. Use semantic text/background variables above for legible badges. Blocked is independent of workflow state; display both if present. Do not merge Code Review and QA in actual workflow. Always include a label/icon, not color alone.

## 2. Shared shell — canonical layout
```text
+-----------232px-----------+---------------------- remaining width -------------------+
| NIRA / Workspace switch   | Breadcrumb / Search       Virtual date / Inbox / Next day |
| Workspace navigation      +----------------------------------------------------------+
| Home / My Work / Inbox    | Page title + primary action                              |
| Projects / Team / Calendar| Context tabs + compact filter bar                        |
| Meetings                  +----------------------------------------------------------+
| Project navigation        |                                                          |
| Overview / Backlog / Board| Scrollable content (table / board / dashboard / split)    |
| Planning / Reports / Risks|                              Optional issue drawer 440px |
| Documents                 |                                                          |
| Internship / Knowledge    |                                                          |
| Settings / Theme          |                                                          |
+---------------------------+----------------------------------------------------------+
```
Topbar 48px; sidebar 232px, independent scroll if necessary; content min-width:0 and flex:1. Sidebar sections have small muted labels and 32px items; selected row uses --selected and --accent-text, not saturated fill. Toolbar: breadcrumb, search, virtual day/date, notifications and one primary Next day action once simulation exists. Page header title/context + one primary task action (e.g. Create issue), then tabs/filters. Keep global and project nav grouped; hide or clearly disable unimplemented sections. Drawer on right, width 440px max 100vw, scrollable content, title/key/status, editable details, history/comments/dependencies/AC; preserve board selection and filters. Close via button/Escape, restore focus. If modal, trap focus appropriately.

Board columns 280px fixed basis, horizontal scroll; neutral lane background (--hover), heading with colored marker + status + count/WIP. White/dark surface cards with 1px border, key/type, title (wrap), priority, SP/estimate, assignee avatar/initials. No colored whole-card surfaces. Column order and transitions from actual workflow (Backlog, To Do, In Progress, Code Review, QA, Done plus supported variants); accessible change-status action in addition to drag/drop. Counts derived from data.

Responsive: at <=1024px allow collapsible sidebar; at <=768px hide sidebar by default behind labelled toggle, content padding 16px, drawer full width if open, tables/board horizontal scroll rather than compressing essential data. No separate mobile redesign.

## 3. Reusable components — implement as required
- Button: height 32px, padding 0 12px, radius 6px; primary --primary/--on-primary, hover --primary-hover; secondary surface/border/text; ghost hover --hover; destructive --danger with explicit confirmation; disabled distinct and not misleading.
- Input/select: min-height 32px, 8–12px horizontal padding, radius 6px, --control-border when boundary is needed, real label, hint/error text; textarea naturally taller. No placeholder-only labels.
- Table: full width, 40px minimum row height, 12px cell padding horizontal, muted 12px headers, 1px dividers, hover --hover, selected --selected; long text wrap or accessible truncation; horizontal overflow for dense tables.
- Card: radius 8px, border --border, surface --surface, padding 12px, no heavy shadow. Metrics cards only real values; missing values use em dash/empty state.
- Tabs: horizontal, 2px active underline --accent-text, selected text, inactive --text-secondary; links/ARIA according to actual navigation.
- Status badge: 12px text with semantic foreground/background; text label, compact padding 4px 8px, radius 4px; priority uses arrow + text.
- Avatar: 24px initials, 32px in team rows; stable local colors; no external avatar service.
- Feedback: concise loading indicator, real empty state + relevant action, inline field errors and visible conflict message, no fabricated success. Focus-visible 2px --focus with 2px offset; preserve keyboard access. Respect prefers-reduced-motion. Verify readable text and control contrast in both themes, including semantic badges, before claiming UI acceptance.

## 4. Five reusable page patterns
| Pattern | Pages | Layout |
|---|---|---|
| Dashboard | Home, Internship | Compact KPI summary row if meaningful, main work list and secondary deadlines/notifications panel; no invented metrics |
| Data table | Projects, Backlog, Team, Risks, Documents | Title/action, filter row, table/list, optional detail drawer |
| Kanban | Board | Project/sprint header, filter row, horizontally scrolling workflow columns, issue drawer |
| Split view | Inbox, Meetings, Knowledge | 280px list panel + flexible detail/chat/article, message composer at bottom for chat |
| Analytics | Reports, Budget, Planning | Filters + actual chart/table, formula/legend; Gantt/WBS where appropriate; empty state if no baseline/data |

Use these patterns rather than custom layouts for every page. Shared Jinja layout and components/partials; no speculative full component library. Add page-specific CSS only when common styles are insufficient. CSS tokens are the source of truth; do not generate palettes, run design research, select another UI framework or install packages for aesthetic reasons. A concrete usability/accessibility defect may justify a scoped correction with evidence; do not silently change approved design.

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
