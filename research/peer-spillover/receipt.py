"""Synthetic receipt for PS-1. Usage: python3 receipt.py [markets|weaken]. No network, no real prices."""
import os, sys
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1"); sys.dont_write_bytecode = True
import shutil, subprocess, tempfile
from multiprocessing import Pool
from pathlib import Path
from unittest import mock
import numpy as np
import spill as s, world
HERE, DRAWS = Path(__file__).parent, 40
LEAK = dict(SIG=89, ENTRY=0)
CASES = [("nothing planted", {}, 200, {}), ("shared market move, 100% carries on", dict(market=1.), 200, {}), ("sector-wide move, 40% carries on", dict(sector=.4), 60, {}), ("sector-wide move, 100% carries on", dict(sector=1.), 40, {}),
         ("peers copy 5% of leader's move", dict(spill=.05), 40, {}), ("peers copy 10%", dict(spill=.10), 40, {}), ("peers copy 15%", dict(spill=.15), 40, {}), ("peers copy 20%", dict(spill=.20), 24, {}), ("LEAKY CLOCK, nothing planted", {}, 24, LEAK)]

def naive(x):
    """The tempting version: raw 2-sigma leader, raw peer return, no market adjustment, no hedge."""
    sig = np.array([s.signal(d) for d in x]); fut = np.array([s.later(d) for d in x]); out = []
    for i in range(s.WARM, len(x)):
        z = sig[i] / np.sqrt((sig[i - s.WARM:i] ** 2).mean(0)); y = []
        for k in range(3):
            own = np.flatnonzero(s.SECTOR == k); j = own[np.abs(z[own]).argmax()]
            if abs(z[j]) >= s.Z: y.append(np.sign(z[j]) * fut[i, own[own != j]].mean() * 1e4)
        if y: out.append(np.mean(y))
    return np.mean(out), s.nw_t(out)

def one(a):
    seed, kw, clock = a; x = list(world.world(1000 + seed, **kw)); n = naive(x) if not clock else (np.nan, np.nan)
    with mock.patch.multiple(s, **(clock or dict(ENTRY=s.ENTRY))):
        r = s.study(x)
        if "gates" not in r: return (np.nan,) * 5 + n + (0, 0)
        first = all(v for g, v in r["gates"].items() if g != "real_peers"); full = first and s.study(x, DRAWS)["verdict"] == "PASS TO EXAM"
    return (r["gross"], r["net"], r["t"], r["excess"], r["blind"]["mde_bp"]) + n + (first, full)

def markets():
    print(f"INVENTED MARKETS, 820 sessions each. Made-up-group check uses {DRAWS} draws here (1,000 in a real run).")
    print(f"{'what was planted':37} runs  gross    net     t  excess   PASS | simple version: gross  t>=3")
    with Pool(4) as p:
        for name, kw, n, clock in CASES:
            R = np.array(p.map(one, [(i, kw, clock) for i in range(n)], 1), float); m = np.nanmean(R[:, :6], 0) if not clock else np.r_[np.nanmean(R[:, :5], 0), np.nan]
            print(f"{name:37} {n:4} {m[0]:6.2f} {m[1]:6.2f} {m[2]:5.2f} {m[3]:7.2f} {int(R[:, 8].sum()):4}/{n:<3}" + ("" if clock else f"| {m[5]:20.2f} {int((R[:, 6] >= 3).sum()):4}/{n}"), flush=True)

WEAK = [("future returns kept in history too early", "for i, r in enumerate(sig):\n", "for i, r in enumerate(sig):\n        if r is not None and np.isfinite(fut[i]).all(): hist = (hist + [i])[-WARM:]\n"),
 ("signal window runs past 10:00", "SIG, ENTRY, EXIT = 0, 29, 31, 90", "SIG, ENTRY, EXIT = 0, 45, 31, 90"), ("entry one minute early", "0, 29, 31, 90", "0, 29, 30, 90"), ("exit late signal bar", "day[:, EXIT, 0]", "day[:, EXIT - 1, 0]"),
 ("market not removed", "b = slope(hr[:, own], m)", "b = 0 * slope(hr[:, own], m)"), ("mean instead of median market", "np.median(r[oth])", "r[oth].mean()"), ("sector-wide moves allowed", "if big.sum() != 1", "if big.sum() < 1"),
 ("hedge dropped", 'e["B"] * f[e["others"]].mean()', '0 * f[e["others"]].mean()'), ("leader traded as its own peer", "keep = np.arange(6) != j", "keep = np.arange(6) != (j + 1) % 6"), ("quiet days not matched", "np.lexsort((-quiet, far))[:NEAR]", "np.arange(NEAR)"),
 ("noisy days used as quiet", "~(np.abs(D / s) >= Z).any(1)", "np.ones(len(D), bool)"), ("costs charged once", "2 * c * rows", "c * rows"), ("missing exit dropped to zero", '-P["unresolved_charge_bp"] if miss', "0. if miss"),
 ("same-day events counted twice", "return np.array([col[d == u].mean() for u in np.unique(d)])", "return col"), ("lag correction removed", "for l in range(1, LAGS + 1): v +=", "for l in range(1, 1): v +="),
 ("power gate removed", ' and mde <= P["max_mde_bp"]', ""), ("coverage gate removed", 'usable >= P["min_usable"] * scheduled and ', ""), ("event-count gate removed", 'n >= P["min_event_dates"] and ', ""), ("per-sector gate removed", 'min(per) >= P["min_events_per_sector"] and ', ""),
 ("t gate removed", ' and r["t"] >= P["min_t"]', ""), ("own-move gate removed", 'r["excess"] > 0 and r["excess_t"] >= P["min_excess_t"]', "True"), ("made-up-group gate removed", 'fake is not None and r["fake_pct"] > P["min_fake_pct"]', "True"), ("stress gate removed", 'stress=r["stress"] > 0, stable', "stress=True, stable"),
 ("stability gate removed", 'min(r["half1"], r["half2"], r["without_best"]) > 0', "True"), ("exam open without period A", 'if period_a.get("verdict") != "PASS TO EXAM" or period_a.get("draws", 0) < P["fake_draws"]', "if False"),
 ("duplicates accepted", 'if (s, k) in seen: raise Bad("duplicate bar")', ""), ("clockless time accepted", "t.tzinfo is None or ", ""), ("wrong date accepted", 'if t.date().isoformat() != day: raise Bad("bar from another date")', ""), ("infinite volume accepted", "or not math.isfinite(v) ", ""),
 ("price order ignored", 'if not l <= min(o, c) <= max(o, c) <= h: raise Bad("price order")', ""), ("missing open accepted", "gap[:, OPEN].any() or ", ""), ("early closes kept", 'if close == "16:00" and', "if"), ("SW-1 dates kept", 'and a not in P["sw1_dates_never_used"]', ""),
 ("unreviewed calendar accepted", 'if hashlib.sha256(calendar).hexdigest() not in P["calendar_receipts"]: raise Blocked("no reviewed exchange calendar")', "")]

def weak(a):
    name, old, new = a; src = (HERE / "spill.py").read_text()
    if src.count(old) != 1: return name, f"NOT APPLIED ({src.count(old)} matches)"
    with tempfile.TemporaryDirectory() as t:
        for f in ("protocol.json", "world.py", "recheck.py", "test_spill.py"): shutil.copy(HERE / f, t)
        (Path(t) / "spill.py").write_text(src.replace(old, new)); r = subprocess.run([sys.executable, "-B", "-m", "unittest", "-f", "test_spill"], cwd=t, capture_output=True, text=True)
    return name, "caught" if r.returncode and "FAIL" in r.stderr and "_FailedTest" not in r.stderr else "MISSED"

def weaken():
    with Pool(4) as p: R = p.map(weak, WEAK, 1)
    print(f"WEAKENED COPIES: {sum(v == 'caught' for _, v in R)} of {len(R)} caught by the tests")
    for n, v in R: print(f"  {v:8} {n}")

if __name__ == "__main__": dict(markets=markets, weaken=weaken)[sys.argv[1]]()
