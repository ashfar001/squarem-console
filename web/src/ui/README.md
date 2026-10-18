# ui components (03/02)

Import from `../ui` (barrel). Tokens only; styles in `src/styles/*.css`. Layout helpers: `.stack`, `.cluster`, `.stats`, `.filters` (+`.field.grow`, `.filters-end`), `.add-grid`, `.form-grid`, `.two-col`, `.inline-form`, `.auth-page/.auth-card/.auth-brand/.auth-foot`, `.code` (project code link), `.strong`, `.muted`, `.num`.

- `Button` variant primary|secondary|ghost|danger, size sm|md, loading, icon, block, dangerText, + button attrs. Children = label.
- `Input`, `Textarea` `invalid` + native attrs. `Select` `invalid`, `compact`, `wrapperClassName`, `<option>` children.
- `Field` label (always visible), hint, error, `required` (visible `*` marker + native `required` on the control), one control child (Input/Select/Textarea; gets aria-describedby/invalid/required).
- `Card` pad, flush, as. `CardHeader` title, actions, pad, as. `CardFooter` (inside a padded Card).
- `PageHeader` title, subtitle, actions. `Breadcrumbs` items `{label,to?}[]`.
- `Table<T>` caption, captionHidden, columns `{key,header,num?,actions?,mono?,cell?(row,i,x)}[]`, rows (null/undefined = loading), rowKey, loading, skeletonRows, empty `{icon,title,description,action}`, footerRow `{cells}`, rowClassName, bare, nested, onRowClick(row) (pointer shortcut; clicks on links/buttons/inputs inside the row are ignored, so keep a real link in a cell), expand `{render(row)}` (expandable rows: spread `x.toggleProps` on a `<button>` in a cell; it sets aria-expanded/aria-controls; see Files). Wrap many-column tables as is: the card scrolls horizontally.
- `Pill` tone ok|warn|danger|neutral|info|void, dot (default true), dashed (break style). `info` is an outlined ink pill (no blue); `void` is dashed and struck through. Invoice statuses: draft=neutral, sent=info, partial=warn, overdue=danger, paid=ok, void=void.
- `Tabs` tabs `{id,label,disabled}[]`, value, onChange, idPrefix, label. `TabPanel` idPrefix, id, value.
- `Modal` open, onClose, title, footer, size sm|md, initialFocus. `ConfirmDialog` open, title, message, confirmLabel, cancelLabel, danger, busy, onConfirm, onCancel.
- `useToast()` -> `{show(msg,tone), success, error, info}`; provider is mounted in main.tsx.
- `EmptyState` icon, title, children, action. `Skeleton` width, height sm|lg|block, lines.
- `Stat` label, value, trend, tone ok|warn|danger (wrap in `<div className="stats">`).
- `BarChart` series `{name,tone:'accent'|'warn'|'muted'}[] (accent = ink, muted = grey `--chart-2`)`, data `{label,values:number[]}[]`, unit, decimals, title, height, formatValue(v) (axis ticks, value labels and titles; e.g. `formatPaiseCompact` from `lib/money.ts` with paise values → `₹1.25L`).
- `ErrorBanner` title, message, onRetry, tone danger|warn|info, action (extra node after the text, e.g. an "Open Cost rates" Button).
- `Meter` used, total, label, big, showPill, ink, hideNum (budget meter; "over budget" Pill at >= 100 %; `ink` = plain grey share bar).
- `Logo` variant full|mark, size (full: md 88 / lg 160 / xl 220 px; mark: sm 24 / md 28 / md 40). Two images swapped by `--show-l`/`--show-d`; alt `SQUAREM`. Assets in `public/brand/`.
- `Money` paise, sign (tabular, Indian format, colour by sign). `Kpi` label, value, sub, tone ok|danger inside `KpiStrip` cols 6|4. Helpers in `src/lib/money.ts`: `formatPaise`, `parseRupees`, `sumPaise`.
- Palette is SQUAREM ink/paper (M1): `--accent` ink #0a0a0a / paper #fafafa, `--accent-soft` = `--surface-2`, new `--chart-2` grey, `--show-l/--show-d` logo toggles. Status colours only for status and money signs.
- `Segmented` options, value, onChange, label, small. `Icon` name (see `iconNames`), size xs|lg.
- `useTheme()` -> `{theme, setTheme}`; `ThemeProvider` is mounted in main.tsx.
- Pill mapping (F6): live active=ok, idle=warn, offline=neutral, on break=`<Pill tone="info" dashed>`; device approved=ok, pending=warn, blocked=danger.
