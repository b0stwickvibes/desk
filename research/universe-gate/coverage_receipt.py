"""Negative-case receipt. Invented bars only. One clean name plus one faulty name, so the right answer is always 1 of 2."""
import gate, test_gate as t
print("AFTER: bare set of names")
try: print(t.cover({"AAA": "LIQUID", "BBB": "LIQUID"}, {"AAA", "BBB"}))
except gate.Reject as e: print("  REJECTED -", e)
r = t.cover({"GOOD": "LIQUID"}, t.opening("GOOD")); print(f"clean control: counted {r['counted']}/{r['denominator']} passed {r['passed']}\n")
wrong = 0
for name in t.BAD:
    r = t.bad_case(name); ok = (r["counted"], r["denominator"], r["passed"], set(r["faults"])) == (1, 2, False, {"BAD"}); wrong += not ok
    print(f"{name:34} counted {r['counted']}/{r['denominator']} passed {r['passed']!s:5} reason: {r['faults'].get('BAD')}{'' if ok else '   <-- WRONG'}")
print(f"\n{len(t.BAD)} faulty cases, {wrong} wrongly handled")
