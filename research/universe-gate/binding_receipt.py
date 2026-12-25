"""Receipt for byte binding, acquisition window and footer clock. Invented files, headers and clock authority only."""
import gate, test_gate as t
gate.CALENDARS = {"synthetic": t.CAL}
print("shipped clock authorities:", gate.CLOCK_AUTHORITIES)
try: t.run(); print("valid day with shipped code: ACCEPTED   <-- WRONG")
except gate.Reject as e: print("valid synthetic day, shipped code: REJECTED -", e)
gate.CLOCK_AUTHORITIES = dict(t.SYNTH)
d = t.run(); print("valid synthetic day, invented authority: ACCEPTED,", len(d["rows"]), "rows, Last-Modified", d["last_modified"])
wrong = 0
for g in ("bytes", "swap", "clock", "window", "other"):
    print(f"\n[{g}]")
    for name, (group, k, _) in t.DAYS.items():
        if group != g: continue
        try: t.run(**k); wrong += 1; print(f"  {name:38} ACCEPTED   <-- WRONG")
        except gate.Reject as e: print(f"  {name:38} REJECTED - {e}")
print(f"\n{len(t.DAYS)} bad days, {wrong} wrongly accepted")
