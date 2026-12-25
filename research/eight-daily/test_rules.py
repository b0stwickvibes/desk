import copy, unittest
from datetime import date
from unittest import mock
import numpy as np
import recheck, rules as r, synth
def market(days, raw): return r.Market(days, {n: r.series(*v, days, n) for n, v in raw.items()})
DAYS, RAW = synth.make(1); M = market(DAYS, RAW); SPAN = lambda k: (r.P["start"][k], r.P["end_a"])
FIELDS = ("open_price", "close_price", "high_price", "low_price")

class Inputs(unittest.TestCase):
    def test_bad_feeds(self):
        def dup(x): x["bars"].append(x["bars"][-1])
        def order(x): x["bars"][5]["high_price"] = "1"
        def nan(x): x["bars"][5]["open_price"] = "nan"
        def many(x): [b.update(interpolated=True) for b in x["bars"][100:300]]
        def sym(x): x["symbol"] = "ZZZ"
        def five(x): x["interval"] = "5minute"
        def jump(x): [b.update({k: f"{float(b[k]) * 1.02:.6f}" for k in FIELDS}) for b in x["bars"][700:]]
        for f in (dup, order, nan, many, sym, five, jump):
            with self.subTest(f.__name__):
                s = copy.deepcopy(RAW["XLB"][0]); f(s)
                with self.assertRaises(r.Bad): r.series(s, RAW["XLB"][1], DAYS, "XLB")
    def test_payouts(self):
        for n in ("SPY", "XLB"):
            o, c, d = r.series(*RAW[n], DAYS, n); e = np.flatnonzero(d); np.testing.assert_array_equal(e, np.arange(40, len(DAYS), 63)); np.testing.assert_allclose(d[e] / c[e - 1], .005, atol=1e-4)
    def test_negative_payout(self):
        a = copy.deepcopy(RAW["XLB"][1]); [b.update({k: f"{float(b[k]) + 5:.6f}" for k in FIELDS}) for b in a["bars"][:700]]
        with self.assertRaisesRegex(r.Bad, "below zero"): r.series(RAW["XLB"][0], a, DAYS, "XLB")
    def test_filler_and_real_zero_volume(self):
        s = copy.deepcopy(RAW["XLB"][0]); s["bars"][300]["volume"] = 0; s["bars"][301].update(volume=0, high_price="50", low_price="50", open_price="50", close_price="50"); s["bars"][302]["interpolated"] = True
        c = r.series(s, RAW["XLB"][1], DAYS, "XLB")[1]; self.assertEqual(list(np.isnan(c[299:304])), [False, False, True, True, False])

class Money(unittest.TestCase):
    def test_leg_and_charges(self):
        T = 30; z = lambda: [np.full(T, 100.), np.full(T, 100.), np.zeros(T)]; a, b, e = z(), z(), z(); a[2][5] = 1; a[2][3] = 7; a[1][8] = 102; b[1][8] = np.nan; e[2][6] = np.nan
        x = r.Market(DAYS[:T], dict(SPY=a, TLT=b, EWA=e)); L = x.legs(3, 8)[None]; go = lambda **w: r.pnl(r.book(**w)[None], L)[0]
        self.assertAlmostEqual(go(SPY=1.), .03 - .0004); self.assertAlmostEqual(go(SPY=-1.), -.03 - .0004); self.assertAlmostEqual(go(TLT=1.), -.1004); self.assertAlmostEqual(go(TLT=-1.), -.1004); self.assertTrue(np.isnan(go(EWA=1.))); self.assertAlmostEqual(r.pnl(r.book(EWA=1.)[None], x.legs(7, 8)[None])[0], -.001)
        self.assertTrue(np.isnan(x.grow(["EWA"], 3, 8)[0])); self.assertAlmostEqual(x.grow(["SPY"], 3, 8)[0], np.log(1.01 * 1.02))
    def test_t_allows_for_overlap(self):
        x = np.repeat(np.random.default_rng(1).normal(.1, 1, 200), 5); self.assertLess(r.tstat(x), .65 * x.mean() / x.std() * 1000 ** .5)

class Rules(unittest.TestCase):
    def test_nothing_after_entry_is_used(self):
        for k, f in r.RULES.items():
            E = [e for e in f(M) if e[2] is not None]; g = np.random.default_rng(3)
            for q in (len(E) // 2, len(E) - 2):
                i, j, w = E[q]; x = copy.copy(M); x = r.Market(DAYS, {n: tuple(np.concatenate([v[:i], v[i:] * g.uniform(.5, 2, len(v) - i)]) for v in (M.O[:, a], M.C[:, a], M.D[:, a])) for n, a in r.AT.items()})
                got = [e for e in f(x) if e[0] == i][0]; self.assertEqual(got[1], j); np.testing.assert_array_equal(got[2], w, k)
    def test_dates(self):
        for i, j, _ in r.R3(M): self.assertEqual(j - i, 4); self.assertTrue(j + 1 == len(DAYS) or DAYS[j + 1][:7] != DAYS[j][:7])
        E = list(r.R5(M)); self.assertEqual(len(E), 19 * 12)
        for i, j, _ in E: self.assertLessEqual(j - i, 4); self.assertTrue(date.fromisoformat(DAYS[i]).isocalendar()[:2] == date.fromisoformat(DAYS[j]).isocalendar()[:2])
    def test_second_version_agrees(self):
        days, raw = synth.make(7); g = np.random.default_rng(1)
        for n in r.NAMES[1:]:
            for i in g.integers(1, len(days), 25): raw[n][0]["bars"][i]["interpolated"] = True
        for n, at in (("EWA", 2000), ("XLK", 2500), ("GLD", 3000)):
            for b in raw[n][1]["bars"][:at]: b.update({q: f"{float(b[q]) - 12:.6f}" for q in FIELDS})
        for n, at in (("EWT", 900), ("DBC", 1100), ("HYG", 1100)): raw[n] = tuple(dict(x, bars=x["bars"][at:]) for x in raw[n])
        x, B = market(days, raw), recheck.Book(raw, days)
        for k in r.RULES:
            when, W, R = r.trades(x, k, SPAN(k)); p = r.pnl(W, R); ok = np.isfinite(p); o = recheck.trades(B, k, SPAN(k))
            self.assertGreater(len(o), 100); self.assertEqual([(days[a], days[b]) for a, b in when[ok]], [q[:2] for q in o], k); np.testing.assert_allclose(p[ok], [q[2] for q in o], atol=1e-10, err_msg=k)

class Verdicts(unittest.TestCase):
    def go(self, x, exam=False, fake=-1., **k):
        n = len(x); W = np.tile(r.book(SPY=1.), (n, 1)); R = np.zeros((n, len(r.NAMES))); R[:, 0] = x; i = np.linspace(600, len(DAYS) - 10, n).astype(int)
        with mock.patch.object(r, "trades", lambda *a: (np.c_[i, i + 4], W, R)), mock.patch.object(r, "placebo", lambda *a: np.full(400, fake)), mock.patch.dict(r.P, k): return r.judge(M, "R5", SPAN("R5"), exam)
    def test_each_gate(self):
        g = np.random.default_rng(2); x = .006 + g.normal(0, .01, 200); ok = self.go(x); self.assertEqual(ok["verdict"], "PASS TO EXAM", ok); self.assertAlmostEqual(ok["gross_pct"] - ok["net_pct"], .04); self.assertAlmostEqual(ok["gross_pct"] - ok["stress_pct"], .08)
        fails = lambda q: [k for k, v in q["checks"].items() if not v]
        self.assertEqual(fails(self.go(x, min_t=50)), ["after_costs"]); self.assertEqual(fails(self.go(x, fake=1.)), ["beats_wrong_timing"]); self.assertEqual(self.go(x[:99])["verdict"], "NOT ENOUGH TRADES")
        self.assertIn("double_costs", fails(self.go(x - x.mean() + .0006, min_t=0)))
        y = x.copy(); y[:100] -= y[:100].mean() + .001; y[100:] += .02; self.assertEqual(fails(self.go(y)), ["both_halves"]); y = x.copy(); y[-62:] -= y[-62:].mean() + .001; y[100:138] += .02; q = self.go(y); self.assertEqual(fails(q), ["last_five_years"], q)
        y = np.full(200, .0001); y[[5, 45, 85, 125, 195]] = 1.; self.assertIn("without_best5", fails(self.go(y, min_t=0)))
    def test_exam(self):
        x = .006 + np.random.default_rng(2).normal(0, .01, 45); self.assertEqual(self.go(x, True)["verdict"], "SURVIVES"); self.assertEqual(self.go(x[:39], True)["verdict"], "NOT ENOUGH TRADES"); self.assertEqual(self.go(-x, True)["verdict"], "FAIL")
    def test_blind_shows_no_result(self): self.assertEqual(set(r.judge(M, "R5", SPAN("R5"), blind=True)), {"rule", "events", "first", "noise_pct"})
    def test_placebo_breaks_timing(self):
        for k in ("R3", "R5"):
            days, raw = synth.make(11, k); x = market(days, raw); q = r.judge(x, k, SPAN(k)); self.assertEqual(q["verdict"], "PASS TO EXAM", q); self.assertLess(q["placebo_avg_pct"], q["net_pct"] / 2)
    def test_steady_drift_is_not_timing(self):
        x = copy.copy(M); d = {n: (M.O[:, a], M.C[:, a], M.D[:, a]) for n, a in r.AT.items()}; f = np.exp(.0015 * np.arange(len(DAYS))); d["TLT"] = tuple(v * f for v in d["TLT"]); q = r.judge(r.Market(DAYS, d), "R3", SPAN("R3")); self.assertGreater(q["net_pct"], .3); self.assertEqual(q["verdict"], "FAIL")
if __name__ == "__main__": unittest.main()
