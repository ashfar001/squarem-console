# ui components (03/02)

Import from `../ui` (barrel). Tokens only; styles in `src/styles/*.css`. Layout helpers: `.stack`, `.cluster`, `.stats`, `.filters` (+`.field.grow`, `.filters-end`), `.add-grid`, `.form-grid`, `.two-col`, `.inline-form`, `.auth-page/.auth-card/.auth-brand/.auth-foot`, `.code` (project code link), `.strong`, `.muted`, `.num`.

- `Button` variant primary|secondary|ghost|danger, size sm|md, loading, icon, block, dangerText, + button attrs. Children = label.
- `Input`, `Textarea` `invalid` + native attrs. `Select` `invalid`, `compact`, `wrapperClassName`, `<option>` children.
- `Field` label (always visible), hint, error, `required` (visible `*` marker + native `required` on the control), one control child (Input/Select/Textarea; gets aria-describedby/invalid/required).
- `Card` pad, flush, as. `CardHeader` title, actions, pad, as. `CardFooter` (inside a padded Card).
- `PageHeader` title, subtitle, actions. `Breadcrumbs` items `{label,to?}[]`.
- `Table<T>` caption, captionHidden, columns `{key,header,num?,actions?,mono?,cell?(row,i,x)}[]`, rows (null/undefined = loading), rowKey, loading, skeletonRows, empty `{icon,title,description,action}`, footerRow `{cells}`, rowClassName, bare, nested, expand `{render(row)}` (expandable rows: spread `x.toggleProps` on a `<button>` in a cell; it sets aria-expanded/aria-controls; see Files). Wrap many-column tables as is: the card scrolls horizontally.
- `Pill` tone ok|warn|danger|neutral|info, dot (default true), dashed (break style).
- `Tabs` tabs `{id,label,disabled}[]`, value, onChange, idPrefix, label. `TabPanel` idPrefix, id, value.
- `Modal` open, onClose, title, footer, size sm|md, initialFocus. `ConfirmDialog` open, title, message, confirmLabel, cancelLabel, danger, busy, onConfirm, onCancel.
- `useToast()` -> `{show(msg,tone), success, error, info}`; provider is mounted in main.tsx.
- `EmptyState` icon, title, children, action. `Skeleton` width, height sm|lg|block, lines.
- `Stat` label, value, trend, tone ok|warn|danger (wrap in `<div className="stats">`).
- `BarChart` series `{name,tone:'accent'|'warn'}[]`, data `{label,values:number[]}[]`, unit, decimals, title, height.
- `ErrorBanner` title, message, onRetry, tone danger|warn|info.
- `Meter` used, total, label, big, showPill (budget meter; "over budget" Pill at >= 100 %).
- `Segmented` options, value, onChange, label, small. `Icon` name (see `iconNames`), size xs|lg.
- `useTheme()` -> `{theme, setTheme}`; `ThemeProvider` is mounted in main.tsx.
- Pill mapping (F6): live active=ok, idle=warn, offline=neutral, on break=`<Pill tone="info" dashed>`; device approved=ok, pending=warn, blocked=danger.
