"""Break rules.py one line at a time and confirm the tests notice."""
import shutil, subprocess, sys, tempfile
from multiprocessing import Pool
from pathlib import Path
H = Path(__file__).parent
WEAK = [("duplicate days accepted", 'if d in out: raise Bad("duplicate day")', "pass"), ("filler accepted", 'b.get("interpolated") or ', ""), ("price order ignored", 'if not l - 1e-6 <= min(o, c) <= max(o, c) <= h + 1e-6: raise Bad("price order")', "pass"), ("wrong symbol accepted", 'raw.get("symbol") != sym or ', ""), ("thin history accepted", 'raise Bad("too many missing days")', "pass"),
 ("negative payouts accepted", 'raise Bad("payout below zero on " + d)', "pass"), ("percentage feed read as dollars", "dollars = (gap < .0015).mean() > .9", "dollars = True"), ("large payouts credited", 'else np.nan\n        last', "else pay\n        last"), ("payouts ignored in a hold", " + self.D[i + 1:j + 1].sum(0)", ""), ("entry-day payout counted", "self.D[i + 1:j + 1]", "self.D[i:j + 1]"),
 ("missing exit profits a short", 'P["missing_exit_charge"] * np.abs(W)', 'P["missing_exit_charge"] * W'), ("costs one way", "- 2 * (np.abs(W) * RATE)", "- 1 * (np.abs(W) * RATE)"), ("overlap ignored in t", "v = z @ z + sum(", "v = z @ z + 0 * sum("), ("momentum sees the entry month", "M.months[m - 2][1]), 3", "M.months[m][1]), 3"), ("momentum buys losers", "M.grow(SEC, M.months[m - 13]", "-M.grow(SEC, M.months[m - 13]"),
 ("seasonality sees this year", "range(m - 12, 0, -12)", "range(m, 0, -12)"), ("month-end sees the hold", "a - 1, i - 1); s = np.sign(g[1] - g[0])", "a - 1, j); s = np.sign(g[1] - g[0])"), ("wrong options week", "15 <= date", "14 <= date"), ("pullback sees this week", "M.weeks[q - 2][1], M.weeks[q - 1][1]", "M.weeks[q - 1][1], M.weeks[q][1]"), ("credit sees entry day", "i - 11, i - 1)", "i - 10, i)"), ("trend sizing sees entry day", "max(i - 60, 0):i,", "max(i - 60, 0) + 1:i + 1,"),
 ("t gate off", 'r["t"] >= P["exam_min_t" if exam else "min_t"]', "True"), ("double-cost gate off", 'double_costs=r["stress_pct"] > 0', "double_costs=True"), ("wrong-timing gate off", 'r["placebo_pct"] >= P["min_placebo_pct"]', "True"), ("halves gate off", 'min(r["half1_pct"], r["half2_pct"]) > 0', "True"), ("recent gate off", 'last_five_years=r["recent_pct"] > 0', "last_five_years=True"), ("best-five gate off", 'without_best5=r["without_best5_pct"] > 0', "without_best5=True"), ("trade-count gate off", 'if n < P["exam_min_events" if exam else "min_events"]', "if False")]
def weak(a):
    name, old, new = a; src = (H / "rules.py").read_text()
    if src.count(old) != 1: return name, f"NOT APPLIED {src.count(old)}"
    with tempfile.TemporaryDirectory() as t:
        for f in ("protocol.json", "synth.py", "recheck.py", "test_rules.py"): shutil.copy(H / f, t)
        (Path(t) / "rules.py").write_text(src.replace(old, new)); e = subprocess.run([sys.executable, "-B", "-m", "unittest", "-f", "test_rules"], cwd=t, capture_output=True, text=True)
    return name, "caught" if e.returncode and ("FAIL:" in e.stderr or "rules.Bad" in e.stderr) else "MISSED " + e.stderr[-150:]
if __name__ == "__main__":
    with Pool(4) as p: R = p.map(weak, WEAK, 1)
    print(f"WEAKENED COPIES: {sum(v == 'caught' for _, v in R)} of {len(R)} caught"); [print(" ", v, "-", k) for k, v in R]
