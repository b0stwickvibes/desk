"""Invented prices only."""
import copy, numpy as np, pandas as pd, tlib as lib, signals as g, score

def fake(effect=0.0, only_heavy=True, n=600, seed=1):
    """Random half hours with some big moves; optionally pull the next window back by `effect` of the move."""
    R = np.random.default_rng(seed); S = {}
    for sym in lib.SYMS:
        big = R.random((n, 12)) < .10; heavy = big & (R.random((n, 12)) < .5)
        mv = R.normal(0, 1, (n, 12)) * 1e-3; mv = np.where(big, np.sign(mv) * 5e-3, mv)
        nxt = R.normal(0, 1, (n, 12)) * 1e-3 - effect * mv * (heavy if only_heavy else 1)
        fill = 100 * np.cumprod(np.c_[np.ones(n), 1 + nxt], axis=1); px = 100 * np.cumprod(1 + mv, axis=1)
        S[sym] = dict(px=px, fill=fill, vol=np.where(heavy, 5e6, 1e6) * R.uniform(.9, 1.1, (n, 12)))
    days = pd.bdate_range("2017-01-02", periods=n); return days, S, np.arange(n) >= 20

def test_planted_reversal_passes_and_noise_does_not():
    assert score.run(*fake(.3))["verdict"] == "SCREEN PASSED"
    assert score.run(*fake(0))["verdict"] != "SCREEN PASSED"

def test_reversal_without_a_volume_link_fails_gate_5():
    r = score.run(*fake(.3, only_heavy=False)); assert r["gates"]["1 net>0 and t>=2.54"] and not r["gates"]["5 heavy beats normal volume"]

def test_volume_comparison_false_alarm_rate():
    """Reversal grows with move size and has no volume link, although heavy moves are bigger."""
    v = np.array([score.contrast(score.legs(*fake(.3, False, seed=s)[1:]))[3] for s in range(200)])
    assert abs(v.mean()) < .25 and (v >= 1.645).mean() < .09

def test_continuation_is_not_worth_trading():
    assert score.run(*fake(-.3))["verdict"] == "NOT WORTH TRADING"

def test_later_data_cannot_change_a_position():
    days, S, keep = fake(.3); a = score.positions(S); T = copy.deepcopy(S)
    for s in lib.SYMS:
        for k in ("px", "vol"): T[s][k][300, 6:] *= 1.7; T[s][k][301:] *= .4
        T[s]["fill"][300:] *= 3
    b = score.positions(T)
    for s in lib.SYMS: assert (a[s][:300] == b[s][:300]).all() and (a[s][300, :6] == b[s][300, :6]).all()

def test_slots_and_side():
    _, S, _ = fake(.3)
    for s in lib.SYMS:
        p = score.positions(S)[s]; d, hi, lo = g.masks(S[s])
        assert not p[:, [0, 11]].any() and (p[hi] == -d[hi]).all() and not (hi & lo).any()
