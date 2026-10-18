# 03/01 — Design reference in the side canvas

Plan folder: [`00-README.md`](00-README.md) · Model: Opus · Prerequisites: none (ends with user approval) · Parallel with: none

## Decisions you need
F1 (deliverable), F3 (tokens), F4 (components), F5 (shell), F6 (status mapping, chart), F7 (icons/fonts), F8 (a11y) — run `grep -E '^\| (F1|F3|F4|F5|F6|F7|F8) ' 00-README.md`.

## Read first
`web/src/routes.ts` (page list, adminOnly), `web/src/index.css` (current look), `web/src/pages/{Login,Live,Hours,Projects,ProjectDetail,Files}.tsx` (what each screen contains: columns, filters, forms, actions), `web/src/App.tsx` (shell).

## Scope (files you own)
`docs/plans/03-web-redesign/design/**` (create `reference.html`).

## Tasks
1. **One self-contained HTML file** `design/reference.html`: inline CSS and inline SVG only, no external scripts, fonts or images. Colours defined as CSS variables on `:root` with the F3 names, dark values under `@media (prefers-color-scheme: dark)` guarded by `:root:not([data-theme="light"])` and under `:root[data-theme="dark"]`; give `body` an explicit background. Include a working theme toggle (system / light / dark) in the page header.
2. **Direction.** Pick a distinct, restrained visual identity for an engineering-consultancy operations console (calm neutral surfaces, one confident accent, tight data-dense tables, system font stack). State the choice in a short "Design notes" section at the top (palette roles, type scale, spacing, radius).
3. **Sections, in order:** Design notes → Tokens (swatches for every colour role in both themes, type scale, spacing, radii, shadows) → Component sheet (every F4 component in default / hover / focus / disabled / loading / error where applicable; Pill tones; BarChart) → Screens.
4. **Screens**, each shown at desktop 1280 px and phone 390 px frames (use fixed-width framed containers on the page; show the sidebar expanded and collapsed on desktop and the drawer open on phone for one screen): Login, Live board (with active / idle / offline rows and an on-break badge), Hours (filters, bar chart, table, CSV button), Projects list, Project detail (settings form, tasks, team), Files (project picker, versions expanded). Use realistic demo data (P-001 Demo Villa, Demo Worker, hours like 7:42), never lorem ipsum.
5. **Use the real navigation** from F5 (Monitor / Work / Admin groups) and the real columns of the existing pages; do not invent features.
6. Check contrast of text and pills in both themes against WCAG AA before finishing (compute ratios in a throwaway script and list them in the Design notes).
7. Open the file in the built-in browser (`file://` or a local static server on port 8010 started and stopped by you) and screenshot desktop and 390 px, light and dark, to confirm nothing overflows or is unreadable; fix and recheck.

## Done when
`reference.html` exists, is under 400 KB, has no `http(s)://` resource references, and renders correctly in both themes. Do not publish it; the orchestrator does. Append `## Result` listing the palette and any open design questions.

## Result
`design/reference.html` is a single self-contained file of 152 KB with inline CSS, inline SVG and one small inline script (theme toggle and frame fitting). It has no `http(s)://` references and no external fonts or scripts. The page has a sticky header with a System / Light / Dark toggle. The toggle is saved to `localStorage` inside try/catch. The sections are: Design notes → Tokens (both themes side by side, type, spacing, radii, shadows, computed contrast table) → Component sheet (every F4 component with its states, plus the shell pieces and 26 icons) → Screens. Each screen has a 1280 px desktop frame and a 390 px phone frame, scaled to fit with CSS `zoom`. Live board also has a collapsed-sidebar frame (with tooltip and user menu open) and a phone frame with the drawer open. Checked in the built-in browser at 1440 and 375 px in light and dark: no horizontal page scroll, and no element overflows its frame except tables, which scroll inside their card.

**Direction:** "drafting table". Warm paper neutrals, graphite dark theme, a single ink-cobalt accent, status colours used only for status, system font, 14 px base, 44 px table rows, tabular h:mm.

**Palette (light / dark)**
| Token | Light | Dark |
| --- | --- | --- |
| --bg | #f5f5f2 | #121416 |
| --surface | #ffffff | #1a1d20 |
| --surface-2 | #eeeee9 | #24282c |
| --border (controls, ≥3:1) | #878b93 | #6c727a |
| --border-soft (hairlines) | #e2e2dc | #2e3237 |
| --text | #1b1d20 | #e8e9eb |
| --text-muted | #5c6169 | #9da3ab |
| --accent / -soft | #2f49c4 / #e8ebfb | #93a5ff / #222a4f |
| --accent-text | #ffffff | #0c1230 |
| --ok / -soft | #17703f / #e1f1e7 | #62cf92 / #15301f |
| --warn / -soft | #8a5300 / #faedd6 | #efb456 / #372912 |
| --danger / -soft | #b3261e / #fbe5e2 | #ff8d83 / #3e1b19 |
Other tokens: spacing `--sp-1…8` = 4, 8, 12, 16, 20, 24, 32, 40. Type `--fs-xs…2xl` = 12, 13, 14, 16, 20, 24. Radii `--r-sm/md/lg` = 4, 6, 10. `--shadow-1` is used for cards and `--shadow-2` for floating layers.

**Contrast (computed, WCAG 2.1), light / dark.** Text: text on bg 15.46 / 15.20. Muted on surface-2 5.36 / 5.84. Link on surface 7.31 / 7.31. Primary label 7.31 / 7.92. Pills: info 6.17 / 6.00, ok 5.24 / 7.37, warn 5.47 / 7.61, danger 5.42 / 6.83, neutral (muted on surface-2) 5.36 / 5.84. Danger button label 6.54 / 8.26. Text on soft tints is 14.0 or more / 11.4 or more. The lowest text ratio is 5.24, so every text pair passes AA. Non-text: input border on surface 3.42 / 3.49, focus ring on bg 6.70 / 7.97.

**Open design questions (for the user / slice 02)**
1. **`-soft` scope.** F3 says each colour role has a `-soft` tint. The reference defines `-soft` for accent, ok, warn and danger, plus `--border-soft`. `-soft` is not defined for bg, surface or text. `--border-soft` is the one addition to the F3 list, because the control border has to meet 3:1, which is too heavy for card and row hairlines.
2. **BarChart shape.** F4 types it as `{data:{label,value}[], unit}`, but F6 asks for active vs overtime, which is two series. The reference draws grouped bars. Slice 02 could add an optional second value (for example `{label, value, value2?}` with a `series` legend prop), or draw two charts.
3. **Dashboard route.** `routes.ts` has `Dashboard`, but the F5 nav groups do not list it. The reference leaves it out of the sidebar. It needs a decision: put it under Monitor, or keep it routed but not shown (`nav: false`).
4. **Danger button label in dark** uses `--bg` instead of white, because white on #ff8d83 fails contrast. Slice 02 needs either one extra rule or a `--danger-text` token.
5. **Small additions that show only existing data** (please confirm or drop): the Live stat strip (counts and totals from the same `/live` rows), the budget meter and "over budget" pill on Projects and Project detail (from `used_seconds` and `total_hours`), the Projects → P-001 breadcrumb, and the Alerts count badge in the nav (from the existing alerts list).
6. **Overtime bar colour in light** is `--warn` #8a5300, which reads brownish. If the user wants a brighter amber in the chart, it would need a chart-only token such as `--warn-chart` that is not used for text.
7. **Screenshot tooling note.** The built-in browser pane was hidden for part of the QA, and screenshots beyond about 16 k px of scroll came back blank. Layout was checked by script instead: no element overflows its frame and there is no horizontal page scroll at 375 px. The page renders normally in a visible browser.
