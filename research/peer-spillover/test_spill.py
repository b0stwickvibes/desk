import hashlib, json, unittest
from datetime import datetime, timedelta, timezone
from unittest import mock
import numpy as np
import recheck, spill as s, world

def rows(day="2030-01-15"):
    t0 = datetime(2030, 1, 15, 14, 30, tzinfo=timezone.utc)
    return [(n, dict(t=(t0 + timedelta(minutes=k)).strftime("%Y-%m-%dT%H:%M:%SZ"), o=100., h=101., l=99., c=100.5, v=10)) for n in s.NAMES for k in range(s.BARS)]

class Inputs(unittest.TestCase):
    def test_clean_day(self):
        d = s.read_day("2030-01-15", rows()); self.assertFalse(np.isnan(d).any()); self.assertAlmostEqual(s.signal(d)[0], .005); self.assertEqual(s.later(d)[0], 0)
    def test_bad_rows_rejected(self):
        def ch(**k): return lambda r: r[0][1].update(k)
        cases = dict(nan=ch(c=float("nan")), inf=ch(v=float("inf")), zero=ch(o=0), text=ch(h="101"), true=ch(v=True), order=ch(h=100.2), missing=lambda r: r[0][1].pop("v"),
                     no_zone=ch(t="2030-01-15T14:30:00"), seconds=ch(t="2030-01-15T14:30:30Z"), hour_off=ch(t="2030-01-15T13:30:00Z"), late=ch(t="2030-01-15T16:01:00Z"),
                     other_date=ch(t="2030-01-16T14:30:00Z"), junk=ch(t="soon"), duplicate=lambda r: r.append(r[0]), stranger=lambda r: r.append(("SPY", r[0][1])))
        for name, f in cases.items():
            with self.subTest(name):
                r = rows(); f(r)
                with self.assertRaises(s.Bad): s.read_day("2030-01-15", r)
    def test_summer_clock(self):
        r = [(n, dict(b, t=(datetime.fromisoformat(b["t"].replace("Z", "+00:00")) + timedelta(days=181, hours=-1)).strftime("%Y-%m-%dT%H:%M:%SZ"))) for n, b in rows()]
        self.assertFalse(np.isnan(s.read_day("2030-07-15", r)).any())
    def test_gaps(self):
        for cut, ok in (([5], True), ([5, 9], False), ([0], False), ([29], False), ([31], True)):
            d = s.read_day("2030-01-15", rows()); d[3, cut] = np.nan; self.assertEqual(s.signal(d) is not None, ok, cut)
        self.assertTrue(np.isnan(s.later(d)[3])); self.assertIsNone(s.signal(s.read_day("2030-01-15", [])))
    def test_blocked_as_shipped(self):
        self.assertIsNone(s.P["authorized_source"]); self.assertEqual(s.P["calendar_receipts"], [])
        with self.assertRaises(s.Blocked): s.real_run()
        with self.assertRaises(s.Blocked): s.plan_dates(b"[]", "period_a")
    def test_dates(self):
        d, out = datetime(2021, 1, 4), []
        while d < datetime(2025, 1, 10):
            if d.weekday() < 5: out.append([d.strftime("%Y-%m-%d"), "13:00" if d.strftime("%Y-%m-%d") == "2022-11-25" else "16:00"])
            d += timedelta(days=1)
        def go(o):
            b = json.dumps(o).encode()
            with mock.patch.dict(s.P, calendar_receipts=[hashlib.sha256(b).hexdigest()]): return s.plan_dates(b, "period_a")
        got = go(out); self.assertEqual(got[60], "2021-12-23"); self.assertLessEqual(got[-1], "2024-12-31"); self.assertNotIn("2022-11-25", got)
        self.assertFalse(set(got) & set(s.P["sw1_dates_never_used"]))
        for bad in (out[::-1], out + out[-1:], out[-760:], out[:-60]):
            with self.assertRaises(s.Bad): go(bad)

class Timing(unittest.TestCase):
    def test_decisions_ignore_everything_from_ten(self):
        a = world.world(5, 90, spill=.1); b = a.copy(); b[-1][:, 30:] *= np.random.default_rng(1).uniform(.5, 2, (18, 61, 1))
        f = lambda x: [(i, e["leader"], e["g"], e["B"], tuple(e["base"])) for i, e in s.walk([s.signal(d) for d in x], np.array([s.later(d) for d in x])) if i == 89]
        k = 90
        while not f(a[:k]) and k > 61: k -= 1
        self.assertEqual(f(a), f(b))
        seen = 0
        for j in range(61, 90):                                         # every date in turn, not just the last
            c = a[:j + 1].copy(); c[-1][:, 30:] *= 1.7; g = lambda x: [(e["leader"], e["g"], e["B"], tuple(e["base"])) for i, e in s.walk([s.signal(d) for d in x], np.array([s.later(d) for d in x])) if i == j]
            u, v = g(a[:j + 1]), g(c); self.assertEqual(u, v); seen += len(u)
        self.assertGreater(seen, 5)
    def test_clocks(self):
        d = np.full((18, 91, 4), 100.); d[:, 29, 3] = 101; d[:, 31, 0] = 200; d[:, 90, 0] = 202
        self.assertAlmostEqual(s.signal(d)[0], .01); self.assertAlmostEqual(s.later(d)[0], .01)
    def test_a_leaky_clock_is_caught(self):
        """Signal read to 11:00 with entry at the open: pure noise then 'passes', and the check above catches it."""
        x = world.world(7); honest = s.study(list(x)); self.assertEqual(honest["verdict"], "FAIL"); self.assertLess(honest["t"], 2)
        with mock.patch.multiple(s, SIG=89, ENTRY=0):
            self.assertGreater(s.study(list(x))["t"], 3)
            g = lambda y: [(i, e["leader"], e["g"]) for i, e in s.walk([s.signal(d) for d in y], np.array([s.later(d) for d in y]))]
            y = x[:200].copy(); y[60:, :, 30:] *= np.random.default_rng(1).uniform(.98, 1.02, (140, 18, 61, 1)); self.assertNotEqual(g(x[:200]), g(y))

class Rule(unittest.TestCase):
    def setUp(self):
        g = np.random.default_rng(3); self.hr, self.hf = g.normal(0, .004, (60, 18)), g.normal(0, .004, (60, 18)); self.r = np.zeros(18)
    def test_leader(self):
        self.r[7] = .05; e, = s.decide(self.hr, self.hf, self.r); self.assertEqual((e["sector"], e["leader"], e["g"]), (1, 7, 1)); self.assertEqual(list(e["peers"]), [6, 8, 9, 10, 11]); self.assertEqual(len(e["others"]), 12)
        e, = s.decide(self.hr, self.hf, -self.r); self.assertEqual(e["g"], -1)
    def test_two_big_moves_is_no_event(self):
        self.r[[7, 9]] = .05; self.assertEqual(s.decide(self.hr, self.hf, self.r), [])
    def test_market_move_is_no_event(self):
        g = np.random.default_rng(4); m = g.normal(0, .01, 60); hr = m[:, None] * world.BETA + g.normal(0, .002, (60, 18)); self.assertEqual(s.decide(hr, self.hf, .03 * world.BETA), [])
    def test_one_wild_outsider_makes_no_event(self):
        self.r[7] = .5; self.assertEqual([e["sector"] for e in s.decide(self.hr, self.hf, self.r)], [1])
    def test_quiet_days_match_the_peers_own_move(self):
        self.r[7] = .05; e, = s.decide(self.hr, self.hf, self.r); self.assertEqual(len(e["base"]), 5)
        hf = self.hf.copy(); hf[:, 8] += .5 * self.hr[:, [6, 8, 9, 10, 11]].mean(1); r = self.r.copy(); r[[6, 8, 9, 10, 11]] = .004
        self.assertGreater(s.decide(self.hr, hf, r)[0]["base"].mean(), s.decide(self.hr, self.hf, r)[0]["base"].mean())
    def test_missing_exit_is_charged_not_dropped(self):
        x = world.world(9, 200); fut = np.array([s.later(d) for d in x]); ev = s.walk([s.signal(d) for d in x], fut); i = ev[0][0]; fut[i, 0] = np.nan
        w = s.outcomes(ev, fut); self.assertEqual(w[0, 2], -100); self.assertEqual(w[0, 5], 1); self.assertEqual(len(w), len(ev))
        y = x.copy(); y[i][0, 90] = np.nan; self.assertIn(i, {q for q, _ in s.walk([s.signal(d) for d in y], np.array([s.later(d) for d in y]))})
    def test_costs(self):
        w = np.array([[i, i % 3, 10, 5, 2, 0] for i in range(40)], float) + np.r_[0, 0, 1, 0, 0, 0] * np.random.default_rng(1).normal(0, .1, (40, 1)); r = s.score(w, 40)
        self.assertAlmostEqual(r["gross"] - r["net"], 8); self.assertAlmostEqual(r["gross"] - r["stress"], 12)
    def test_same_day_events_count_once(self):
        w = np.array([[1, 0, 10, 0, 1, 0], [1, 1, 20, 0, 1, 0], [2, 0, 30, 0, 1, 0]], float); self.assertEqual(list(s.daily(w, w[:, 2])), [15, 30])
    def test_every_gate_is_required(self):
        x = list(world.world(2, spill=.2)); f, sig = np.array([s.later(d) for d in x]), [s.signal(d) for d in x]; made = s.fakes(sig, f, 40, 1)   # drawn once, reused below
        p = mock.patch.object(s, "fakes", return_value=made); p.start(); self.addCleanup(p.stop); r = s.study(x, 40, 1); self.assertEqual(r["verdict"], "PASS TO EXAM", r)
        self.assertEqual(s.study(x)["verdict"], "FAIL")                 # no fake-group check, no pass
        for k, v in dict(min_t=99, min_excess_t=99, min_fake_pct=100, stress_bp_side=99).items():
            with mock.patch.dict(s.P, {k: v}): self.assertEqual(s.study(x, 40, 1)["verdict"], "FAIL", k)
        w = s.outcomes(s.walk(sig, f), f); w[w[:, 0] > 600, 2] -= 60; self.assertFalse(s.score(w, 820, first=60)["gates"]["stable"])
    def test_support_stops_before_outcomes(self):
        x = list(world.world(2, spill=.2))
        for k, v in dict(min_event_dates=9999, min_events_per_sector=9999, max_mde_bp=.1, min_usable=1.1).items():
            with mock.patch.dict(s.P, {k: v}), mock.patch.object(s, "outcomes", side_effect=AssertionError("outcomes read")): self.assertEqual(s.study(x)["verdict"], "DATA INSUFFICIENT", k)
        y = [d.copy() for d in x]
        for i, _ in s.walk([s.signal(d) for d in x], np.array([s.later(d) for d in x]))[:12]: y[i][:, 90] = np.nan
        self.assertEqual(s.study(y)["verdict"], "DATA INSUFFICIENT")
    def test_exam(self):
        ok = dict(verdict="PASS TO EXAM", draws=1000); go = lambda *a, **k: s.exam(list(world.world(*a, **k)), ok)["verdict"]
        self.assertEqual(go(11, 560, spill=.25), "SURVIVES"); self.assertEqual(go(12, 560), "FAIL"); self.assertEqual(go(12, 100, spill=.25), "DATA INSUFFICIENT")
        for bad in (dict(verdict="FAIL", draws=1000), dict(verdict="PASS TO EXAM", draws=40), {}):
            with self.assertRaises(s.Blocked): s.exam([], bad)
    def test_second_implementation_agrees(self):
        x = world.world(21, 260, spill=.05); g = np.random.default_rng(2)
        for _ in range(12): x[g.integers(260), g.integers(18), g.choice([3, 7, 29, 31, 90])] = np.nan
        fut = np.array([s.later(d) for d in x]); ev = s.walk([s.signal(d) for d in x], fut); w = s.outcomes(ev, fut); b = recheck.events(x)
        self.assertGreater(len(b), 60); self.assertEqual([(i, e["sector"], e["leader"], e["g"]) for i, e in ev], [q[:4] for q in b])
        np.testing.assert_allclose(w[:, 2], [q[4] for q in b], atol=1e-6); np.testing.assert_allclose(w[:, 3], [q[5] for q in b], atol=1e-6); np.testing.assert_allclose(w[:, 2] - 4 * w[:, 4], [q[6] for q in b], atol=1e-6)
        v = list(s.daily(w, w[:, 2])); self.assertAlmostEqual(s.nw_t(v), recheck.tstat(v), 9)

if __name__ == "__main__": unittest.main()
