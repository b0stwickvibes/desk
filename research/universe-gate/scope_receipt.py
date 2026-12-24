"""Receipt for venue scope, NextShares, session sequence and liquidity inputs. Invented rows, calendars and bars only."""
import gate, test_gate as t
wrong = n = 0
def show(name, got, ok):
    global wrong, n
    n += 1; wrong += not ok; print(f"  {name:46} {got}{'' if ok else '   <-- WRONG'}")
print("AFTER. shipped calendars:", gate.CALENDARS)
print("scope label:", gate.SCOPE)
print("\n[scope]")
for k, (r, state, why) in t.SCOPE_ROWS.items():
    c = gate.classify([r])[0]; show(k, f"{c['state']} - {c['reason']}", (c["state"], c["reason"]) == (state, why))
print("\n[calendar] liquidity screen, clean bars")
for k in t.BAD_CALENDARS:
    try: t.calendar_case(k); show(k, "ACCEPTED", False)
    except gate.Reject as e: show(k, f"REJECTED - {e}", True)
gate.CALENDARS = {"synthetic": t.CAL}
r = t.scr([t.nm("X")], t.daily("X")); print("\n[valid window] state", r["states"]["X"], "sessions", *(d.strftime("%m-%d") for d in r["sessions"]))
print("\n[daily bars] one clean name plus one faulty name, both with perfect opening bars")
for k in t.BAD_DAILY:
    r, c = t.bad_daily(k)
    show(k, f"{r['states']['BAD']}, counted {c['counted']}/{c['denominator']} passed {c['passed']} - {r['faults'].get('BAD')}",
         (r["states"]["BAD"], c["counted"], c["denominator"], c["passed"]) == ("UNRESOLVED", 1, 2, False))
print("\n[bars from the session or later]")
for k, v in t.LATE.items():
    try: t.one(t.daily("X") + [dict(t.daily("X")[0], **v)]); show(k, "ACCEPTED", False)
    except gate.Reject as e: show(k, f"DAY REJECTED - {e}", True)
print(f"\n{n} cases, {wrong} wrongly handled")
