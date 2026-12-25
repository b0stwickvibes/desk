from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pytest

from desk.bench import checks, daily
from tests.test_bench import _bars


def _flat_bars(closes):
    d0 = date(2020, 1, 1)
    return [daily.Bar(d0 + timedelta(i), c * 1.01, c * 0.99, c) for i, c in enumerate(closes)]


def test_strategy_returns_compound_to_the_trade_return() -> None:
    bars = _bars(400)
    trades = [t for t in daily.simulate("QQQ", bars, cost_bps=0) if not t.open_at_end]
    r = checks.strategy_returns(bars, trades, cost_bps=0)
    want = math.prod(1 + t.gross for t in trades)
    assert math.prod(1 + x for x in r) == pytest.approx(want)
    with_cost = checks.strategy_returns(bars, trades, cost_bps=5)
    assert r.sum() - with_cost.sum() == pytest.approx(len(trades) * 2 * 5 / 10_000)


def test_always_holding_has_no_excess_over_holding() -> None:
    bars = _bars(400)
    t = daily.Trade("QQQ", bars[0].day, bars[-1].day, len(bars) - 1, 0.0, 0.0)
    out = checks.matched_vol_excess(bars, [t], cost_bps=0, n_resamples=200, seed=1)
    assert out["scale"] == pytest.approx(1.0) and out["excess_per_year"] == pytest.approx(0.0) and out["pass"] is False


def test_a_real_timing_edge_passes_shuffle_and_matched_vol() -> None:
    bars = _bars(1500)
    trades = daily.simulate("QQQ", bars, cost_bps=1)
    assert checks.signal_shuffle(bars, trades, draws=500, seed=1)["pass"] is True
    assert checks.matched_vol_excess(bars, trades, cost_bps=1, n_resamples=500, seed=1)["pass"] is True


def test_random_timing_fails_the_shuffle() -> None:
    rng = np.random.default_rng(3)
    bars = _flat_bars(list(100 * np.cumprod(1 + rng.normal(0, 0.01, 600))))
    trades = [daily.Trade("X", bars[i].day, bars[i + 3].day, 3, 0.0, 0.0) for i in range(5, 590, 12)]
    assert checks.signal_shuffle(bars, trades, draws=500, seed=1)["pass"] is False


def test_deflated_sharpe_gets_harder_with_more_tries() -> None:
    r = np.random.default_rng(7).normal(0.0008, 0.01, 2500)
    one, many = checks.deflated_sharpe(r, trials=1), checks.deflated_sharpe(r, trials=5000)
    assert one["hurdle_annual"] == 0.0 and many["hurdle_annual"] > 0.5
    assert one["deflated_sharpe"] > many["deflated_sharpe"] and one["pass"] is True and many["pass"] is False
    assert checks.deflated_sharpe(np.zeros(100), trials=1)["pass"] is False


def test_without_best_year() -> None:
    def tr(y, net):
        return daily.Trade("X", date(y, 3, 1), date(y, 3, 5), 2, net, net)
    carried = checks.without_best_year([tr(2020, 0.30), tr(2021, -0.01), tr(2022, -0.02)])
    assert carried["best_year"] == 2020 and carried["pass"] is False
    assert checks.without_best_year([tr(2020, 0.03), tr(2021, 0.02), tr(2022, 0.01)])["pass"] is True
    assert checks.without_best_year([tr(2020, 0.03)])["pass"] is False


def test_robustness_reports_all_four_and_fails_closed_on_no_trades() -> None:
    bars = _bars(1500)
    out = checks.robustness(bars, daily.simulate("QQQ", bars, cost_bps=1), cost_bps=1, trials=1, n_resamples=300, seed=1)
    assert set(out) == {"matched_vol_excess", "signal_shuffle", "deflated_sharpe", "without_best_year", "passed"}
    assert checks.robustness(bars, [], cost_bps=1, trials=1, n_resamples=300, seed=1)["passed"] is False


def test_paper_tier_needs_out_of_sample_and_a_cost_cushion() -> None:
    from desk.bench import tiers
    bars = _bars(1500)
    trades = daily.simulate("QQQ", bars, cost_bps=1)
    rob = checks.robustness(bars, trades, cost_bps=1, trials=1, n_resamples=300, seed=1)
    assert 0 < rob["signal_shuffle"]["exposure"] < 1
    kw = {"holding_class": "overnight", "liquidity_class": "index_etf"}
    good = tiers.paper_tier(trades, rob, segment="holdout", **kw)
    assert good["passed"] is True and good["break_even_bps_per_side"] > 10 and good["unmeasured"] == {}
    assert good["floors_status"] == "PROVISIONAL"
    in_sample = tiers.paper_tier(trades, rob, segment="exploratory", **kw)
    assert in_sample["passed"] is False and in_sample["checks"]["out_of_sample"] is False
    thin = [daily.Trade("X", t.entry, t.exit, t.held, 0.0008, 0.0006) for t in trades]   # 4 bps break-even
    etf = tiers.paper_tier(thin, rob, segment="holdout", holding_class="intraday", liquidity_class="index_etf")
    stock = tiers.paper_tier(thin, rob, segment="holdout", holding_class="intraday", liquidity_class="single_name")
    assert etf["checks"]["cost_stress"] is True and stock["checks"]["cost_stress"] is False


def test_paper_tier_names_what_it_could_not_measure() -> None:
    from desk.bench import tiers
    bars = _bars(1500)
    trades = daily.simulate("QQQ", bars, cost_bps=1)
    rob = checks.robustness(bars, trades, cost_bps=1, trials=1, n_resamples=300, seed=1)
    undeclared = tiers.paper_tier(trades, rob, segment="holdout", holding_class=None, liquidity_class=None)
    assert undeclared["passed"] is False and "cost_stress" in undeclared["unmeasured"]
    empty = tiers.paper_tier([], checks.robustness(bars, [], cost_bps=1, trials=1, n_resamples=300, seed=1),
                             segment="holdout", holding_class="overnight", liquidity_class="index_etf")
    assert empty["passed"] is False
    assert set(empty["unmeasured"]) == {"cost_stress", "mean_net_gt_0", "matched_baseline", "without_best_year"}


def test_bench_report_carries_the_paper_tier(tmp_path) -> None:
    from desk.bench import run
    from tests.test_bench import PROTO
    res, _ = run.score(PROTO, {"QQQ": _bars(600), "SPY": _bars(600, seed=2)}, "exploratory",
                       locks_file=tmp_path / "locks.json", receipts_dir=tmp_path / "r", n_resamples=200)
    pt = res["information_only"]["QQQ"]["paper_tier"]
    assert pt["checks"]["out_of_sample"] is False and "cost_stress" in pt["unmeasured"]   # IBS-DAILY-v1 declares no class
