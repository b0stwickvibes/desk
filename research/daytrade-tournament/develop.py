import json
from pathlib import Path
import lib
A, B, START = "2016-01-04", "2021-12-22", "2016-05-02"
days, S = lib.build(lib.fetch(A, B, "dev.pkl"), A, B)
keep, P, rows = days >= START, lib.positions(S), []
for r in P:
    s, _ = lib.score(r, P[r], S, keep)
    s["eligible"] = bool(s["t"] >= 2 and s["above_p95"] and s["half1_bp"] > 0 and s["half2_bp"] > 0
                         and (r == "R-LS" or (s["spy_bp"] > 0 and s["qqq_bp"] > 0)))
    rows.append(s)
rows.sort(key=lambda s: -s["t"])
win = next((s["rule"] for s in rows if s["eligible"]), None)
print(f"DEVELOPMENT {days[keep][0].date()} .. {days[keep][-1].date()}  (choosing only, not a result)")
for s in rows:
    print("{rule:6} net {net_bp:6.2f}bp gross {gross_bp:6.2f}bp t {t:5.2f} shift {shift_pctile:5.1f} halves {half1_bp:5.2f}/{half2_bp:5.2f} SPY {spy_bp:5.2f} QQQ {qqq_bp:5.2f} active {active:.0%} eligible {eligible}".format(**s))
print("WINNER:", win or "NONE - STOP, exam stays unopened")
(Path(__file__).parent / "development.json").write_text(json.dumps(dict(winner=win, rules=rows), indent=1) + "\n")
