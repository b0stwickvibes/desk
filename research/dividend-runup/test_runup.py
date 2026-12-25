import copy, unittest
from datetime import date
from unittest import mock
import numpy as np
import recheck, runup as r, synth
SPAN = r.P["period_a"]["events"]
def load(days, raw): return {k: r.series(*v, days, k) for k, v in raw.items() if k != "SPY"}, r.series(*raw["SPY"], days, "SPY", True)
def flat(T=60, p=100.): return np.full(T, p), np.full(T, p), np.zeros(T)

class Inputs(unittest.TestCase):
    def test_bad_feeds(self):
        days, raw = synth.make(1, 1); s, a = raw["S00"]; r.series(s, a, days, "S00")
        def dup(x): x["bars"].append(x["bars"][-1])
        def order(x): x["bars"][5]["high_price"] = "1"
        def nan(x): x["bars"][5]["open_price"] = "nan"
        def many(x): [b.update(interpolated=True) for b in x["bars"][:30]]
        def early(x): x["bars"][0]["begins_at"] = "2015-12-31T00:00:00Z"
        def sym(x): x["symbol"] = "S01"
        def five(x): x["interval"] = "5minute"
        def pct(x): [b.update({k: f"{float(b[k]) * 1.01:.4f}" for k in ("open_price", "close_price", "high_price", "low_price")}) for b in x["bars"][:700]]
        for f in (dup, order, nan, many, early, sym, five, pct):
            with self.subTest(f.__name__):
                x = copy.deepcopy(s); f(x)
                with self.assertRaises(r.Bad): r.series(x, a, days, "S00")
    def test_dividends_recovered(self):
        days, raw = synth.make(2, 1); _, _, div = r.series(*raw["S00"], days, "S00"); self.assertGreater((div > 0).sum(), 20); self.assertTrue(((div[div > 0] > .1) & (div[div > 0] < 5)).all())

    def test_spy_percentage_feed(self):
        days, raw = synth.make(2, 1); _, _, div = r.series(*raw["SPY"], days, "SPY", True); c = r.series(*raw["SPY"], days, "SPY", True)[1]; e = np.flatnonzero(div); self.assertGreater(len(e), 20); np.testing.assert_allclose(div[e] / c[e - 1], .004, atol=2e-4)
        with self.assertRaises(r.Bad): r.series(*raw["SPY"], days, "SPY")
        s, a = copy.deepcopy(raw["SPY"]); a["bars"][400]["open_price"] = a["bars"][400]["close_price"]; np.testing.assert_array_equal(r.series(s, a, days, "SPY", True)[2], div)
        with self.assertRaises(r.Bad): r.series(*raw["S00"], days, "S00", True)
    def test_large_payout_blocks_any_hold_across_it(self):
        days, raw = synth.make(2, 1); s, a = copy.deepcopy(raw["S00"])
        for b in a["bars"][:700]: b.update({k: f"{float(b[k]) - 9:.6f}" for k in ("open_price", "close_price", "high_price", "low_price")})
        x = r.series(s, a, days, "S00"); self.assertTrue(np.isnan(r.leg(x, 695, 704))); self.assertTrue(np.isfinite(r.leg(x, 700, 709))); self.assertTrue(np.isfinite(r.leg(x, 690, 699))); self.assertNotIn(700, [i for i in np.flatnonzero(x[2]) if x[2][i] > 0])
    def test_empty_day_is_missing(self):
        days, raw = synth.make(2, 1); s, a = copy.deepcopy(raw["S00"]); s["bars"][300]["volume"] = 0; self.assertTrue(np.isnan(r.series(s, a, days, "S00")[1][300]))

class Rule(unittest.TestCase):
    def test_leg(self):
        o, c, d = flat(); o[10], c[19], d[15], d[10] = 100, 101, 1, 7; self.assertAlmostEqual(r.leg((o, c, d), 10, 19), .02)
        c[19] = np.nan; self.assertEqual(r.leg((o, c, d), 10, 19), -.10); o[10] = np.nan; self.assertTrue(np.isnan(r.leg((o, c, d), 10, 19)))
        o, c, d = flat(); c[29] = 103; c[30] = 50; spy = flat(); spy[1][29] = 101; self.assertAlmostEqual(r.hedged((o, c, d), spy, 30), .02)
    def test_expected_dates_use_last_year_only(self):
        days, raw = synth.make(3, 1); s = r.series(*raw["S00"], days, "S00"); ev = r.events(*s, days, SPAN); self.assertGreater(len(ev), 15)
        ex = [i for i in np.flatnonzero(s[2])]
        for k in ev: self.assertTrue(any(0 <= (date.fromisoformat(days[k]) - date.fromisoformat(days[i])).days - 364 <= 6 for i in ex))
        for k in ev[3:]:                                                # wreck everything from entry on: the event must not move
            o, c, d = (v.copy() for v in s); cut = k - r.A; g = np.random.default_rng(k); o[cut:] *= g.uniform(.5, 2, len(o) - cut); c[cut:] *= g.uniform(.5, 2, len(o) - cut); d[cut:] = 0
            self.assertIn(k, r.events(o, c, d, days, SPAN))
    def test_odd_payers_skipped(self):
        days = synth.calendar(); o, c, d = flat(len(days)); d[[50, 180]] = 1; self.assertEqual(r.events(o, c, d, days, SPAN), [])
        d[:] = 0; d[20::65] = 1; n = len(r.events(o, c, d, days, SPAN)); d[45] = 9; d[1:900:21] += 0; self.assertEqual(len(r.events(o, c, d, days, SPAN)), n)
        d[:] = 0; d[5::21] = 1; self.assertEqual(r.events(o, c, d, days, SPAN), [])
    def test_same_week_events_are_not_independent(self):
        days = synth.calendar(); g = np.random.default_rng(1); w = np.repeat(np.arange(100) * 5, 20); x = np.repeat(g.normal(.1, 1, 100), 20); t, _ = r.tstat(x, w, days); self.assertLess(abs(t), abs(x.mean() / x.std() * 2000 ** .5) / 2.5)
    def test_second_implementation_agrees(self):
        days, raw = synth.make(5, 12, run_up=.005); g = np.random.default_rng(1)
        for k in list(raw)[1:]:
            for i in g.integers(300, 1500, 8): raw[k][0]["bars"][i]["interpolated"] = True
            for b in raw[k][1]["bars"][:700 + 13 * len(k) + int(k[1:])]: b.update({q: f"{float(b[q]) - 20:.6f}" for q in ("open_price", "close_price", "high_price", "low_price")})
        data, spy = load(days, raw); mine = [(n, days[k], r.hedged(s, spy, k) - .0012) for n, s in data.items() for k in r.events(*s, days, SPAN)]; mine = [m for m in mine if np.isfinite(m[2])]; other = recheck.trades(raw, days, SPAN)
        self.assertGreater(len(other), 180); self.assertEqual([m[:2] for m in mine], [m[:2] for m in other]); np.testing.assert_allclose([m[2] for m in mine], [m[2] for m in other], atol=1e-9)

class Verdicts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.days, raw = synth.make(6, run_up=.01); cls.data, cls.spy = load(cls.days, raw); cls.good = r.run(cls.data, cls.spy, cls.days, SPAN, 40)
    def go(self, **k):
        d = k.pop("draws", 40)
        with mock.patch.dict(r.P, k): return r.run(self.data, self.spy, self.days, SPAN, d)
    def test_pass_and_each_gate(self):
        self.assertEqual(self.good["verdict"], "PASS TO EXAM", self.good); self.assertAlmostEqual(self.good["gross_pct"] - self.good["net_pct"], .12); self.assertAlmostEqual(self.good["gross_pct"] - self.good["stress_pct"], .24)
        for k in (dict(min_t=99), dict(min_excess_t=99), dict(min_placebo_pct=100), dict(draws=0), dict(stress_multiple=50)): self.assertEqual(self.go(**k)["verdict"], "FAIL", k)
    def test_steady(self):
        d = {n: tuple(v.copy() for v in s) for n, s in self.data.items()}; mid = 960
        for s in d.values():
            f = np.ones(len(s[0])); f[mid:] = np.exp(-.0012 * np.arange(len(f) - mid)); s[0][:] *= f; s[1][:] *= f
        self.assertFalse(r.run(d, self.spy, self.days, SPAN, 40)["checks"]["steady"])
    def test_blind_gates_stop_before_event_returns(self):
        real = r.hedged
        def guard(s, spy, k):
            if k in self.ev.get(id(s[0]), ()): raise AssertionError("event return read")
            return real(s, spy, k)
        self.ev = {id(s[0]): set(r.events(*s, self.days, SPAN)) for s in self.data.values()}
        for k in (dict(min_stocks=999), dict(min_events=99999), dict(max_mde=1e-6)):
            with mock.patch.object(r, "hedged", guard): self.assertEqual(self.go(**k)["verdict"], "DATA INSUFFICIENT")
    def test_exam(self): self.assertEqual(r.run(self.data, self.spy, self.days, SPAN, 0, exam=True)["verdict"], "SURVIVES")
if __name__ == "__main__": unittest.main()
