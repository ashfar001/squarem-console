# 03/02 — Design system foundation and app shell

Plan folder: [`00-README.md`](00-README.md) · Model: Sonnet · Prerequisites: 03/01 approved by the user · Parallel with: none

## Decisions you need
F2, F3, F4, F5, F7, F8, F9, F11 (design review answers; overrides F3/F4/F5 where they differ) — run `grep -E '^\| (F2|F3|F4|F5|F7|F8|F9|F11) ' 00-README.md`. The approved visual is `design/reference.html`; open it and match its tokens, components and shell.

## Read first
`docs/plans/03-web-redesign/design/reference.html` (tokens + component sheet), `web/src/App.tsx` (Shell, nav built from `routes`), `web/src/routes.ts`, `web/src/auth.tsx` (`useAuth`: user, logout), `web/src/index.css`.

## Scope (files you own)
`web/src/styles/**` (new), `web/src/ui/**` (new), `web/src/index.css`, `web/src/App.tsx`, `web/src/main.tsx`, `web/src/routes.ts` (nav metadata only: add optional `icon` and `group: 'Monitor'|'Work'|'Admin'` per route; do not change paths, elements or `adminOnly`).

## Tasks
1. `styles/tokens.css` (values copied from the approved reference), `styles/base.css` (reset, typography, focus ring, reduced-motion), imported from `main.tsx`. Replace `index.css` content so only legacy classes still used by un-migrated pages remain, in a clearly marked `/* legacy: removed by 03/05 */` block, so pages 03/03 and 03/04 keep rendering until they migrate.
2. Components per F4 in `web/src/ui/*.tsx` plus `icons.tsx` (F7) and `index.ts` barrel. Table: `columns` + `rows` API or composable `Table.Head/Row/Cell`, your choice, but document it with a usage comment at the top of the file. `useToast` provider mounted in `main.tsx`. Modal and ConfirmDialog trap focus, close on Esc, restore focus.
3. `ThemeProvider` / `useTheme` (system / light / dark): sets `data-theme` on `<html>` only for explicit light/dark, persists to `localStorage` in try/catch.
4. Shell in `App.tsx` per F5: grouped sidebar from `routes` (using `group`/`icon`), collapse (remembered, try/catch), phone top bar + drawer at ≤ 760 px, user menu (name, role Pill, theme toggle, Sign out via existing `logout`). Keep the existing auth redirect and adminOnly behaviour exactly.
5. Add a dev-only route is NOT allowed; instead verify components through the pages in later slices. Provide `web/src/ui/README.md` (≤ 60 lines) listing each component's props for slice workers.

## Done when
`cd web && npm run build` passes; every existing route still renders (legacy styles intact) under the new shell; no change outside Scope. Append `## Result` including the exact exported API of each component.

## Result

Status: done. `cd web && npm run build` passes (tsc -b + vite build, 51 modules). Smoke-checked on port 8010 with a throwaway mock API: shell renders at 1280 px (grouped sidebar, Alerts count badge, collapse to 64 px, user menu with theme toggle persisted to localStorage) and at phone width (top bar + drawer); legacy Alerts table still renders.

Files: `web/src/styles/{tokens,base,components,shell,layout}.css`, `web/src/ui/*` (components, `icons.tsx`, `theme.tsx`, `cx.ts`, `index.ts`, `README.md`), `web/src/index.css` (legacy block only), `web/src/App.tsx`, `web/src/main.tsx`, `web/src/routes.ts` (icon/group added; Work order is now Projects, Files, Daily reports, Sessions; dashboard has no group so it is not in the sidebar, F11c).

Tokens: F3 + `--border-soft`, `--danger-text` (#fff / `--bg` dark, F11d), `--chart-warn` (#b86e00 / #efb456, F11f). Providers `ThemeProvider`, `ToastProvider` wrap the app in `main.tsx`. Legacy rules for `.card .pill .empty` use `:not(.ui)` so ui components (which emit class `ui`) are unaffected.

Exported API (all from `web/src/ui/index.ts`; props documented in `web/src/ui/README.md`):
- `Button({variant:'primary'|'secondary'|'ghost'|'danger', size:'sm'|'md', loading, icon:IconName, block, dangerText, ...button attrs})`
- `Input({invalid,...})`, `Textarea({invalid,...})`, `Select({invalid, compact, wrapperClassName,...})`
- `Field({label, hint?, error?, className?, children: one control})`
- `Card({pad, flush, as})`, `CardHeader({title, actions, pad, as})`, `CardFooter`
- `PageHeader({title, subtitle?, actions?})`, `Breadcrumbs({items:{label,to?}[]})`
- `Table<T>({caption, captionHidden, columns:Column<T>[{key,header,num,actions,mono,className,cell}], rows, rowKey, loading, skeletonRows, empty:{icon,title,description,action}, footerRow:{cells}, rowClassName, bare})`
- `Pill({tone:'ok'|'warn'|'danger'|'neutral'|'info', dot, dashed, className})`
- `Tabs({tabs:{id,label,disabled}[], value, onChange, idPrefix, label})`, `TabPanel({idPrefix,id,value})`
- `Modal({open,onClose,title,footer,size,initialFocus})`, `ConfirmDialog({open,title,message,confirmLabel,cancelLabel,danger,busy,onConfirm,onCancel})`
- `ToastProvider`, `useToast(): {show(msg,tone), success, error, info}`
- `EmptyState({icon,title,children,action})`, `Skeleton({width,height:'sm'|'lg'|'block',lines})`
- `Stat({label,value,trend,tone})`
- `BarChart({series:{name,tone:'accent'|'warn'}[], data:{label,values:number[]}[], unit, decimals=1, title, height})` (F11b)
- `ErrorBanner({title,message,onRetry,tone})`, `Meter({used,total,label,big,showPill})`, `Segmented({options,value,onChange,label,small})`
- `Icon({name,size:'xs'|'lg'})`, `iconNames`, `ThemeProvider`, `useTheme(): {theme:'system'|'light'|'dark', setTheme}`
