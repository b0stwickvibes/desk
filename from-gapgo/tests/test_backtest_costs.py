"""Honest-backtest tests — transaction costs + walk-forward partitioning.

All synthetic; no network, no live data. Proves:
  - costs make a winning trade net LESS than its frictionless gross
  - a short additionally pays borrow per day held
  - walk-forward folds partition correctly (train/test disjoint, no leakage)
  - extended metrics (win_rate / profit_factor / expectancy / loss-streak)
    plus the small-sample warning.
"""
from __future__ import annotations

from core.backtest.bars import Bar
from core.backtest.costs import CostModel
from core.backtest.engine import (
    compute_honest_metrics,
    make_walk_forward_folds,
    run_walk_forward,
)
from core.backtest.simulator import simulate_bracket


def _bar(o, h, l, c, v=100_000):
    return Bar(open=o, high=h, low=l, close=c, volume=v)


# ── transaction costs ──────────────────────────────────────────────────────


def test_winning_long_nets_less_after_costs():
    # entry 10, stop 9.5, target 11. Bars rise into the target.
    fwd = [_bar(10, 10.2, 9.9, 10.1), _bar(10.1, 11.2, 10.0, 11.1)]
    frictionless = simulate_bracket(
        entry=10, stop=9.5, target=11, side="long", forward_bars=fwd,
    )
    costed = simulate_bracket(
        entry=10, stop=9.5, target=11, side="long", forward_bars=fwd,
        costs=CostModel(),
    )
    assert frictionless.outcome == "win"
    # same gross fill prices, but the costed net is strictly smaller
    assert costed.gross_pnl_per_share == frictionless.pnl_per_share
    assert costed.pnl_per_share < frictionless.pnl_per_share
    assert costed.cost_per_share > 0
    # net + cost reconstructs gross
    assert round(costed.pnl_per_share + costed.cost_per_share, 6) == round(
        costed.gross_pnl_per_share, 6
    )


def test_costs_can_flip_a_thin_winner_to_a_loss():
    # A razor-thin winning long: gross edge is tiny vs. a 100bps round-trip drag.
    fwd = [_bar(10, 10.0, 9.99, 10.0), _bar(10.0, 10.05, 9.99, 10.02)]
    costed = simulate_bracket(
        entry=10.0, stop=9.5, target=10.05, side="long", forward_bars=fwd,
        costs=CostModel(slippage_bps=50.0, half_spread_bps=50.0),  # thin-name drag
    )
    assert costed.gross_pnl_per_share > 0       # frictionless this is a winner
    assert costed.pnl_per_share < 0             # costs erase the edge
    assert costed.outcome == "loss"


def test_short_pays_borrow_per_day():
    # Identical short resolution; only difference is borrow_bps_per_day.
    # entry 10 (short), stop 10.5, target 9. Bars fall into the target.
    fwd = [_bar(10, 10.1, 9.9, 9.95), _bar(9.95, 9.96, 8.9, 9.1)]
    no_borrow = CostModel(borrow_bps_per_day=0.0)
    with_borrow = CostModel(borrow_bps_per_day=100.0)
    r_no = simulate_bracket(
        entry=10, stop=10.5, target=9, side="short", forward_bars=fwd,
        costs=no_borrow,
    )
    r_yes = simulate_bracket(
        entry=10, stop=10.5, target=9, side="short", forward_bars=fwd,
        costs=with_borrow,
    )
    assert r_no.outcome == "win" and r_yes.filled
    # borrow is pure extra drag → strictly worse net, strictly higher cost
    assert r_yes.pnl_per_share < r_no.pnl_per_share
    assert r_yes.cost_per_share > r_no.cost_per_share


def test_long_never_pays_borrow():
    model = CostModel(borrow_bps_per_day=100.0)
    assert model.borrow_per_share(10.0, "long", bars_held=5) == 0.0
    assert model.borrow_per_share(10.0, "short", bars_held=5) > 0.0


def test_borrow_scales_with_days_held():
    model = CostModel(borrow_bps_per_day=50.0, bars_per_day=390)
    one_day = model.borrow_per_share(10.0, "short", bars_held=390)
    two_days = model.borrow_per_share(10.0, "short", bars_held=780)
    assert round(two_days, 8) == round(2 * one_day, 8)
    # a sub-day intraday hold still charges at least one day of borrow
    intraday = model.borrow_per_share(10.0, "short", bars_held=5)
    assert round(intraday, 8) == round(one_day, 8)


def test_costmodel_fills_are_directional():
    m = CostModel(slippage_bps=50.0, half_spread_bps=50.0)  # 100bps per side
    # long: pays UP on entry, receives LESS on exit
    assert m.entry_fill(10.0, "long") == 10.0 * 1.01
    assert m.exit_fill(10.0, "long") == 10.0 * 0.99
    # short: receives LESS on entry, pays UP on exit
    assert m.entry_fill(10.0, "short") == 10.0 * 0.99
    assert m.exit_fill(10.0, "short") == 10.0 * 1.01


def test_default_simulator_is_frictionless():
    # No costs arg → identical to legacy behavior (default live unchanged).
    fwd = [_bar(10, 10.2, 9.9, 10.1), _bar(10.1, 11.2, 10.0, 11.1)]
    r = simulate_bracket(entry=10, stop=9.5, target=11, side="long", forward_bars=fwd)
    assert r.cost_per_share == 0.0
    assert r.pnl_per_share == r.gross_pnl_per_share


# ── walk-forward ───────────────────────────────────────────────────────────


def _dates(n: int) -> list[str]:
    # n consecutive ISO dates (weekday-agnostic; partitioning is index-based).
    return [f"2026-01-{day:02d}" for day in range(1, n + 1)]


def test_walk_forward_folds_partition_and_are_disjoint():
    dates = _dates(25)
    folds = make_walk_forward_folds(dates, train_size=15, test_size=5, step=5)
    assert len(folds) >= 1
    for f in folds:
        assert len(f.train_dates) == 15
        assert len(f.test_dates) == 5
        # train ∩ test == ∅  → no leakage
        assert set(f.train_dates).isdisjoint(set(f.test_dates))
        # every test date is strictly AFTER every train date (no future leak)
        assert max(f.train_dates) < min(f.test_dates)


def test_walk_forward_rolls_forward_by_step():
    dates = _dates(30)
    folds = make_walk_forward_folds(dates, train_size=15, test_size=5, step=5)
    assert len(folds) == 3  # starts at idx 0, 5, 10 (10+15+5 == 30)
    # consecutive folds roll their windows forward by exactly `step`
    assert folds[0].train_dates[0] == "2026-01-01"
    assert folds[1].train_dates[0] == "2026-01-06"
    assert folds[2].train_dates[0] == "2026-01-11"
    # last fold's test window is the final 5 dates
    assert folds[-1].test_dates == _dates(30)[-5:]


def test_walk_forward_drops_partial_tail_no_leak():
    # 22 dates: only the start=0 fold fits (0+15+5=20 ≤ 22); start=5 needs 25 > 22.
    dates = _dates(22)
    folds = make_walk_forward_folds(dates, train_size=15, test_size=5, step=5)
    assert len(folds) == 1
    # verify no fold references a date outside the input
    for f in folds:
        for d in f.train_dates + f.test_dates:
            assert d in dates


def test_walk_forward_empty_when_too_few_dates():
    assert make_walk_forward_folds(_dates(10), train_size=15, test_size=5) == []
    assert make_walk_forward_folds(_dates(25), train_size=0, test_size=5) == []


def test_walk_forward_dedupes_and_orders_input():
    messy = ["2026-01-03", "2026-01-01", "2026-01-01", "2026-01-02", "2026-01-04"]
    folds = make_walk_forward_folds(messy, train_size=2, test_size=1, step=1)
    # 4 unique dates → train2/test1 folds at starts 0 and 1
    assert len(folds) == 2
    assert folds[0].train_dates == ["2026-01-01", "2026-01-02"]
    assert folds[0].test_dates == ["2026-01-03"]


def test_run_walk_forward_reports_test_only_metrics():
    from core.backtest.engine import Backtester
    from core.goals import Goals

    def _gap_day(ticker: str, base: float, *, win: bool) -> dict:
        bars = [_bar(base, base * 1.002, base * 0.999, base * 1.001, 300_000) for _ in range(8)]
        bars.append(_bar(base * 1.01, base * 1.03, base * 1.008, base * 1.025, 800_000))
        if win:
            bars += [_bar(base * 1.025, base * 1.08, base * 1.02, base * 1.07, 900_000) for _ in range(4)]
        else:
            bars += [_bar(base * 1.025, base * 1.03, base * 0.95, base * 0.96, 900_000) for _ in range(4)]
        return {
            "candidate": {
                "ticker": ticker, "prev_close": base, "premkt_high": base * 1.02,
                "gap_pct": 6.0, "premkt_volume": 600_000, "float_m": 30.0,
                "catalyst": "earnings beat", "gap_score": 7.0,
            },
            "bars": bars,
        }

    dates = _dates(25)
    dataset_by_date = {d: [_gap_day(f"T{i}", 10 + i, win=(i % 2 == 0))] for i, d in enumerate(dates)}
    bt = Backtester(goals=Goals.load(), costs=CostModel())
    wf = run_walk_forward(
        bt, dataset_by_date, {"min_conviction": "C", "min_gap_pct": 4.0, "min_premkt_vol": 250_000},
        train_size=15, test_size=5, step=5,
    )
    assert len(wf.folds) >= 1
    # only test-window days produced trades → never the full 25-day set
    assert wf.test_metrics.n_trades <= 5 * len(wf.folds)
    assert 0.0 <= wf.score.score <= 1.0
    assert wf.test_honest.n_trades == wf.test_metrics.n_trades


# ── honest metrics ─────────────────────────────────────────────────────────


def test_honest_metrics_core_numbers():
    trades = [
        {"net_pnl": 100.0, "outcome": "win"},
        {"net_pnl": 200.0, "outcome": "win"},
        {"net_pnl": -50.0, "outcome": "loss"},
        {"net_pnl": -50.0, "outcome": "loss"},
    ]
    h = compute_honest_metrics(trades)
    assert h.n_trades == 4
    assert h.win_rate == 0.5
    assert h.profit_factor == 3.0           # 300 wins / 100 losses
    assert h.expectancy == 50.0             # (100+200-50-50)/4
    assert h.max_consecutive_losses == 2


def test_honest_metrics_small_sample_warning():
    trades = [{"net_pnl": 10.0, "outcome": "win"} for _ in range(49)]
    h = compute_honest_metrics(trades)
    assert h.small_sample is True
    assert "small sample" in h.warning
    # 50 trades clears the threshold
    big = [{"net_pnl": 10.0, "outcome": "win"} for _ in range(50)]
    assert compute_honest_metrics(big).small_sample is False


def test_honest_metrics_profit_factor_no_losses():
    trades = [{"net_pnl": 10.0, "outcome": "win"} for _ in range(3)]
    assert compute_honest_metrics(trades).profit_factor == float("inf")
    assert compute_honest_metrics([]).profit_factor == 0.0


def test_honest_metrics_max_consecutive_losses():
    trades = [
        {"net_pnl": -1.0, "outcome": "loss"},
        {"net_pnl": -1.0, "outcome": "loss"},
        {"net_pnl": 5.0, "outcome": "win"},
        {"net_pnl": -1.0, "outcome": "loss"},
        {"net_pnl": -1.0, "outcome": "loss"},
        {"net_pnl": -1.0, "outcome": "loss"},
    ]
    assert compute_honest_metrics(trades).max_consecutive_losses == 3


# ── robinhood_universe loader ────────────────────────────────────────────

def test_load_universe_from_supabase_filters_and_dedupes(monkeypatch):
    import core.backtest.dataset as ds
    captured = {}

    def fake_get(table, query="", timeout=15.0):
        captured["table"] = table
        captured["query"] = query
        return [{"symbol": "nvda"}, {"symbol": "TSLA"}, {"symbol": "NVDA"}, {"bad": 1}]

    monkeypatch.setattr(ds, "_supabase_get", fake_get)
    out = ds.load_universe_from_supabase(source="rh_daily_movers", in_band_only=True)
    assert out == ["NVDA", "TSLA"]                      # upper + dedupe + drop bad row
    assert captured["table"] == "robinhood_universe"
    assert "source=eq.rh_daily_movers" in captured["query"]
    assert "in_band=is.true" in captured["query"]


def test_load_universe_no_filters(monkeypatch):
    import core.backtest.dataset as ds
    monkeypatch.setattr(ds, "_supabase_get", lambda t, q="", timeout=15.0: [{"symbol": "AMC"}])
    out = ds.load_universe_from_supabase()
    assert out == ["AMC"]
