"""Checks for the breakout test, on made-up bars only. No real price is read here."""

from __future__ import annotations

import importlib.util
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

_spec = importlib.util.spec_from_file_location("breakout_run", Path(__file__).with_name("run.py"))
run = importlib.util.module_from_spec(_spec)
import sys  # noqa: E402

sys.modules["breakout_run"] = run
_spec.loader.exec_module(run)

D0 = date(2022, 1, 3)
WIN = (D0, D0 + timedelta(days=400))
QUIET = (10.0, 10.2, 9.8, 10.0)          # open, high, low, close: a 4% day, flat
BREAK = (10.1, 10.6, 10.1, 10.5, 4e6)    # closes above the 10.2 top on double volume


def frame(after: list[tuple], *, scale: float = 1.0, volume: float = 2e6, break_bar: tuple = BREAK) -> pd.DataFrame:
    """55 ordinary days, a 15-day quiet base, the breakout day, then `after`. A bar is (open, high, low, close[, volume])."""
    bars = [(*QUIET, volume)] * 55 + [(*QUIET, volume * 0.9)] * 15 + [break_bar] + [b if len(b) == 5 else (*b, volume) for b in after]
    idx = [D0 + timedelta(days=i) for i in range(len(bars))]
    df = pd.DataFrame(bars, columns=["open", "high", "low", "close", "volume"], index=idx)
    df[["open", "high", "low", "close"]] *= scale
    df["raw_close"], df["raw_volume"] = df["close"], df["volume"]
    return df


UP = [(10.5 + 0.1 * i, 10.8 + 0.1 * i, 10.4 + 0.1 * i, 10.6 + 0.1 * i) for i in range(40)]   # keeps rising: never under its 10-day average


def test_the_signal_fires_on_the_breakout_day_only_and_reads_the_base() -> None:
    f = run.prepare(frame(UP[:3]))
    assert list(f.index[f["signal"]]) == [D0 + timedelta(days=70)]
    row = f.loc[D0 + timedelta(days=70)]
    assert (row["top"], row["stop"]) == (10.2, 9.8) and row["surge"] == pytest.approx(4e6 / ((35 * 2e6 + 15 * 1.8e6) / 50))


@pytest.mark.parametrize("kwargs", [
    {"scale": 0.4},                                   # under 5 dollars
    {"volume": 1.2e6},                                # not enough shares traded
    {"break_bar": (10.1, 10.6, 10.1, 10.5, 2.5e6)},   # volume not 1.5 times normal
    {"break_bar": (10.1, 10.6, 10.1, 10.2, 4e6)},     # did not close above the top
])
def test_no_signal_when_a_line_is_missed(kwargs: dict) -> None:
    assert not run.prepare(frame(UP[:3], **kwargs))["signal"].any()


def test_no_signal_when_the_base_is_too_wide_or_the_stock_too_calm() -> None:
    wide = frame(UP[:3])
    wide.iloc[60, wide.columns.get_loc("low")] = 8.9                       # one deep day inside every 10 to 15 day base: over 12% wide
    assert not run.prepare(wide)["signal"].any()
    calm = frame(UP[:3])
    calm["high"], calm["low"] = calm["close"] * 1.01, calm["close"] * 0.99   # a 2% daily range
    assert not run.prepare(calm)["signal"].any()


def test_the_price_and_volume_lines_use_unadjusted_figures_so_a_later_split_changes_nothing() -> None:
    f = frame(UP[:3])
    assert run.prepare(f)["signal"].any()
    cheap = f.assign(raw_close=f["close"] / 10)        # really a 1 dollar stock; a later reverse split made its adjusted price 10
    thin = f.assign(raw_volume=f["volume"] / 10)       # really 200,000 shares a day; a later split multiplied its adjusted volume
    assert not run.prepare(cheap)["signal"].any() and not run.prepare(thin)["signal"].any()


def test_readings_never_use_a_later_day() -> None:
    a, b = frame(UP[:10]), frame(UP[:10])
    b.iloc[75:] *= 3
    cols = ["sma10", "top", "stop", "surge", "signal"]
    pd.testing.assert_frame_equal(run.prepare(a)[cols].iloc[:75], run.prepare(b)[cols].iloc[:75])


def one(after: list[tuple], **kwargs) -> tuple[list, list]:
    return run.simulate({"AAA": run.prepare(frame(after))}, WIN, **kwargs)


def test_buy_is_sized_by_the_stop_and_sold_when_it_closes_under_its_ten_day_average() -> None:
    trades, curve = one([(10.5, 10.7, 10.3, 10.6), (10.5, 10.6, 9.9, 10.0), (10.0, 10.1, 9.9, 10.0)], cost=0.001)
    (t,) = trades
    assert (t.entry_day, t.exit_day, t.sessions, t.reason) == ("2022-03-14", "2022-03-16", 2, "closed under its 10-day average")
    assert t.result_pct == pytest.approx(100 * (10.0 * 0.999 / (10.5 * 1.001) - 1))
    shares = 0.01 / (10.5 - 9.8)                                            # 1% of the book at risk between the buy and the stop
    assert curve[70][1] == pytest.approx(1 - shares * 10.5 * 0.001)
    assert curve[-1][1] == pytest.approx(1 - shares * 10.5 * 1.001 + shares * 10.0 * 0.999)


def test_the_stop_sells_at_the_stop_and_a_gap_below_it_sells_at_the_open() -> None:
    (t,), _ = one([(10.4, 10.5, 9.7, 10.4), (10.4, 10.5, 10.3, 10.4)])
    assert (t.reason, t.exit_day) == ("stop", "2022-03-15") and t.result_pct == pytest.approx(100 * (9.8 * 0.9995 / (10.5 * 1.0005) - 1))
    (t,), _ = one([(9.0, 9.4, 8.8, 9.3), (9.3, 9.4, 9.2, 9.3)])
    assert t.reason == "opened below the stop" and t.result_pct == pytest.approx(100 * (9.0 * 0.9995 / (10.5 * 1.0005) - 1))


def test_time_limit_last_bar_and_window_end() -> None:
    (t,), _ = one(UP[:30])
    assert (t.sessions, t.reason) == (30, "time limit")
    (t,), _ = one(UP[:5])
    assert (t.sessions, t.reason) == (5, "last close on record")
    (t,), _ = run.simulate({"AAA": run.prepare(frame(UP[:5])), "ZZZ": run.prepare(frame([]))}, (D0, D0 + timedelta(days=73)))
    assert (t.symbol, t.reason) == ("AAA", "window end")                    # nothing is bought on the last day; ZZZ's signal day is its last bar


def test_slots_go_to_the_biggest_volume_surge_and_no_position_is_larger_than_a_fifth() -> None:
    big = frame(UP[:5], break_bar=(10.1, 10.6, 10.1, 10.5, 6e6))
    trades, _ = run.simulate({"AAA": run.prepare(frame(UP[:5])), "BBB": run.prepare(big)}, WIN, slots=1)
    assert [t.symbol for t in trades] == ["BBB"]
    near = frame(UP[:5], break_bar=(10.1, 10.6, 10.1, 10.25, 4e6))            # 0.45 from the stop: sizing by risk alone would be 22.8% of the book
    _, curve = run.simulate({"AAA": run.prepare(near)}, WIN, cost=0.0)
    assert curve[71][1] == pytest.approx(1 + (0.2 / 10.25) * (10.6 - 10.25))


def test_cash_runs_out_cleanly_and_a_sliver_is_not_a_trade() -> None:
    eight = {f"S{i}": run.prepare(frame(UP[:5], break_bar=(10.1, 10.6, 10.1, 10.5, 4e6 + i))) for i in range(8)}
    trades, curve = run.simulate(eight, WIN, cost=0.0)                       # each wants 15% of the book: six in full, the seventh gets the last 10%
    assert sorted(t.symbol for t in trades) == ["S1", "S2", "S3", "S4", "S5", "S6", "S7"]   # biggest surge first; S0 finds no cash
    assert curve[70][1] == pytest.approx(1.0) and curve[-1][1] == pytest.approx(11.0 / 10.5)   # all in at 10.5, all out at 11.0
    seven = {s: f for s, f in eight.items() if s != "S0"}
    lean, _ = run.simulate({**seven, "S0": eight["S0"]}, WIN, cost=0.0, slots=8)
    assert len(lean) == 7
    six_and_a_sliver = dict(list(eight.items())[:7])
    t2, _ = run.simulate(six_and_a_sliver, WIN, cost=0.01)                   # with costs the seventh's share is still about 10%: taken
    assert len(t2) == 7 and all(abs(t.result_pct) < 50 for t in t2)


def test_each_line_is_decided_on_the_exact_figure() -> None:
    def mk(pcts: list[float]) -> list:
        return [run.Trade("A", "a", "b", 1, p, "x") for p in pcts]

    flat = [(D0, 1.0), (D0 + timedelta(days=1), 1.0)]
    good = mk([3.0] * 60 + [-1.0] * 60)
    assert run.score(good, flat)["passes"] is True
    assert run.score(mk([2.9998] * 60 + [-2.0] * 60), flat)["lines"]["profit_factor"] is False     # 1.4999
    assert run.score(mk([0.49999] * 120), flat)["lines"]["avg_trade_pct"] is False
    assert run.score(good[:99], flat)["lines"]["trades"] is False
    assert run.score(good, [(D0, 1.0), (D0, 0.8), (D0, 1.0)])["lines"]["max_drop_pct"] is False     # exactly 20% is not under 20%
    assert run.score(good, [(D0, 0.81), (D0, 1.0)])["lines"]["max_drop_pct"] is True
    two_years = [(date(2022, 12, 30), 1.2), (date(2023, 12, 29), 1.2 * 0.8999)]
    r = run.score(good, two_years)
    assert r["lines"]["worst_year_pct"] is False and r["by_year_pct"] == {"2022": 20.0, "2023": pytest.approx(-10.01)}
    assert run.score([], [])["passes"] is False


def test_downloads_stay_inside_the_period_and_the_key_stays_on_two_hosts() -> None:
    page = {"bars": {"AAA": [{"t": "2021-10-01T04:00:00Z", "o": 1, "h": 2, "l": 1, "c": 2, "v": 5}]}}
    assert run.bar_rows(page, (run.WARMUP, run.FIRST_LOOK[1])) == [("AAA", "2021-10-01", 1.0, 2.0, 1.0, 2.0, 5.0)]
    adj = [("AAA", "2022-01-03", 1.0, 2.0, 1.0, 2.0, 50.0), ("AAA", "2022-01-04", 1.0, 2.0, 1.0, 2.0, 50.0)]
    assert run.join_raw(adj, [("AAA", "2022-01-03", 10.0, 20.0, 10.0, 20.0, 5.0)]) == ([(*adj[0], 20.0, 5.0)], 1)
    late = {"bars": {"AAA": [{"t": "2025-01-02T05:00:00Z", "o": "not", "h": "read", "l": "at", "c": "all", "v": "x"}]}}
    with pytest.raises(SystemExit, match="2025-01-02 is outside"):
        run.bar_rows(late, (run.WARMUP, run.FIRST_LOOK[1]))
    with pytest.raises(SystemExit, match="held-back"):
        run.fetch_chunk(["AAA"], (run.WARMUP, date(2025, 1, 1)), "k", "s", "all")
    assert run._NoRedirect().redirect_request(None, None, 302, "Found", {}, "https://elsewhere.example/") is None
    assert run.BARS_URL.startswith("https://data.alpaca.markets/") and run.ASSETS_URL == "https://paper-api.alpaca.markets/v2/assets"


def test_ticker_list_keeps_listed_names_and_leaves_out_leveraged_funds() -> None:
    assets = [{"symbol": "AAA", "name": "Aaa Corp Common Stock", "exchange": "NYSE"}, {"symbol": "GONE", "name": "Gone Inc", "exchange": "NASDAQ"},
              {"symbol": "BRK.B", "name": "Berkshire Class B", "exchange": "NYSE"}, {"symbol": "OTCX", "name": "Otc Co", "exchange": "OTC"},
              {"symbol": "TRPL", "name": "Direxion Daily Widgets Bull 3X Shares", "exchange": "ARCA"}, {"symbol": "SHRT", "name": "ProShares UltraShort Widgets", "exchange": "ARCA"},
              {"symbol": "ABCDW", "name": "Abcd warrants", "exchange": "NASDAQ"}, {"symbol": "AB-C", "name": "odd", "exchange": "NYSE"},
              {"symbol": "ABCDU", "name": "Abcd Acquisition Units, each one share and one Right", "exchange": "NASDAQ"},
              {"symbol": "UCTT", "name": "Ultra Clean Holdings, Inc. Common Stock", "exchange": "NASDAQ", "status": "active"},
              {"symbol": "UAL", "name": "United Airlines Holdings, Inc. Common Stock", "exchange": "NASDAQ", "status": "active"},
              {"symbol": "NVDL", "name": "GraniteShares 2x Long NVDA Daily ETF", "exchange": "NASDAQ"}, {"symbol": "XAR", "name": "SPDR S&P Aerospace & Defense ETF", "exchange": "ARCA"}]
    symbols, count = run.pick_symbols(assets)
    assert symbols == ["AAA", "BRK.B", "GONE", "UAL", "UCTT", "XAR"]
    assert (count["leveraged_or_inverse_fund"], count["warrant_unit_or_right"], count["not_listed_or_odd_ticker"], count["kept_active"]) == (3, 2, 2, 2)


def test_a_short_download_or_a_later_row_stops_the_run(tmp_path: Path) -> None:
    import gzip

    with gzip.open(tmp_path / "bars_0000.csv.gz", "wt") as f:
        f.write("AAA,2025-01-02,1,2,1,2,5,2,5\n")
    with pytest.raises(SystemExit, match="outside"):
        run.load(tmp_path, run.WARMUP, run.FIRST_LOOK[1])
    with pytest.raises(SystemExit, match="in 71 sessions"):
        run.check_whole_period({"AAA": frame([])}, (D0, D0 + timedelta(days=70)), 753)
    run.check_whole_period({"AAA": frame([])}, (D0, D0 + timedelta(days=70)), 71)


def test_the_first_look_refuses_a_download_that_did_not_finish(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import gzip
    import json

    monkeypatch.setattr(run, "RAW", tmp_path)
    with gzip.open(tmp_path / "bars_0000.csv.gz", "wt") as f:
        f.write("AAA,2022-01-03,1,2,1,2,5,2,5\n")
    with pytest.raises(SystemExit, match="did not finish"):
        run.main(["first-look"])
    (tmp_path / "complete.json").write_text(json.dumps({"chunks": 2}))
    with pytest.raises(SystemExit, match="do not match"):
        run.main(["first-look"])
    with gzip.open(tmp_path / "bars_0001.csv.gz", "wt") as f:
        f.write("")
    with pytest.raises(SystemExit, match="in 1 sessions|sessions"):      # an empty chunk is read without error; one day of prices is then refused
        run.main(["first-look"])
