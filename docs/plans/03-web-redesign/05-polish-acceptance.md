# 03/05 — Polish and acceptance

Plan folder: [`00-README.md`](00-README.md) · Model: Opus + Haiku · Prerequisites: 03/03, 03/04 · Parallel with: none

## Decisions you need
All of F1–F10 as checked by the checklist — run `grep -E '^\| F' 00-README.md`.

## Read first
`00-README.md` acceptance checklist, `web/src/index.css` (legacy block), `web/src/ui/README.md`, `docs/plans/03-web-redesign/design/reference.html`.

## Scope (files you own)
`web/src/**` (fixes only; not `api.ts` or `auth.tsx`), `docs/**`, `README.md`.

## Tasks
1. Delete the legacy block from `index.css` once `grep` proves no page uses a legacy class; fix leftovers.
2. Run the visual QA from F10: every route in `routes.ts` at 1280 / 768 / 390, light and dark, as admin and as `manager1` (admin-only routes absent). Save screenshots and a `qa.md` table (route × viewport × theme: OK / issue) in the evidence folder. Fix issues found, re-shoot.
3. Keyboard run: tab through Login, shell, a Modal and a ConfirmDialog; record focus order and trap/Esc results. Verify the theme toggle with `localStorage` access throwing (override `Storage.prototype.getItem/setItem` in the browser console, reload).
4. Write one evidence file per checklist row (`row-NN.md`: verdict PASS / FAIL / MANUAL, command or screenshot name, real output). `git diff --stat` must show no change under `backend/`, `agent/`, `web/src/api.ts`, `web/src/auth.tsx`. Add a short "Web console design" section to `README.md` (tokens location, how to add a component). Tick plan 03 in `docs/PLAN.md`.

## Done when
`cd web && npm run build` passes; all checklist rows have evidence; rows needing a human eye on real devices are MANUAL. Append `## Result`.

## Result

Status: done. `cd web && npm run build` passes. `git diff` shows no change under `backend/`, `agent/`, `web/src/api.ts` or `web/src/auth.tsx`. Nothing is committed. Evidence is in the scratchpad `evidence03/` folder: `row-01.md` … `row-09.md`, `qa.md`, 171 screenshots in `shots/`, `grid.json`, `interact.out` and `build_and_diff.txt`.

**Carry-over fixes**
1. `.auth-page` overflow at 390 px: the grid in `styles/layout.css` is now `minmax(0,380px)` and centred, and `.auth-card` is `width:100%`. The inline workaround in `Login.tsx` is removed. The page measures 390/390 at 390 px.
2. `Field` has a `required` prop. It shows a visible `*` (aria-hidden, `--danger`) and sets native `required` on the control. The Projects and Workers forms now use it, and `ui/README.md` is corrected.
3. `Table` has expandable rows: `expand={{render}}`, and `cell(row, i, x)` gets `x.expanded` and `x.toggleProps` (aria-expanded, aria-controls, onClick on a native button, so Enter and Space work). The open row gets `tr.open` and is followed by a `tr.sub` row, as in the reference. Several rows can be open at once. Files now shows versions inline in a nested table, and the versions card is gone.
4. `web/src/index.css` is deleted with its import. `App.tsx` `.pad` is replaced by `.shell-loading`.
5. The mobile drawer traps Tab and Shift+Tab and is `role="dialog" aria-modal="true"`. Esc and focus return were already in place.

**Fixed during QA:**
- Projects, Workers, Devices and Files showed the ErrorBanner and the EmptyState together on failure; now only the titled banner shows.
- BarChart y-axis ticks are round numbers.
- The Project detail big meter layout is fixed.
- h:mm replaces decimal hours in Projects "Used / budget" and on Project detail (F6).
- The bullet indent is removed from the Daily reports task list.

**QA:**
- Screenshots: every route plus Login × admin and manager1 × 1280/768/390 × light/dark. 138 shots, 0 with horizontal page scroll, 0 page exceptions. manager1 is redirected from /workers and /devices and does not see the Admin group.
- Interaction tests (Theme, storage throwing, keyboard order and focus ring, Modal, ConfirmDialog and drawer focus traps and Esc, loading/empty/error states on 7 pages, Files rows, CSV, Alerts badge) were run in headless Chrome over CDP with a scratchpad vite on :5190. The backend was `seed_demo` + runserver on :8010, started and stopped by PID.

**Known gaps**
- If every `localStorage` call throws, the app renders nothing. `AuthProvider` (`auth.tsx`) calls `getToken()` (`api.ts`) without try/catch. Both files are frozen by F9, so this needs a follow-up outside plan 03. The theme and sidebar code handle storage errors correctly.
- Seed data has no files, so the Files rows were checked with fixture data injected through CDP.
- The Projects list keeps a separate Budget meter column, where the reference puts the bar under the text in one cell.
- MANUAL: real iOS and Android devices, other browsers, screen-reader announcements, and a designer's pixel-level sign-off.
