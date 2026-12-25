import sys, numpy as np, synth, runup as r
from multiprocessing import Pool
def load(days, raw): return {k: r.series(*v, days, k) for k, v in raw.items() if k != "SPY"}, r.series(*raw["SPY"], days, "SPY", True)
def one(a):
    s, kw, dr = a; days, raw = synth.make(s, **kw); d, spy = load(days, raw); x = r.run(d, spy, days, r.P["period_a"]["events"], dr); return x
WEAK = [("actual instead of expected date", 'days=P["repeat_days"]', "days=0"), ("filler bars accepted", 'b.get("interpolated") or ', ""), ("empty days accepted", ' or b["volume"] <= 0: continue', ": continue"), ("large payouts credited", "* ref else np.nan", "* ref else step"), ("SPY read like a stock", "ref * (1 - last / q[i]) if hedge else last - q[i]", "0. if hedge else last - q[i]"), ("dividend inside the hold ignored", "+ div[i + 1:j + 1].sum()", ""), ("exit on the ex-date", "return leg(s, k - A, k - B) - leg(spy, k - A, k - B)", "return leg(s, k - A, k) - leg(spy, k - A, k)"),
 ("hedge dropped", "- leg(spy, k - A, k - B)", ""), ("missing exit dropped", 'P["missing_exit_charge"] if np.isnan(c[j])', "np.nan if np.isnan(c[j])"), ("one-time payouts kept", 'if div[i] <= P["max_regular_yield"] * (prev[i] if np.isfinite(prev[i]) else c[i])', ""), ("irregular payers kept", 'not P["min_paid"] <= paid <= P["max_paid"] or ', ""),
 ("costs one way only", "cost = 2 *", "cost = 1 *"), ("events treated as independent", "z = np.bincount(wk - wk.min(), x - x.mean())", "z = x - x.mean()"), ("power gate off", 'mde > P["max_mde"]', "False"), ("t gate off", 't >= P["exam_min_t" if exam else "min_t"]', "True"), ("own-weeks gate off", '(exam or xt >= P["min_excess_t"])', "True"),
 ("random-date gate off", 'draws >= 40 and r["placebo_pct"] > P["min_placebo_pct"]', "True"), ("stress gate off", 'stress=r["stress_pct"] > 0', "stress=True"), ("steadiness gate off", 'steady=min(r["half1_pct"], r["half2_pct"], r["without_best_pct"]) > 0', "steady=True"),
 ("duplicate days accepted", 'if d in out: raise Bad("duplicate day")', ""), ("price order ignored", 'if not l - 1e-6 <= min(o, c) <= max(o, c) <= h + 1e-6: raise Bad("price order")', ""), ("wrong symbol accepted", 'raw.get("symbol") != sym or ', ""), ("thin history accepted", 'if np.isnan(c).mean() > P["max_missing_bars"]: raise Bad("too many missing days")', "")]

def weak(a):
    import shutil, subprocess, tempfile
    from pathlib import Path
    H = Path(__file__).parent; name, old, new = a; src = (H / "runup.py").read_text()
    if src.count(old) != 1: return name, f"NOT APPLIED {src.count(old)}"
    with tempfile.TemporaryDirectory() as t:
        for f in ("protocol.json", "synth.py", "recheck.py", "test_runup.py"): shutil.copy(H / f, t)
        (Path(t) / "runup.py").write_text(src.replace(old, new)); e = subprocess.run([sys.executable, "-B", "-m", "unittest", "-f", "test_runup"], cwd=t, capture_output=True, text=True)
    return name, "caught" if e.returncode and "FAIL" in e.stderr and "_FailedTest" not in e.stderr else "MISSED"

CASES = [("nothing planted", {}, 60), ("stocks steadily beat the market by 8% a year", dict(drift=.08), 60), ("run-up 0.3%", dict(run_up=.003), 24), ("run-up 0.5%", dict(run_up=.005), 24), ("run-up 0.8%", dict(run_up=.008), 24)]
if __name__ == "__main__":
    if sys.argv[1:] == ["weaken"]:
        with Pool(4) as p: R = p.map(weak, WEAK, 1)
        print(f"WEAKENED COPIES: {sum(v == 'caught' for _, v in R)} of {len(R)} caught"); [print(" ", v, "-", k) for k, v in R]; sys.exit()
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    with Pool(4) as p:
        for name, kw, m in CASES:
            m = m * n // 100; R = p.map(one, [(i, kw, 40) for i in range(m)], 1); f = lambda k: np.mean([x[k] for x in R if k in x])
            print(f"{name:46} events {f('events'):6.0f} mde {f('mde_pct'):.2f}% net {f('net_pct'):6.2f}% t {f('t'):5.2f} excess {f('excess_pct'):5.2f}% PASS {sum(x['verdict'] == 'PASS TO EXAM' for x in R)}/{m}", flush=True)
