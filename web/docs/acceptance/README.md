# SQUAREM frontend acceptance — 18 October 2026

## Automated evidence
Executed `tools/verify-slice.sh > work/acceptance/gate.log 2>&1` after implementation and fixes.

- PASS: typecheck, lint, build and domain tests
- Test Files 7 passed (7); Tests 34 passed (34).
- Browser interaction used CUA in-app browser at `http://127.0.0.1:5187`, not shell browser automation. The Playwright specs in `tests/e2e` were **not executed**. CUA smoke results below are separate from that suite.

Test names were read directly using `rg 'test\(|it\(' src --glob '*test*' --glob '*spec*'`.

## Checklist mapping
| Plan criterion | Result and evidence |
| --- | --- |
| 02 sign-in/expiry/themes/navigation | PASS domain tests `accepts demo admin and manager, rejects bad password`, `rejects worker and disabled users`, `expires exactly after twelve hours and rejects future sessions`, `allows internal return routes only`. CUA signed admin out, manager in, admin in; `/login?return=%2Ffinance` returned to `/finance` after owner fixed redirect. CUA mobile drawer opened/closed and light/dark Projects reviewed. |
| 03–07 role scope | PASS repository test `scopes all project records and removes individual rates for managers`, document test `scopes files and reports before search for managers`. CUA manager overview displayed only Courtyard, Serene Heights, Riverside; administration navigation absent; direct `/people` displayed Administrator access required. Broader UI/export matrix remains MANUAL. |
| 03 project edits | PASS CUA manager changed pr1 location to a review suffix, saved, reloaded, confirmed persistence, then restored original location. Domain tests `rejects duplicate codes and negative budgets`, `guards the final manager and unknown workers`, `validates allocation, dates and unique folder names`. Task/team editor exhaustive browser walkthrough MANUAL. |
| 04 activity | PASS unit coverage counts active/idle excluding breaks, overtime subset, local-day grouping, midnight split and today-only totals. Live 15-second timing and hours XLSX payload browser inspection MANUAL. |
| 05 documents | PASS CUA version modal shows editing Ananya, versions 3/2/1, uploader/date/note, explicit sample-text disclaimer and link to `/demo-files/revision-3.txt`; download link clicked without error. Downloaded bytes and daily reports browser walkthrough MANUAL. |
| 06 administration | PASS validation tests for identity/email, dated rate uniqueness, positive rates. Device and account destructive flows browser walkthrough MANUAL. |
| 07 labour arithmetic | PASS 10 finance tests including `counts idle and prices overtime once at 1.5x`, `splits local midnight and historical rate changes`, `deduplicates overlapping tracked intervals`, `rounds half up per grouped segment and marks missing rates`. |
| 07 invoice/payment | PASS CUA first invoice outstanding ₹1,00,000; payment ₹1,00,001 rejected with “Amount must be positive and no more than outstanding.” No payment saved. Tests validate overdue precedence, unique numbers/dates, draft/future/overpayment rejection. Receipt preview and cancellation browser walkthrough MANUAL. |
| 07 totals/filters/export | PASS totals/zero-denominator domain test. CUA Finance displays provisional-cost warning, distinct invoiced/received/owed/profit cards, aggregate labour and monthly chart; invoice search `SQ/26-27/001` reduces 12 to 1 records, Export clicked without error. Workbook content inspection MANUAL. |
| 03–07 state/accessibility/help | PARTIAL: lazy-loading state observed; labelled controls and keyboard-focusable AX roles inspected. Per-feature Markdown help files exist. Exhaustive keyboard, screen reader, error/retry and contrast audit MANUAL. |
| 08 browser/visual gate | PASS CUA smoke, desktop Finance light screenshot and 390×844 Projects dark screenshot reviewed: stacked cards, readable controls, no content clipping in inspected viewport. Viewport override reset. Automated Playwright suite NOT RUN. |
| 08 production boundary | PASS runbook and in-app demo notice explicitly identify local fiction. External integrations remain MANUAL. |

## Visual evidence
- `outputs/desktop-finance.png` — desktop Finance, light theme.
- `outputs/mobile-projects-dark.png` — Projects at 390×844, manager, dark theme.
- Parent coordinator also captured Overview evidence.

## Known issues to record
Sentinel unavailable; no issue IDs created. Remaining checks above are verification gaps, not claimed implementation defects. Production authentication/authorization, server rate secrecy, real PC agent/CAD/backup/device control, secure uploads and payment/accounting integrations require later implementation and live-account testing. A complete keyboard/screen-reader and multi-browser audit remains manual. CUA smoke uncovered intended-route loss and duplicated hour suffix; owning slices repaired them during acceptance. Intended-route repair was rechecked successfully.

Final screenshot note: the mobile capture precedes the cosmetic duplicate-hour-suffix repair. A refresh was attempted after the fix, but the temporary CUA browser was no longer available. Layout/theme evidence remains useful; the old footer suffix is not evidence of the final build. Startup uses explicit `127.0.0.1:5187` and strict port matching to avoid an unrelated localhost service.
