"""Made-up bars only. Run: python -m pytest -q -p no:cacheprovider research/basket-ibs/test_run.py"""
from __future__ import annotations

import importlib.util
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("basket_run", Path(__file__).resolve().parent / "run.py")
run = importlib.util.module_from_spec(_spec)
sys.modules["basket_run"] = run
_spec.loader.exec_module(run)

D0 = date(2022, 1, 3)
LOW, MID, HIGH = (10.0, 9.0, 9.1), (10.0, 9.0, 9.5), (10.0, 9.0, 9.95)  # closes at 10%, 50% and 95% of the day's range


def bars(**series) -> dict:
    return {s: {D0 + timedelta(days=i): b for i, b in enumerate(days) if b} for s, days in series.items()}


def test_buys_the_weak_close_sells_the_strong_one_and_takes_both_costs() -> None:
    trades, curve = run.simulate(bars(AAA=[LOW, HIGH, MID]), slots=1, cost=0.001)
    (t,) = trades
    assert (t.entry_day, t.exit_day, t.sessions) == ("2022-01-03", "2022-01-04", 1)
    assert t.result_pct == pytest.approx(100 * (9.95 * 0.999 / (9.1 * 1.001) - 1))
    assert curve[-1][1] == pytest.approx(9.95 * 0.999 / (9.1 * 1.001))   # the whole book was in the one slot


def test_only_as_many_as_there_are_slots_nearest_the_low_first_then_a_to_z() -> None:
    nearer = (10.0, 9.0, 9.05)
    trades, _ = run.simulate(bars(CCC=[nearer, MID, HIGH, MID], BBB=[LOW, MID, HIGH, MID], AAA=[LOW, MID, HIGH, MID]), slots=2)
    assert sorted(t.symbol for t in trades) == ["AAA", "CCC"]   # CCC closed nearest its low; AAA beats BBB on the tie


def test_time_stop_sells_on_the_tenth_session_after_entry() -> None:
    (t,) = run.simulate(bars(AAA=[LOW, *[MID] * 12]), slots=1)[0]
    assert (t.sessions, t.exit_day) == (10, "2022-01-13") and "time stop" in t.why


def test_a_stock_that_stops_trading_is_sold_at_its_last_close_and_never_bought_on_its_last_day() -> None:
    trades, _ = run.simulate(bars(GONE=[LOW, MID, MID], HERE=[MID] * 6), slots=1)
    (t,) = trades
    assert (t.symbol, t.exit_day, t.why) == ("GONE", "2022-01-05", "last close on record")
    assert run.simulate(bars(GONE=[MID, MID, LOW], HERE=[MID] * 6), slots=1)[0] == []


def test_a_freed_slot_is_reused_at_the_same_close_but_not_by_the_stock_just_sold() -> None:
    trades, _ = run.simulate(bars(AAA=[LOW, HIGH, MID, MID, MID], BBB=[MID, LOW, HIGH, MID, MID]), slots=1)
    assert [(t.symbol, t.entry_day, t.exit_day) for t in trades] == [("AAA", "2022-01-03", "2022-01-04"), ("BBB", "2022-01-04", "2022-01-05")]
    stopped_on_a_weak_day = run.simulate(bars(AAA=[LOW, *[MID] * 9, LOW, MID, MID]), slots=1)[0]   # time stop on a day that would be a buy
    assert [(t.sessions, t.exit_day) for t in stopped_on_a_weak_day] == [(10, "2022-01-13")]


def test_a_position_still_open_on_the_last_day_is_closed_there_and_nothing_is_bought_that_day() -> None:
    (t,) = run.simulate(bars(AAA=[LOW, MID, LOW]), slots=1)[0]
    assert (t.exit_day, t.why) == ("2022-01-05", "window end")


def test_a_day_with_no_bar_keeps_the_position_and_still_counts() -> None:
    (t,) = run.simulate(bars(AAA=[LOW, None, HIGH, MID], BBB=[MID] * 4), slots=1)[0]
    assert (t.exit_day, t.sessions) == ("2022-01-05", 2)


def test_the_drop_line_is_strictly_under_fifteen_and_every_line_must_hold() -> None:
    win = [run.Trade("A", "a", "b", 1, 1.0, "x")] * 60
    flat = [(D0, 1.0), (D0, 1.0)]
    assert run.score(win, flat)["passes"] is True
    assert run.score(win, [(D0, 1.0), (D0, 0.85)])["lines"]["max_drop_pct"] is False        # exactly 15% fails
    assert run.score(win, [(D0, 1.0), (D0, 0.8501)])["lines"]["max_drop_pct"] is True
    assert run.score(win[:49], flat)["passes"] is False
    mixed = [run.Trade("A", "a", "b", 1, p, "x") for p in [1.0] * 33 + [-1.0] * 27]         # 55% winners
    r = run.score(mixed, flat)
    assert (r["win_pct"], r["lines"]["win_pct"], r["passes"]) == (55.0, False, False)
    assert run.score([], [])["passes"] is False


def test_the_basket_is_thirty_names_and_an_incomplete_one_does_not_run(tmp_path) -> None:
    assert len(run.BASKET) == len(set(run.BASKET)) == 30
    (tmp_path / "AAPL.csv").write_text("day,high,low,close\n2022-01-03,10,9,9.5\n", encoding="utf-8")
    full = "day,high,low,close\n" + "".join(f"2022-01-{d:02d},10,9,9.5\n" for d in (3, 4, 5, 6, 7))
    for name, body, word in (("LATE", full.replace("2022-01-03,10,9,9.5\n", ""), "LATE covers"), ("SHORT", full[: full.index("2022-01-06")], "SHORT covers"),
                             ("NAN", full.replace("2022-01-05,10,9,9.5", "2022-01-05,10,9,nan"), "unusable bar"),
                             ("OUT", full.replace("2022-01-05,10,9,9.5", "2022-01-05,10,9,11"), "unusable bar")):
        (tmp_path / "FULL.csv").write_text(full, encoding="utf-8")
        (tmp_path / f"{name}.csv").write_text(body, encoding="utf-8")
        with pytest.raises(SystemExit, match=word):   # a short or broken file is refused, never read as a delisting
            run.load(["FULL", name], tmp_path, run.FIRST_LOOK)
    (tmp_path / "LATER.csv").write_text(full + "2025-01-02,not,read,ever\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="LATER: a row dated 2025-01-02 is outside"):   # refused on the date, before the prices are parsed
        run.load(["LATER"], tmp_path, run.FIRST_LOOK)
    (tmp_path / "GAP.csv").write_text(full.replace("2022-01-05,10,9,9.5\n", ""), encoding="utf-8")
    assert len(run.load(["FULL", "GAP"], tmp_path, run.FIRST_LOOK)["GAP"]) == 4   # a missing day in the middle is allowed
    with pytest.raises(SystemExit, match="no bars for AMGN"):
        run.load(run.BASKET, tmp_path, run.FIRST_LOOK)
    assert list(run.load(["AAPL"], tmp_path, run.FIRST_LOOK)["AAPL"]) == [D0]


def test_the_held_back_years_cannot_be_downloaded() -> None:
    with pytest.raises(SystemExit, match="held-back"):
        run.fetch("AAPL", date(2022, 1, 3), date(2025, 1, 2))
    assert run.FIRST_LOOK == (date(2022, 1, 3), date(2024, 12, 31))


def test_each_gate_line_is_decided_on_the_exact_figure_not_the_rounded_one() -> None:
    flat = [(D0, 1.0), (D0, 1.0)]

    def mk(pcts):
        return [run.Trade("A", "a", "b", 1, p, "x") for p in pcts]

    r = run.score(mk([1.9608] * 57 + [-2.0] * 43), flat)                 # profit factor 1.2996: shows as 1.2996, fails
    assert r["lines"]["profit_factor"] is False and r["passes"] is False
    assert run.score(mk([0.14996] * 60), flat)["lines"]["avg_trade_pct"] is False
    assert run.score(mk([0.15] * 60), flat)["lines"]["avg_trade_pct"] is True
    assert run.score(mk([1.0] * 60), [(D0, 0.8499), (D0, 1.0)])["lines"]["max_drop_pct"] is False   # a fall on day one counts from 1.0
    assert run.score(mk([0.00001] * 56 + [-0.00001] * 44), flat)["win_pct"] == 56.0                   # a tiny gain is still a winner


def test_a_tie_on_the_close_is_decided_a_to_z_whatever_the_price_level() -> None:
    cheap, dear = (10.0, 9.0, 9.1), (100.0, 90.0, 91.0)   # both closed 10% up the day's range; the raw division differs in the 16th digit
    trades, _ = run.simulate(bars(ZZZ=[cheap, MID, HIGH, MID], AAA=[dear, (100.0, 90.0, 95.0), (100.0, 90.0, 99.5), (100.0, 90.0, 95.0)]), slots=1)
    assert [t.symbol for t in trades] == ["AAA"]


def test_five_slots_of_a_fifth_each_and_the_book_adds_up() -> None:
    six = {f"S{i}": [(10.0, 9.0, 9.0 + 0.01 * (i + 1)), MID, MID] for i in range(6)}   # all six signal; S0 is nearest its low
    trades, curve = run.simulate(bars(**six), slots=5, cost=0.001)
    assert sorted(t.symbol for t in trades) == ["S0", "S1", "S2", "S3", "S4"]
    assert curve[0][1] == pytest.approx(1 / 1.001)                       # all cash spent, one buying cost each
    worth = sum(0.2 / ((9.0 + 0.01 * (i + 1)) * 1.001) * 9.5 for i in range(5))
    assert curve[1][1] == pytest.approx(worth) and curve[2][1] == pytest.approx(worth * 0.999)   # sold on the last day, one selling cost


def test_files_cut_short_alike_or_with_a_hole_are_refused_as_a_whole() -> None:
    days = [D0 + timedelta(days=i) for i in range(10)]
    whole = {s: {d: MID for d in days} for s in ("AAA", "BBB")}
    run.check_whole_period(whole, (days[0], days[-1]), 10)
    for bad, word in (({s: {d: MID for d in days[:8]} for s in whole}, "prices cover"),             # every file stops early
                      ({s: {d: MID for d in days[2:]} for s in whole}, "prices cover"),             # every file starts late
                      ({s: {d: MID for d in days if d not in days[3:6]} for s in whole}, "prices cover"),   # the same hole in every file
                      ({"AAA": whole["AAA"], "BBB": {d: MID for d in days if d not in days[2:6]}}, "BBB is missing 4")):
        with pytest.raises(SystemExit, match=word):
            run.check_whole_period(bad, (days[0], days[-1]), 10)
    run.check_whole_period({"AAA": whole["AAA"], "BBB": {d: MID for d in days if d not in days[2:5]}}, (days[0], days[-1]), 10)  # 3 missing: allowed
    assert run.FIRST_LOOK_SESSIONS == 753


def test_a_tie_survives_the_rounding_of_adjusted_prices() -> None:
    k = 0.9137462   # a made-up adjustment factor: both closed 10% up a 1% range, but the six-decimal prices differ in the last digits
    a = tuple(round(x * k, 6) for x in (404.0, 400.0, 400.4))
    z = tuple(round(x * k, 6) for x in (40.4, 40.0, 40.04))
    trades, _ = run.simulate(bars(ZZZ=[z, MID, HIGH, MID], AAA=[a, (100.0, 90.0, 95.0), (100.0, 90.0, 99.5), (100.0, 90.0, 95.0)]), slots=1)
    assert [t.symbol for t in trades] == ["AAA"]


def test_the_second_source_keeps_the_same_shape_and_refuses_anything_outside_the_period() -> None:
    import fetch_other

    pages = [{"bars": [{"t": "2022-01-04T05:00:00Z", "h": 11, "l": 9, "c": 10}], "next_page_token": "x"},
             {"bars": [{"t": "2022-01-03T05:00:00Z", "h": 10.1234567, "l": 9, "c": 9.5}]}]
    assert fetch_other.rows_from(pages, run.FIRST_LOOK) == [("2022-01-03", 10.123457, 9.0, 9.5), ("2022-01-04", 11.0, 9.0, 10.0)]
    with pytest.raises(SystemExit, match="2025-01-02 is outside"):
        fetch_other.rows_from([{"bars": [{"t": "2025-01-02T05:00:00Z", "h": "not", "l": "read", "c": "ever"}]}], run.FIRST_LOOK)
    with pytest.raises(SystemExit, match="twice"):
        fetch_other.rows_from([{"bars": [pages[0]["bars"][0], pages[0]["bars"][0]]}], run.FIRST_LOOK)
    with pytest.raises(SystemExit, match="held-back"):
        fetch_other.fetch("WBA", (run.FIRST_LOOK[0], run.FIRST_LOOK[1] + timedelta(days=1)), "k", "s")
    assert fetch_other.URL.startswith("https://data.alpaca.markets/")


def test_the_second_source_never_follows_a_redirect_and_never_keeps_an_old_file(tmp_path, monkeypatch, capsys) -> None:
    import urllib.request

    import fetch_other

    req = urllib.request.Request(fetch_other.URL.format(symbol="WBA"), headers={"APCA-API-SECRET-KEY": "s"})
    assert fetch_other._NoRedirect().redirect_request(req, None, 302, "Found", {}, "https://elsewhere.example/y") is None
    monkeypatch.setattr(fetch_other.run, "RAW", tmp_path)
    monkeypatch.setenv("ALPACA_API_KEY", "PKmadeup")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "madeup-secret")
    (tmp_path / "WBA.csv").write_text("day,high,low,close\n2022-01-03,10,9,9.5\n", encoding="utf-8")

    def down(*args, **kwargs):
        raise OSError("madeup-secret must not be printed")

    monkeypatch.setattr(fetch_other, "_OPEN", down)
    assert fetch_other.main() == 1
    assert not (tmp_path / "WBA.csv").exists()
    said = capsys.readouterr().out
    assert "NOT downloaded (OSError)" in said and "madeup" not in said
    monkeypatch.setenv("ALPACA_API_KEY", "AKlive")
    assert fetch_other.main() == 1 and "paper" in capsys.readouterr().out
