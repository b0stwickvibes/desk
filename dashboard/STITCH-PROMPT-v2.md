# Desk: Stitch revision prompt (v2)

Paste everything below the line into the Stitch chat on the existing project, as a revision. It restates the changes as rules so Stitch regenerates every screen consistently.

---

Revise the whole Desk project. Keep the structure, screens, states and sample data. Change the following, on every screen, in light and dark, mobile and desktop.

## 1. Typography (replace Lato, Outfit and Source Code Pro entirely)
- One UI family: **Inter**, with `font-feature-settings: "tnum" 1, "cv11" 1, "ss03" 1` (tabular figures, single-storey a, flat-topped 3). Do not use Lato, Outfit or any rounded or humanist face anywhere.
- One mono family, used ONLY for order ids, client ids, timestamps in tables and the IBS values: **JetBrains Mono**, 12px, weight 450.
- Scale (px / line-height / weight / tracking): Headline number 34/36/650/-0.02em; Screen title 20/24/600/-0.01em; Section label 12/16/600/+0.04em in sentence case (NOT all caps); Body 15/22/450/0; Secondary 13/18/450/0; Caption 12/16/450/0. Nothing under 12px.
- Headline numbers use tabular figures, right-aligned inside tiles that hold units, and the unit ("%", "of 50", "$") is set at 60% size and 65% opacity beside the number. Never use more than 3 weights on one screen.
- Text colour: primary #0F172A (light) / #E6EAF2 (dark); secondary #475569 / #9AA4B2; never pure black or pure white.

## 2. Today screen: reduce noise, sharpen hierarchy
- The PAPER badge appears ONCE, in the header. Remove it from the "Test progress" and "Open" tiles.
- Replace the three "Too early" chips with a single line under the tile grid: "Under 30 trades: win rate, profit factor and average trade are too early to judge." Tiles whose value is too early show the number in secondary text colour (muted), not a coloured chip. Only a tile that has actually passed or failed gets a status chip.
- The six tiles get unequal weight: Test progress is the hero (full width, taller, with a thin segmented progress bar of 50 segments showing the 11 filled, plus "about 8 more months at this pace"). The other five sit below in a 2-column grid, equal size. Total still fits above the bottom nav at 390x844.
- Add the **bottom tab bar** (Today, Trades, Test, Settings) to every mobile frame; it is missing or not visible on Today. Active tab: filled icon + label; inactive: outline icon, label in secondary colour. 56px tall plus safe area.
- "Submit at 15:45 ET" card: make the countdown the visual focus ("in 3h 12m", 28px). Order lines read as a small table: symbol | action | shares | IBS (mono) | price (mono). "Pause entries" becomes a full-width secondary button at the bottom of the card, not a small button beside text.
- The status in the header is "Running" with a dot; also show "last read 15:46 ET" on tap. If the last read is older than 5 minutes the dot becomes hatched grey and the word becomes "Unknown".

## 3. Colour and chrome
- Neutral slate scale plus ONE accent, a muted steel-blue (#3B5B8C light / #7FA0D4 dark). Semantic colours used sparingly and always paired with an icon or word: ok #1F7A4D, warn #9A6700, error #B42318, unknown neutral grey with a hatched fill, info = the accent.
- Cards: 1px border in a slate-200 equivalent, 12px radius, NO drop shadows. Page background one step off the card colour. Dark mode: layered surfaces (#0B0F14 page, #11161D card, #1A212B raised), borders at 8% white.
- Remove any gradient, glow or tinted card backgrounds. Selected states use the accent at 8% fill plus a 1px accent border, nothing else.
- Dividers inside cards are 1px at 6% opacity; prefer spacing to dividers. Spacing scale 4/8/12/16/24/32 only.
- Icons: one set (Lucide), 20px, 1.5px stroke, no filled icons except the active tab.

## 4. Component rules
- Chips: 24px tall, 12px text, sentence case ("Plan ready", "Filled"), icon + word, never colour alone. Source chips (Paper, Live, Backtest, Holdout) are a separate shape: square-cornered 4px, outlined, never filled, so they never get confused with status chips.
- Tables on mobile become two-line rows: line 1 symbol + P&L %, line 2 dates + shares in secondary text. No horizontal scrolling anywhere on mobile.
- Order ids are truncated in the middle ("ord_9f2a…4c") in mono with a copy affordance only on the detail sheet.
- The "unconfirmed order" banner on Trades is a warning, not an error, and states the safe consequence: "We sent it but can't confirm. Nothing will be resent until we know."
- Buttons: primary = filled accent, secondary = 1px border, destructive-feeling actions (Pause entries, Go live) are never red-filled unless LIVE; Pause is secondary, Go live is disabled-with-reason by default. Minimum height 48px on mobile.
- Bottom sheets: drag handle, 16px radius, scrim at 40%, one primary action, one text-link cancel.

## 5. Screens still to add or finish (check each exists; add what is missing)
- Today: the nine states (normal, market closed, before plan, plan ready, orders sent waiting for the close, paused, halted fail-closed, stale data, first launch). One frame each, mobile, light only is fine for the state variants.
- Go-live 3-step confirmation flow (amount, read-back, hold-to-confirm), plus the LIVE-mode app banner and Return to paper.
- Notifications: the 12 lock-screen pushes and the inbox screen with unread dots and filter chips; notification settings with quiet hours.
- Health: 20-session calendar strip with the 6 dot states (ok, findings, skipped, failed, missed as a dashed empty circle, unknown hatched), day sheet, auditor card with its six checks.
- Order detail with the check timeline (decided, checked, sent, accepted, filled) and the four checks that ran with pass/refused + reason.
- Offline, stale-data and sign-in states; onboarding; empty states for Trades and Test.
- Test screen: 50-segment progress, the pass-bar table (metric, target, current, status), slippage distribution, and the three evidence cards (Backtest passed, Holdout not passed shown honestly and muted, Paper in progress).

## 6. Copy
- Plain words, no jargon on the surface. "IBS" only appears in the mono detail line, never as a label a person has to understand; label it "close position in the day's range" in the detail sheet.
- No exclamation marks, no emoji, no celebratory wording, even for a pass.
- Titles 1 to 3 words. Anything longer moves one tap down.

## 7. Consistency pass
After regenerating, make every frame use the same header, tab bar, spacing scale, chip shapes and type scale. List any frame that deviates and fix it.
