# Desk: Google Stitch master prompt

Paste everything below the line into Stitch (mobile first). Then ask for the desktop variant of the same screens in a second pass.
For a fair comparison, give Stitch and the shadcn build the same data block (section 9).

---

Design a complete mobile-first app (390x844 first, then a 1200px desktop adaptation) called **Desk**. It is the control and status panel for a small, automated paper-trading system that buys and sells two index ETFs (QQQ and SPY) once a day, at 15:45 New York time. One person (the owner) uses it, mostly on a phone, usually for under 30 seconds at a time. Design every screen, state, popup and notification listed below. Light and dark mode for all of them.

## 1. What the product is, in plain words
- Strategy: buy an ETF at the close when it closed near its low of the day; sell at the first close near its high, or after 10 sessions. Whole shares, one position per symbol, market-on-close orders only.
- It runs unattended on a Mac mini. The app never trades by itself from the phone; it shows state and holds two controls: **Pause entries** and **Go live** (the second is locked and very deliberate).
- It is in a paper-money test. The goal of the test is a pass/fail verdict after 50 trades. The product's emotional job: **"Is it running, is it safe, is it working?" answered in two seconds, honestly.**
- Tone: calm, exact, no hype. This is a risk instrument, not a casino. No confetti, no rocket emojis, no green-flash gambling cues, no gradients-for-the-sake-of-it.

## 2. Hard design rules (non-negotiable)
1. **The screen may never lie.** Anything shown as a state must be the real state. If the app cannot read something, show **UNKNOWN** (neutral grey, with a "last read" time), never "OK" and never "failed". Unknown is its own visual state everywhere: a hatched or outlined chip, never green or red.
2. **Always label the source of a number**: PAPER / LIVE / BACKTEST / TEST-PERIOD. A backtest figure must never look like live state (different chip, muted treatment, a small "backtest" tag beside it).
3. **Mode is always visible**: a persistent PAPER or LIVE badge in the header on every screen. LIVE has a distinct, unmistakable treatment (full-width thin band + badge). Default is PAPER.
4. **Say less on the surface**: short titles, full text one tap down, one header per area, toolbar filters, no repeated labels. Six numbers on the first screen, all visible without scrolling at 390x844 above the bottom nav.
5. Every control must visibly confirm what it changed (round-trip): after you tap Pause, the screen shows the new state and the time it took effect. No control that only looks like it did something.
6. Numbers: tabular figures, right-aligned in tables, +/- sign and color never the only signal (also an arrow or text), AA contrast minimum, 44px tap targets, works one-handed, safe-area aware.
7. Money and percentages: dollars with thousands separators, percentages to 2 decimals, profit factor to 2 decimals. Times in New York time with "ET".
8. Style direction: restrained, dense-but-airy, financial-terminal calm. One neutral scale + one accent + semantic colors (ok / warn / error / unknown / info). Large, confident numerals for the headline numbers; small caps labels. System-quality sans font with tabular numbers. Avoid purple gradients, glows, glossy blobs, emoji labels, uppercase-tracked everything.

## 3. Navigation
Bottom tab bar, 4 tabs: **Today**, **Trades**, **Test**, **Settings**. A persistent header (mode badge, status dot with one word, last-updated time). Desktop: left rail instead of tabs, content in a 12-column grid.

## 4. Screens (design every one)

### 4.1 Today (home)
Header: Desk, PAPER badge, status dot + word ("Running" / "Paused" / "Needs you" / "Unknown"), "updated 15:46 ET".
Above the fold, exactly six numbers: (1) Test progress "11 of 50 trades", (2) Win rate, (3) Profit factor, (4) Average trade %, (5) Max drawdown, (6) Open positions count and value. Each shows its target/pass bar beside it in muted text (win 56%+, PF 1.3+, avg 0.15%+, drawdown under 15%) and a pass/behind/too-early state ("too early" when under 30 trades, not red).
Below: **Next run** card (e.g. "Submit orders at 15:45 ET, in 3h 12m", with the day's plan if already computed: "QQQ: buy 92 (IBS 0.12). SPY: hold."), **Positions** list (symbol, shares, entry day, sessions held of 10, unrealized %), **Last run** card (job, time, outcome chip), and a **Needs attention** strip only when something is wrong.
States to design: normal; market closed / holiday ("Market closed, next session Mon"); before-plan (no plan yet); plan ready; orders sent and waiting for the close; paused; halted (fail-closed because the halt switch could not be read); data stale; first-ever launch with zero trades.

### 4.2 Pause control (sheet from Today, and in Settings)
A prominent but safe toggle: **Pause new entries**. Exits still allowed, and the sheet says so in one line. Bottom sheet with current state, who/when it last changed, a single confirm button. After confirm: success state with timestamp and "Desk will read this before the next entry". Also design the **couldn't confirm** state: "Sent, not confirmed. Treating as paused" (unknown, not failed).

### 4.3 Trades
Segmented control: Orders | Closed trades | Positions history. Filters in the toolbar (symbol, date range, outcome). Each closed-trade row: symbol, entry to exit dates, shares, entry/exit price, P&L % and $, exit reason chip ("closed near high" / "10-session limit"). Order rows: client order id (truncated, copyable), side, qty, status chip (submitted, filled, partially filled, canceled, rejected, refused, unknown), fill vs official close slippage in %. Order detail screen: full timeline (decided, checked, sent, accepted, filled), every check that ran (symbol list, caps, halt, no-short) with pass/refused + reason, the two linked order ids for a round trip. Design **unknown order** state: "We sent it but can't confirm. Reconciling before anything is resent."
Empty states: no trades yet (explain the 50-trade test in one sentence).

### 4.4 Test (the verdict screen)
The 50-trade paper test. Progress ring or bar "11 of 50" with a projected finish ("about 8 more months at this pace"). The six pass-bar lines as a checklist table: metric, target, current, status (pass / behind / too early). Below: **Fills vs official close** (slippage distribution, limit 0.05%). A **Gate verdict** card: "Not decided until 50 trades" -> later "PASS" or "FAIL: stop, do not tune" (design both end states, serious, no celebration). A **History of evidence** section with three clearly different chips: BACKTEST 2014-2023 (passed), HOLDOUT 2024- (did not pass: confidence interval includes zero), PAPER (in progress). The holdout card is shown honestly, as a muted failure with a one-line explanation, not hidden.

### 4.5 Health (inside Test, or a 5th tab on desktop)
Run history: a calendar-strip of the last 20 sessions, each day a dot per job (submit 15:45, recap 16:30): ok / findings / skipped / failed / **missed** (no row at all, shown as an empty dashed circle, distinct from failed) / unknown. Tap a day for the day sheet. **Auditor** card: today's end-of-day audit result (clean / drafted / failed / pending), with the list of its checks (runs happened, orders match the ledger, positions match the broker, fills within tolerance, halt readable, paper-only confirmed). **Edge monitor**: rolling win rate and PF vs the bar with a "should the desk pause itself" indicator.

### 4.6 Go-live readiness (inside Settings, locked)
A checklist screen that is deliberately hard to pass: 50+ trades with the gate passed, 20 sessions with zero missed signals, auditor clean for N days, outside missed-run check installed, alerts confirmed delivered, caps file present, halt switch round-trip tested, paper-vs-live account check passing. Each row has a status and a "why" link. The **Go live** button is disabled until every row is green, then opens the double-lock flow (4.7). Show the disabled state as the normal state and make it feel intentional, not broken.

### 4.7 Go-live confirmation (popup flow)
Three steps, full screen: (1) type the exact dollar amount to commit, shown as the cap; (2) read-back summary: amount, symbols, "market-on-close orders at 15:45", "you can pause at any time"; (3) hold-to-confirm button (2 seconds) plus a typed word. Then a LIVE-mode banner takes over the whole app. Also design **Return to paper** (one tap, no friction, because going safer should be easy).

### 4.8 Settings
Sections: Mode (paper/live, read-only display with link to 4.6), Pause, Caps (max order $, max position $, read-only, "edited in a file on the desk machine, not here"), Alerts (where alerts go, a "send test alert" button, last delivered time), Schedule (read-only list of jobs and times), Account (broker account type PAPER / account suffix, "checked 15:44 ET"), About (versions, last deploy, schema). Design a clear **read-only** pattern for things the app deliberately cannot change.

### 4.9 Run / audit detail
Opened from Health. One run: job, scheduled vs actual start, duration, outcome, detail text, list of checks. Includes a **Copy details** button.

### 4.10 Onboarding / first launch
One calm screen: what Desk does, that it is paper only, what "50 trades" means, what you can and can't do from the app. Then Today with the empty state.

## 5. Popups, sheets, dialogs (design each)
- Pause confirm (4.2), pause failed to confirm (unknown).
- Go-live 3-step flow (4.7), return-to-paper confirm.
- "Send test alert" result: delivered / not delivered / no recipient set.
- Order detail sheet, run detail sheet, day sheet.
- Copy confirmation toast ("Copied order id").
- Stale-data banner: "Data from 14:02 ET. Pull to refresh." (persistent, top, yellow-neutral).
- Offline / cannot reach the desk's database: full-width banner, all numbers dimmed and labeled "last known", never blank.
- Session expired / sign-in screen (single owner, passkey or magic link).
- Confirm destructive-ish actions generally: none exist to delete data; show one example of a "can't be undone" dialog style for completeness.

## 6. Notifications (design each as a lock-screen push AND an in-app inbox row)
Plain words, no jargon. Each has a title, one line, a time, and a deep link.
1. "Orders sent for the 4:00 close": QQQ buy 92. (info)
2. "Bought QQQ: 92 shares at $601.40, 0.02% from the close." (ok)
3. "Sold SPY: 40 shares, +1.2%, closed near the high." (ok)
4. "Desk missed its 3:45 run. Nothing was sent today." (error, urgent)
5. "Desk can't tell if today's run happened." (unknown, urgent)
6. "An order may not have gone through. Checking before anything is resent." (warn)
7. "Entries paused" / "Entries resumed" (info, with who/when)
8. "Desk paused itself: drawdown reached the 10% stop." (error)
9. "Fill was 0.09% from the close, over the 0.05% limit. Entries paused." (error)
10. "Evening check: clean" / "Evening check found 2 problems." (ok / warn)
11. "Alerts test: delivered." (info)
12. "50 trades reached. Verdict ready." (info, serious)
Also design the inbox screen (grouped by day, unread dot, filter chips: needs you / all) and a notification-settings screen (which categories push, quiet hours).

## 7. Component inventory to show on a single "system" sheet
Status chips (ok / warn / error / unknown / info / paper / live / backtest), headline-number tile, target-vs-current meter, sparkline, table row, list row with chevron, segmented control, bottom sheet, banner (info/warn/error/live), toast, empty state, skeleton loader, toggle, hold-to-confirm button, disabled-with-reason button, copyable id, timestamp ("15:46 ET, 2 min ago"), calendar-strip dot, checklist row, timeline step.

## 8. Deliverables
- All screens in section 4 in light and dark, mobile; desktop versions of Today, Trades, Test, Health, Settings.
- Every state named in section 4.1 on Today.
- All popups in section 5, all 12 notifications in section 6, and the component sheet.
- A short rationale per screen (3 lines) on what goes at the top and why.

## 9. Sample data (use exactly, so versions are comparable)
- Mode PAPER. Status: Running. Updated 15:46 ET, Tue Dec 8 2026.
- Test: 11 of 50 trades. Win rate 64% (7 of 11). Profit factor 1.82. Avg trade +0.31%. Max drawdown 2.4%. Open: 1 position, SPY 40 sh, $27,520.
- Pass bars: win 56%+, PF 1.3+, avg 0.15%+, drawdown under 15%, fills within 0.05% of close.
- Today's plan: QQQ buy 92 (IBS 0.12, close $601.50). SPY hold (IBS 0.67, held 3 of 10 sessions).
- Positions: SPY, 40 sh, entered Thu Dec 3, 3 sessions held, +0.9% unrealized.
- Recent closed trades: QQQ 11/18 to 11/24, +0.8%, closed near high; SPY 11/10 to 11/19, -0.4%, 10-session limit; QQQ 11/03 to 11/05, +1.1%.
- Last run: Submit, 15:45 ET, ok. Recap 16:30 pending. Missed run example: Thu Nov 26 submit (market holiday handled as "skipped", not missed).
- Evidence: backtest 2014-2023 PASS (293 trades, +0.52%, PF 1.96); holdout 2024- NOT PASSED (76 trades, +0.26%, interval includes zero); paper in progress.
- Mac mini host name shown only in About. Account: PAPER, ends -4417.

## 10. What I'll compare
I will compare your output against a shadcn/ui build of the same screens, so keep components conventional enough to rebuild (cards, tables, sheets, badges, tabs, dialogs, toasts, progress, switch, alert). Tell me where you deliberately broke convention and why.
