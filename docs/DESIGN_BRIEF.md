# ConsultAgent: UI/UX design brief

For an AI (or designer) redesigning the interface. Everything below describes the app as it works today, so the design can be built on real screens, sizes and rules.

## 1. What it is, in two sentences

ConsultAgent is a Windows desktop app that runs quietly on the office PCs of a construction consultancy in Kerala (CAD drafters and engineers). When a worker opens a CAD program it asks which project and task they are working on, then tracks their active working time against the hours the manager allocated to them for that project, and collects an end-of-day report and file backup.

It is a time-and-project tracker, not a surveillance tool. It never takes screenshots or records keystrokes, page titles or URLs. It records only time, which application was in the foreground (AutoCAD, Revit, SketchUp, Excel, K-SMART, Chrome, other), and which files changed.

## 2. Who uses it

| Person | What they need from the UI |
| --- | --- |
| **Worker** (CAD drafter, engineer; daily, all day) | Start work in two clicks. Never be interrupted while drawing. See at a glance how many hours they have left on the project. Trust that breaks, idle time and overtime are counted fairly. |
| **Manager** | Does not use this app. Sees its data on a separate backend dashboard (who is on which project, hours used, apps used, overtime). Out of scope here. |
| **IT admin** | Can close the agent in an emergency with a password. Rare. |

Workers are busy professionals in a design-heavy job, often on large monitors with AutoCAD or Revit full screen. The agent must feel like a small helpful tool, not a boss.

## 3. Platform and hard constraints

- **Windows 10/11 desktop only.** Built with Flutter, so any design must be buildable with standard Flutter/Material 3 widgets (cards, lists, buttons, dialogs, progress bars, text fields, dropdowns, checkboxes, expansion tiles). No web, no mobile.
- **One window that changes size and content.** There is no multi-window layout. The window is **frameless** (no title bar, no system close/minimise buttons), always on top, and has no taskbar button or tray icon. The design must provide its own drag area where needed.
- **Window sizes today:**
  - Large "prompt" window **1040 × 780** (sign-in, project selection, opening).
  - Large "dialog" window **940 × 760** (upload, End Work, summary).
  - Small window **520 × 340** (break, overtime, notices, admin exit).
  - Timer bar **400 × 56** that tucks up so only a **6 px strip** shows.
- **Hidden most of the time.** When no screen is needed the window is invisible. Nothing is shown in the tray.
- **Light theme.** Large readable text (body 16–18 px, titles 22–28 px). Dark mode is not required.
- **Language.** English now. Staff are in Kerala, so Malayalam may be added later; leave room for longer text and don't hard-code widths to English strings.
- **Tooltips get clipped** inside the 56 px bar, so don't depend on hover for essential information there.
- No hover-only features, no right-click menus, no drag-and-drop requirements. Keyboard: Enter submits forms.

## 4. Current visual language (keep or improve, but know it)

| Token | Value | Use |
| --- | --- | --- |
| Primary | `#1F4E79` (deep blue) | header band, buttons, links, normal progress |
| Background | `#F5F6F8` | window background |
| Surface | white | cards, inputs, bar |
| OK / active | `#2E7D32` green | active status dot |
| Warning | `#F59E0B` amber | 80% usage, idle, notices |
| Danger | `#C62828` red | 100% overrun, errors, End Work, overtime label |
| Muted text | `#6B7280` | secondary text |

Material 3, 12 px card radius, thin `#E2E5EA` card borders, no shadows, Segoe UI. Every large screen has the same blue header band: building icon, **company name** (configurable), **PC name**, and a live **clock** ("Tue 21 Oct 3:05 PM"); the small windows use a slimmer header with the PC name hidden.

Hour displays always use the form `12h 05m`. Usage colour rule everywhere: **blue under 80%, amber from 80%, red from 100%.**

## 5. The day, as a flow

```
(hidden, tracking nothing)
   │  worker opens AutoCAD / Revit / SketchUp
   ▼
SIGN-IN  ─►  PROJECT SELECT  ─►  OPENING  ─►  TIMER BAR  (hidden-in-strip while drawing)
   │ "Not now"                       │              │
   ▼                                 │              ├─ Lunch break ─► confirm ─► BREAK (countdown) ─► back to bar
 hidden, asks again in 5 min         │              ├─ Upload ─► UPLOAD dialog ─► back to bar
                                     │              ├─ 80% hours ─► NOTICE ─► back to bar
                                     │              ├─ 17:00 ─► OVERTIME prompt ─► bar (overtime) or END WORK
                                     │              └─ End work ─► END WORK form ─► SUMMARY ─► hidden
   100% of hours on a "block" project ─► back to SIGN-IN with message
   Next morning after a crash/forgotten report ─► PENDING REPORT before anything else
   Super-admin: Ctrl+Shift+F12 from anywhere ─► ADMIN EXIT
```

## 6. Screens (current content, states and actions)

### 6.1 Sign-in prompt, large window
Appears when a CAD app starts and nothing is being tracked. Centred card (max 440 px): lock icon, title **"Sign in to start work"**, line "This PC is locked until you sign in and choose a project." (wording to fix: the PC is not locked anymore), **Employee ID** field, **PIN / Password** field, a reserved error line, **Sign in** button, **Not now** text button.
States: empty, busy (spinner in button), wrong PIN ("Invalid employee ID or PIN"), no network ("Cannot reach the server…"), a message passed in (e.g. "Ask your manager for more hours."). Demo builds add a hint line.

### 6.2 Project select, large window
Header shows "Hello Arun Kumar", subtitle "Choose the project and task you are working on", a refresh button, and *Not now* / *Not you?* in the header.
- **Offline banner** (amber) when showing the last saved list: "Offline: showing your saved project list (saved 20 Oct 4:10 PM). Your time is still recorded and will sync later."
- **Grid of project cards** (1–4 columns by width). Each card: code chip (`KP-102`), a block icon if the project stops work at 100%, project name, client, **"17h 00m / 20h 00m"** with **"3h 00m left"** (or "Overrun 0h 20m" / "No hours left"), a colour-coded progress bar, and **"My tasks"** as a radio list with an "In progress" tag. A selected card gets a thicker blue border.
- **Bottom bar:** selected project + task, red text "Hours exhausted. Ask your manager for more hours." when blocked, and a large **Start** button (disabled until a project and task are chosen or when blocked).
- Empty state: "No projects are assigned to you. Ask your manager." Error state with Retry.
Data shown per project: code, name, client, my allocated hours, my used hours, my open tasks (title, status), overrun rule (allow / block).

### 6.3 Opening, large window
Card: "Opening KP-101", project and task, a progress bar, "Getting latest files… 02_Drawings/GF_Plan.dwg", then "Ready". Notes appear below: offline ("opened your local files"), files in use by someone else ("…: in use by Meera. Read-only for you."), failed downloads. A **Start working** button appears when there is something to read; otherwise it goes straight to the bar. On success Explorer opens the folder that matches the task.

### 6.4 Timer bar, 400 × 56
The most-seen screen. Contents, left to right: coloured status dot, line 1 **"KP-102 · BOQ in Excel"**, line 2 **"Today 2h 05m · 3h 00m left"** (or "Overrun +0h 20m" in red, or **"OVERTIME"** in red), then three icon buttons: **lunch break** (cup), **upload** (cloud), **end work** (red stop). The top 6 px is a full-width band in the status colour (green active, amber idle, grey offline). Drag anywhere on the text area moves it. When the cursor is away for 3 s the bar slides up so only that 6 px band shows; touching the band brings it back.
Open problem seen in testing: the bar overlapped the Explorer ribbon at top centre and tooltips were clipped.

### 6.5 Lunch break confirm, small window
"Start your lunch break?" with a cup icon, "Your timer will pause. You have 1h 00m of break left (break 1 of 2)." Buttons **No, keep working** / **Yes, start break**. If none left: "No break time left today" with OK. This exists because accidental clicks started breaks.

### 6.6 Break, small window
"On lunch break", "Break 1 · timer paused", a large countdown **"59:12"**, "1h 00m of break left today", **Resume work**. When used up: "Break used up" in red and "Time from now is not counted as work".
Rules: 60 min a day total, split in at most 2 pieces, taken any time; break time is never counted as work.

### 6.7 Overtime prompt, small window
At 17:00 (configurable): clock icon, "Work day ended at 17:00", "Continue as overtime? Overtime is recorded separately and does not use up your project hours." Buttons **End work** / **Continue overtime**. Overtime then shows "OVERTIME" on the bar.

### 6.8 Notice, small window
One-off message, e.g. "You have used 80% of your hours on KP-102. 4h 00m left." with a warning icon and **OK**.

### 6.9 Upload dialog, large window
Title "Upload files" and explanation. A card lists **every file in the project folder grouped by subfolder** (expandable rows: `02_Drawings — 4 files · 2 changed`), changed files ticked and listed first, each with size and a "changed" label; per-file progress bar and states (queued, uploading, done, failed). Below: **Note** field, checkbox **Mark "BOQ in Excel" complete**, a status message line. Buttons: **Add files** (opens a picker in the project folder), **Open folder**, **Close**, **Upload**.

### 6.10 End Work form, large window
Title "End work". Fields: **What did you do today? (required)** multi-line; **Your tasks** (one row each: "KP-102 · BOQ in Excel", dropdown *In progress / Completed / Blocked*, note field); **Notes for the manager**; **Files to back up** (all changed files ticked; files over 200 MB greyed with "too large to upload"). Buttons **Back to work** and **Submit report** (shows "Uploading…" with a spinner). Error line for the required field.
**Pending report** is the same form titled "Report for 2026-10-20 is due" with an explanation and no "Back to work".

### 6.11 Summary, large window
"Day summary · 2026-10-21". Four tiles: **Active**, **Idle**, **Lunch break**, **Overtime** (e.g. "6h 40m"). Two cards: **Hours per app** (AutoCAD, Revit, Excel, K-SMART, Chrome, Other…) and **Projects** (code, name, today's time, progress bar, "3h 00m left of 20h 00m", marked "(estimate, offline)" when the server wasn't reachable). **Done** button.

### 6.12 Admin exit, small window
"Administrator exit", "Closes the agent. A running session is saved first.", password field, **Cancel** / **Exit agent**. Errors: wrong password, locked for N seconds, no password set on this PC.

## 7. Behaviours the design must respect

1. **Interruptions are costly.** Only show a window when the worker must decide something. Never steal focus during drawing except for the 17:00 prompt and 80% notice.
2. **Time must be trustworthy.** Idle (no mouse/keyboard for 5 min) pauses the clock and turns the status amber, then resumes on input. Show the current state (active/idle/offline) without needing a click.
3. **Offline is normal.** Everything saves locally and syncs later. Show offline as a calm status, never an error.
4. **Hours are per worker per project.** The key number is "hours left", not hours worked.
5. **Overtime is separate** and never reduces project hours. Make that visible and reassuring.
6. **Fairness and transparency.** Workers should be able to see what is being counted (active, idle, break, overtime) at any time, e.g. in the bar or Summary.
7. **Mistakes are costly:** starting a break, ending work and uploading each need a clear, hard-to-misclick control.

## 8. What to design (deliverables)

1. A short **design system**: colours (keep the semantic ones), type scale, spacing, buttons, inputs, cards, banners, progress bars, status dot, chips, and states (default, hover, pressed, disabled, error, busy).
2. Every screen in section 6 at its **actual window size**, in its main state plus: empty, busy, error, offline and over-limit where relevant.
3. The **timer bar** in three states: expanded (active, idle, offline, overrun, overtime) and collapsed strip. This is the highest-priority screen.
4. A small **motion note**: how the bar slides in and out, how windows appear (fade/scale, under 200 ms).
5. Short **UX copy** improvements for any wording that is unclear or inaccurate.
6. Handoff notes in Flutter/Material 3 terms (which widgets, tokens as constants).

## 9. Known UX problems to solve

- The bar covers the top-centre of the screen where many Windows apps have their ribbon/menu; it needs a better home and a clearer collapsed state.
- Icon-only buttons in a 56 px bar are hard to understand without tooltips.
- Sign-in text still says "This PC is locked" though the PC is never locked.
- Project cards get dense with several tasks; selecting a task and starting should be obvious at a glance.
- The Upload dialog now lists every project file; it must stay scannable with hundreds of files.
- Large screens share a heavy blue header that takes space on small monitors; check if it is needed.

## 10. Please ask the owner

- Should the bar's position be remembered per worker, and which screen edge is best?
- Is a Malayalam translation planned for the first release?
- Should workers see their weekly total on the Summary or only today?
- Do managers want workers to see the "idle" minutes broken down?

## 11. Ready-to-paste prompt for a design AI

> Design the UI and UX for "ConsultAgent", a Windows desktop time-and-project tracker used by CAD drafters and engineers at a construction consultancy. Read the attached brief fully. Produce a Material 3 light design system and every screen listed in section 6 at its real window size, including the three timer-bar states and the collapsed strip first. The app must stay out of the worker's way, make remaining project hours the central number, keep overtime visibly separate, treat offline as normal, and ask for confirmation before irreversible actions like starting a break. Output high-fidelity frames plus Flutter-oriented handoff notes. Ask me the questions in section 10 before you start.
