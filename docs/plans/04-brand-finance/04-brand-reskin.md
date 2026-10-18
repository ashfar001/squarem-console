# 04/04 — Brand re-skin of the design system and shell

Plan folder: [`00-README.md`](00-README.md) · Model: Sonnet · Prerequisites: 04/01 approved by the user · Parallel with: 04/02, 04/03

## Decisions you need
M1 (brand, palette, logos), M2 (`money.ts`), M12 (approved reference is the source of truth) — run `grep -E '^\| (M1|M2|M12) ' 00-README.md`.

## Read first
`docs/plans/04-brand-finance/design/reference.html` (approved visuals and tokens), `web/src/styles/tokens.css` and `base.css`, `web/src/ui/README.md`, `web/src/App.tsx` (shell brand block: search `sb-brand`), `web/src/pages/Login.tsx`, `web/index.html`, `docs/plans/04-brand-finance/assets/*.webp`.

## Scope (files you own)
`web/src/styles/**`, `web/src/ui/**`, `web/public/brand/**` (new), `web/index.html`, `web/src/App.tsx` (brand block, theme-aware logo only), `web/src/pages/Login.tsx`, `web/src/lib/money.ts` (new).

## Tasks
1. **Tokens:** replace the cobalt accent with the ink/paper palette from the approved reference (`--accent`, `--accent-text`, `--accent-soft`, `--border`, greys, chart tokens); keep `--ok/--warn/--danger` families; verify contrast ≥ AA both themes with a throwaway script and list the ratios in `## Result`. `Button primary`, active nav, focus ring, `Tabs`, `Segmented`, `Pill tone="info"` (now neutral-ink), `BarChart` series tones (`accent` = ink, add `muted` = grey; keep `warn`), toast accent all follow.
2. **Logos:** copy the two logos to `web/public/brand/logo-black.webp` / `logo-white.webp`; generate `favicon.png` (32 px) and `apple-touch-icon.png` (180 px) cropped from the square-M mark using `sips` or Python stdlib+available tools (state which; if no tool can crop, ship the full logo scaled and note it). `index.html`: title `SQUAREM Console`, favicon links, `<meta name="theme-color">`. Add a `Logo` component in `web/src/ui/` that swaps the image by theme (CSS-based so no flash; `alt="SQUAREM"`), used in the sidebar brand (full-width logo expanded, the M mark only when collapsed — crop via CSS `object-fit`/clip or a separate `mark` asset) and on Login.
3. **Typography echo:** page titles and sidebar group labels get slightly wider letter-spacing per the reference; no new font loading.
4. **`web/src/lib/money.ts`:** `formatPaise(paise: number|string, opts?)` → `₹1,23,456.00` via `Intl.NumberFormat('en-IN')` using integer math for the rupee/paise split (no float division for display), `parseRupees(text)` → integer paise from inputs like `"1,234.5"`, `"₹ 1234"`, rejecting more than 2 decimals, negatives and non-numbers (returns `null`), `sumPaise`. Verify with a small `node` script (round trips, e.g. `"1,234.50"` ↔ `123450`) and paste its output into `## Result`.
5. Existing pages must keep working untouched; fix only `ui/` and `styles/` so they re-skin. Update `web/src/ui/README.md` for new tokens and `Logo`.

## Done when
`cd web && npm run build` passes; screenshots of Login, Live and Projects at 1280/390 px light and dark show the new look matching the reference (save to the evidence folder named in the dispatch); no change outside Scope. Append `## Result`.

## Result
STATUS: DONE. `cd web && npm run build` passes (tsc -b + vite build, 73 modules, CSS 27.95 kB).

**Tokens** (`web/src/styles/tokens.css`): ink/paper palette copied from the approved reference (accent #0a0a0a / #fafafa, `--accent-soft` = `--surface-2`, true greys), new `--chart-2` (#8f8f8f / #6e6e6e) and `--show-l` / `--show-d` logo toggles; `--ok/--warn/--danger` families and `--danger-text` unchanged. No cobalt remains in `styles/`.
**Components:** `Pill` gains `info` = outlined ink and `void` (dashed, struck through, no dot; invoice mapping draft=neutral, sent=info, partial=warn, overdue=danger, paid=ok, void=void). `Meter` gains `ink` (grey share bar, no thresholds or over-budget pill). `BarChart` gains `tone:'muted'` (`--chart-2`). New: `Logo` (two `<img>` swapped by CSS tokens, alt `SQUAREM`), `Money` (+ `sign` colouring), `Kpi` / `KpiStrip` (6 or 4 columns, 2 on phones), all exported from `ui/index.ts` and documented in `ui/README.md`. Wider letter-spacing on `.ph-title` (.02em) and `.sb-label` (.14em).
**Shell:** sidebar shows the full logo expanded and the mark when collapsed; the mobile top bar shows the mark; Login shows the large logo above "Console sign in". `index.html`: title `SQUAREM Console`, favicon + apple-touch-icon links, `theme-color` #0a0a0a.
**Assets** in `web/public/brand/`: logo-black/white.webp, mark-black/white.webp (from the reference folder), `favicon.png` (32) and `apple-touch-icon.png` (180), made with Python PIL (resize of the 128 px mark, composited on white so it is visible on dark tabs). White logo is white-on-transparent already; no inversion. The old `public/favicon.svg` is left in place, unused.
**money.ts** (`web/src/lib/money.ts`): `formatPaise` (BigInt split, en-IN), `parseRupees`, `sumPaise`. Node check output:
```
₹1,23,456.00 ₹12,00,000.00 ₹0.05 -₹1,234.50 ₹0.00 1,23,456.00
"1,234.50" 123450 | "1,234.5" 123450 | "₹ 1234" 123400 | ".5" 50
"abc" null | "1.234" null | "-5" null | "" null | "1,23,456" 12345600
parseRupees('1,234.50')===123450 true -> formatPaise = ₹1,234.50 ; sumPaise([100,'250',null,5]) = 355
```
**Contrast** (script, light / dark): text/bg 18.00 / 16.60; muted/surface 7.00 / 7.00; muted/surface-2 5.98 / 6.16; primary button 19.80 / 18.97; active nav 16.91 / 15.24; ok pill 5.26 / 7.37; warn pill 5.47 / 7.61; danger pill 5.42 / 6.83; danger button 6.54 / 8.26; input border/surface 3.45 / 3.65; chart-2 bar/surface 3.23 / 3.55. All pass AA (text >= 4.5, UI >= 3).
**Evidence:** `/private/tmp/claude-501/-Users-ashfar-Development-squaremagent/a6d0e497-b54c-47c1-a014-e14d865f612f/scratchpad/evidence04/slice04/{login,live,projects}-{1280,390}-{light,dark}.png` (headless Chrome via CDP, vite on 8010 stopped by PID, logged in as seed manager1 against the existing 8000 backend); no horizontal page scroll in any of the 12.
**Notes:** the mobile top bar change in `App.tsx` goes slightly beyond "brand block" but is the same brand mark. Other pages untouched.
