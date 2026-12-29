"""Checks for the yearly-leader rule on made-up data. No network, no real prices."""

from __future__ import annotations

import importlib.util
import sys
from datetime import date
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("yearly_leader_run", Path(__file__).with_name("run.py"))
run = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = run  # dataclasses look the module up by name
_spec.loader.exec_module(run)

D = date
FIRST, LAST = D(2020, 1, 2), D(2020, 12, 31)


def rec(*rows: tuple[date, str]) -> run.Record:
    return sorted((d, frozenset(t.split())) for d, t in rows)


def test_parse_record_reads_dates_and_quoted_ticker_lists() -> None:
    got = run.parse_record('date,tickers\n2020-06-01,"AAA,BBB, CCC"\n2019-12-20,"AAA,BBB"\n')
    assert got == [(D(2019, 12, 20), frozenset({"AAA", "BBB"})), (D(2020, 6, 1), frozenset({"AAA", "BBB", "CCC"}))]


def test_sessions_by_year_takes_first_and_last_trading_day() -> None:
    assert run.sessions_by_year([D(2020, 12, 31), D(2020, 1, 2), D(2020, 6, 5), D(2021, 1, 4)]) == {2020: (FIRST, LAST), 2021: (D(2021, 1, 4), D(2021, 1, 4))}


def test_a_stock_added_after_the_first_trading_day_does_not_count() -> None:
    record = rec((D(2019, 12, 20), "AAA BBB"), (D(2020, 1, 3), "AAA BBB LATE"))
    members, moves, _ = run.members_all_year(record, [], FIRST, LAST)
    assert members == ["AAA", "BBB"]
    assert moves == [{"day": "2020-01-03", "entered": "LATE"}]


def test_a_stock_added_on_the_first_trading_day_counts() -> None:
    record = rec((D(2019, 12, 20), "AAA"), (FIRST, "AAA NEW"))
    assert set(run.members_all_year(record, [], FIRST, LAST)[0]) == {"AAA", "NEW"}


def test_a_stock_removed_on_the_last_trading_day_does_not_count() -> None:
    record = rec((D(2019, 12, 20), "AAA GONE"), (LAST, "AAA"))
    assert set(run.members_all_year(record, [], FIRST, LAST)[0]) == {"AAA"}


def test_a_change_dated_after_the_last_trading_day_is_ignored() -> None:
    record = rec((D(2019, 12, 20), "AAA BBB"), (D(2021, 1, 4), "AAA"))
    assert set(run.members_all_year(record, [], FIRST, LAST)[0]) == {"AAA", "BBB"}


def test_an_ordinary_swap_on_one_day_is_two_companies_however_long_the_newcomer_has_traded() -> None:
    """The Palantir and Tesla case: a stock that joins as another leaves is not that other company."""
    record = rec((D(2019, 12, 20), "AAA OUT"), (D(2020, 9, 21), "AAA JOIN"))
    members, moves, _ = run.members_all_year(record, [], FIRST, LAST)
    assert members == ["AAA"]
    assert {"day": "2020-09-21", "left": "OUT"} in moves and {"day": "2020-09-21", "entered": "JOIN"} in moves


def test_a_recorded_ticker_change_keeps_the_company_and_names_it_by_its_year_end_ticker() -> None:
    record = rec((D(2019, 12, 20), "AAA OLD"), (D(2020, 6, 9), "AAA NEW"))
    members, moves, stale = run.members_all_year(record, [run.Change("OLD", "NEW", D(2020, 6, 9))], FIRST, LAST)
    assert members == ["AAA", "NEW"]
    assert moves == [] and stale == []


def test_a_rename_after_the_year_cannot_change_that_year() -> None:
    later = [run.Change("SSS", "TTT", D(2022, 5, 2))]
    both = rec((D(2019, 12, 20), "AAA SSS TTT"))
    assert run.members_all_year(both, later, FIRST, LAST)[0] == ["AAA", "SSS", "TTT"]
    swap = rec((D(2019, 12, 20), "AAA TTT"), (D(2020, 6, 1), "AAA SSS"))
    assert run.members_all_year(swap, later, FIRST, LAST)[0] == ["AAA"]


def test_a_membership_file_that_lags_a_rename_still_keeps_the_company() -> None:
    change = [run.Change("OLD", "NEW", D(2020, 6, 9))]
    record = rec((D(2019, 12, 20), "AAA OLD"), (D(2020, 6, 10), "AAA BBB OLD"), (D(2020, 6, 12), "AAA BBB NEW"))
    members, moves, stale = run.members_all_year(record, change, FIRST, LAST)
    assert members == ["AAA", "NEW"]
    assert stale == [{"row": "2020-06-10", "listed_as": "OLD", "read_as": "NEW", "changed_on": "2020-06-09"}]
    assert moves == [{"day": "2020-06-10", "entered": "BBB"}]


def test_a_rename_late_in_the_year_that_the_file_never_shows_is_priced_under_the_new_ticker() -> None:
    record = rec((D(2019, 12, 20), "AAA OLD"))
    assert run.members_all_year(record, [run.Change("OLD", "NEW", D(2020, 12, 15))], FIRST, LAST)[0] == ["AAA", "NEW"]


def test_an_old_ticker_is_not_read_as_new_once_the_change_is_long_past_or_the_new_one_is_listed() -> None:
    change = [run.Change("OLD", "NEW", D(2020, 3, 2))]
    assert run.company("OLD", D(2020, 9, 1), change) == ("OLD", None)
    assert run.company("OLD", D(2020, 3, 10), change, frozenset({"OLD", "NEW"})) == ("OLD", None)
    assert run.company("OLD", D(2020, 3, 10), change, frozenset({"OLD"}))[0] == "NEW"


def test_two_tickers_of_one_company_in_one_row_count_once_and_are_recorded() -> None:
    record = rec((D(2019, 12, 20), "AAA OLD NEW"), (D(2020, 6, 9), "AAA NEW"))
    members, moves, stale = run.members_all_year(record, [run.Change("OLD", "NEW", D(2020, 6, 9))], FIRST, LAST)
    assert members == ["AAA", "NEW"] and moves == []
    assert stale == [{"row": "2019-12-20", "listed_as": "OLD", "read_as": "NEW", "same_company_as": "NEW"}]
    merged = [run.Change("DISCA", "WBD", D(2020, 4, 11)), run.Change("DISCK", "WBD", D(2020, 4, 11))]
    record = rec((D(2019, 12, 20), "AAA DISCA DISCK"), (D(2020, 4, 11), "AAA WBD"))
    assert run.members_all_year(record, merged, FIRST, LAST)[0] == ["AAA", "WBD"]


def test_a_lagging_file_follows_a_second_rename() -> None:
    changes = [run.Change("A", "B", D(2020, 6, 1)), run.Change("B", "C", D(2020, 6, 8))]
    assert run.company("A", D(2020, 6, 10), changes, frozenset({"A"}))[0] == "C"


def test_an_old_change_does_not_link_a_ticker_reused_by_another_company() -> None:
    changes = [run.Change("OLD", "NEW", D(2018, 3, 1))]
    assert run.company("OLD", D(2020, 1, 2), changes)[0] == "OLD"
    assert run.company("OLD", D(2018, 2, 28), changes)[0] == "NEW"


def test_company_follows_a_chain_of_changes() -> None:
    changes = [run.Change("A", "B", D(2019, 1, 1)), run.Change("B", "C", D(2021, 1, 1))]
    assert run.company("A", D(2018, 6, 1), changes)[0] == "C"
    assert run.company("B", D(2020, 6, 1), changes)[0] == "C"


def test_rank_is_by_return_ties_a_to_z_and_members_without_prices_are_left_out() -> None:
    members = ["AAA", "BBB", "CCC", "NOPREV", "NOEND"]
    prev = {"AAA": 10.0, "BBB": 10.0, "CCC": 10.0, "NOEND": 10.0}
    end = {"AAA": 15.0, "BBB": 15.0, "CCC": 30.0, "NOPREV": 99.0}
    ranked, left_out = run.rank_year(members, prev, end)
    assert [t for t, _ in ranked] == ["CCC", "AAA", "BBB"]
    assert ranked[0][1] == pytest.approx(2.0)
    assert left_out == ["NOEND", "NOPREV"]


def test_a_second_share_class_of_the_same_company_is_skipped() -> None:
    members = ["GOOG", "GOOGL", "BRK.A", "BRK.B", "ZZZ"]
    prev = dict.fromkeys(members, 10.0)
    end = {"GOOG": 30.0, "GOOGL": 29.0, "BRK.A": 12.0, "BRK.B": 13.0, "ZZZ": 20.0}
    assert [t for t, _ in run.rank_year(members, prev, end)[0]] == ["GOOG", "ZZZ", "BRK.B"]


def test_value_is_the_stake_less_cost_scaled_by_price() -> None:
    got = run.value_at_end([(D(2020, 1, 2), 50.0), (run.END, 100.0)], D(2020, 1, 2))
    assert got["value"] == pytest.approx(10_000 * 0.9995 * 2)
    assert got["stopped_trading"] is False


def test_a_stock_that_stopped_trading_stays_at_its_last_price() -> None:
    got = run.value_at_end([(D(2020, 1, 2), 50.0), (D(2021, 3, 5), 20.0)], D(2020, 1, 2))
    assert got["value"] == pytest.approx(10_000 * 0.9995 * 0.4)
    assert got["stopped_trading"] is True and got["last_day"] == "2021-03-05"


def test_prices_before_the_buy_day_are_not_used() -> None:
    got = run.value_at_end([(D(2019, 12, 31), 1.0), (D(2020, 1, 2), 50.0)], D(2020, 1, 2))
    assert got["value"] == pytest.approx(10_000 * 0.9995)


def test_no_price_on_the_buy_day_means_the_next_name_is_bought() -> None:
    ranked = [("NOBAR", 3.0), ("NEXT", 2.0), ("THIRD", 1.0)]
    series = {"NOBAR": [(D(2020, 1, 3), 5.0)], "NEXT": [(D(2020, 1, 2), 5.0), (run.END, 10.0)], "THIRD": [(D(2020, 1, 2), 5.0)]}
    held, passed = run.buy(ranked, series, D(2020, 1, 2), 1)
    assert [h["ticker"] for h in held] == ["NEXT"] and passed == ["NOBAR"]


def test_a_difference_is_explained_only_when_the_typed_name_was_not_in_the_index_all_year() -> None:
    members = ["AAA", "BBB"]
    assert run.versus_typed("AAA", "AAA", members) == "same"
    assert run.versus_typed("AAA", "LATE", members) == "explained"
    assert run.versus_typed("AAA", "BBB", members) == "unexplained"


def _years(**change: dict) -> dict[int, dict]:
    years = {b: {"versus_typed": "same", "left_out": [], "pick": {"value": 12_000.0}, "index": {"value": 11_000.0}} for b in run.BUY_YEARS}
    for b, patch in change.items():
        years[int(b[1:])].update(patch)
    return years


def test_judge_passes_a_clean_rebuild() -> None:
    got = run.judge(_years())
    assert got["track_closed"] is False and got["five_year_picks"] == 60_000 and got["five_year_index"] == 55_000


def test_one_unexplained_difference_is_allowed_and_two_close_the_track() -> None:
    assert run.judge(_years(y2019={"versus_typed": "unexplained"}))["track_closed"] is False
    got = run.judge(_years(y2019={"versus_typed": "unexplained"}, y2023={"versus_typed": "unexplained"}))
    assert got["track_closed"] is True and got["lines_ok"]["1_unexplained_differences"] is False


def test_explained_differences_never_count() -> None:
    assert run.judge({b: {**y, "versus_typed": "explained"} for b, y in _years().items()})["track_closed"] is False


def test_five_missing_in_a_year_is_allowed_and_six_closes_the_track() -> None:
    assert run.judge(_years(y2020={"left_out": list("ABCDE")}))["track_closed"] is False
    got = run.judge(_years(y2020={"left_out": list("ABCDEF")}))
    assert got["track_closed"] is True and got["years_over_the_missing_limit"] == {2020: 6}


def test_the_five_year_line_uses_only_2022_to_2026_and_a_tie_does_not_close() -> None:
    low = {"pick": {"value": 1.0}}
    assert run.judge(_years(y2018=low, y2019=low, y2020=low, y2021=low))["track_closed"] is False
    assert run.judge({b: {**y, "pick": {"value": 11_000.0}} for b, y in _years().items()})["track_closed"] is False
    got = run.judge(_years(y2024={"pick": {"value": 1_000.0}}))
    assert got["track_closed"] is True and got["lines_ok"]["3_five_years_not_below_index"] is False


def test_a_bar_outside_the_allowed_span_is_refused() -> None:
    with pytest.raises(SystemExit):
        run.closes({"bars": {"AAA": [{"t": "2026-12-28T05:00:00Z", "c": 1.0}]}})
    assert run.closes({"bars": {"AAA": [{"t": "2026-12-24T05:00:00Z", "c": 2.5}]}}) == [("AAA", run.END, 2.5)]


def test_no_request_is_made_for_days_outside_the_allowed_span() -> None:
    with pytest.raises(SystemExit):
        run.fetch_bars(["AAA"], D(2026, 1, 2), D(2026, 12, 28), None, "PKx", "s")
    with pytest.raises(SystemExit):
        run.fetch_bars(["AAA"], D(2015, 12, 31), D(2016, 12, 30), None, "PKx", "s")


# ---------- the whole thing, download to result, against a made-up price service ----------

RATE = {"SPY": 0.10, "AAA": 0.30, "BBB": 0.20, "CCC": 0.10, "X": 0.50}
RENAMED = D(2021, 1, 1)  # company X: OLD until this day, NEW from it. In this made-up calendar it is also the 2021 buy day.


def _days() -> list[date]:
    return [D.fromordinal(n) for n in range(run.START.toordinal(), run.END.toordinal() + 1) if D.fromordinal(n).weekday() < 5]


def _price(name: str, day: date) -> float:
    return 100 * (1 + RATE[name]) ** ((day - run.START).days / 365.25)


def _service(calls: list[dict]):
    def get(url: str, query: dict, key: str, secret: str) -> dict:
        calls.append({"url": url, **query})
        if url == run.ACTIONS_URL:
            return {"corporate_actions": {"name_changes": [{"old_symbol": "OLD", "new_symbol": "NEW", "process_date": RENAMED.isoformat()}]}}
        start, end = D.fromisoformat(query["start"]), D.fromisoformat(query["end"])
        asof = D.fromisoformat(query["asof"]) if "asof" in query else None
        flat = []
        for sym in query["symbols"].split(","):
            for day in _days():
                if not start <= day <= end:
                    continue
                if sym in ("OLD", "NEW"):
                    mapped = asof is not None and ((sym == "OLD") == (asof < RENAMED))
                    if not mapped and (sym == "OLD") != (day < RENAMED):
                        continue
                    flat.append((sym, {"t": f"{day}T05:00:00Z", "c": _price("X", day)}))
                elif sym in RATE:
                    flat.append((sym, {"t": f"{day}T05:00:00Z", "c": _price(sym, day)}))
        at = int(query.get("page_token", 0))
        page: dict = {"bars": {}, "next_page_token": str(at + 1500) if at + 1500 < len(flat) else None}
        for sym, bar in flat[at : at + 1500]:
            page["bars"].setdefault(sym, []).append(bar)
        return page

    return get


def _public(url: str) -> bytes:
    if url == run.RECORD_LIST_URL:
        return b'[{"name": "S&P 500 Historical Components.csv", "download_url": "https://example.invalid/file", "sha": "abc"}, {"name": "README.md"}]'
    return b'date,tickers\n2015-12-31,"AAA,BBB,CCC,OLD"\n2021-01-01,"AAA,BBB,CCC,NEW"\n2026-01-02,"AAA,BBB,CCC,NEW"\n'


def test_download_then_result_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    calls: list[dict] = []
    monkeypatch.setattr(run, "RAW", tmp_path / "raw")
    monkeypatch.setattr(run, "PAUSE", 0)
    monkeypatch.setattr(run, "_get", _service(calls))
    monkeypatch.setattr(run, "_public", _public)
    assert run.fetch("PKfake", "fake") == 0
    assert all(c["end"] <= run.END.isoformat() and c["start"] >= run.START.isoformat() for c in calls)
    with pytest.raises(SystemExit):
        run.fetch("PKfake", "fake")  # complete downloads are never fetched again
    out = tmp_path / "result.json"
    assert run.part1(out) == 0
    result = __import__("json").loads(out.read_text())
    years = result["years"]
    # the leader of 2020 was renamed on the 2021 buy day: it is still the pick, under the ticker it had at year end
    y = years["2021"]
    assert y["pick"]["ticker"] == "OLD" and y["passed_over_no_price_on_buy_day"] == []
    assert y["pick"]["value"] == pytest.approx(10_000 * 0.9995 * _price("X", run.END) / _price("X", RENAMED))
    assert y["index"]["value"] == pytest.approx(10_000 * 0.9995 * _price("SPY", run.END) / _price("SPY", RENAMED))
    assert years["2022"]["pick"]["ticker"] == "NEW"
    assert [t for t, _ in y["ranked"]] == ["OLD", "AAA", "BBB", "CCC"]  # the full ranked list is kept
    assert all(v["left_out"] == [] and v["versus_typed"] == "explained" for v in years.values())
    assert result["judgement"]["track_closed"] is False
    assert "fake" not in capsys.readouterr().out
    with pytest.raises(SystemExit):
        run.part1(out)  # the first output is never overwritten


def test_a_year_with_too_few_prices_is_refused_and_nothing_is_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    good = _service([])

    def get(url: str, query: dict, key: str, secret: str) -> dict:
        if url == run.BARS_URL and query["symbols"] != "SPY":
            return {"bars": {}, "next_page_token": None}
        return good(url, query, key, secret)

    monkeypatch.setattr(run, "RAW", tmp_path / "raw")
    monkeypatch.setattr(run, "PAUSE", 0)
    monkeypatch.setattr(run, "_get", get)
    monkeypatch.setattr(run, "_public", _public)
    with pytest.raises(SystemExit):
        run.fetch("PKfake", "fake")
    assert not list((tmp_path / "raw").glob("closes_*.json")) and not (tmp_path / "raw" / "complete.json").exists()
    with pytest.raises(SystemExit):
        run.part1(tmp_path / "result.json")


def test_a_changed_membership_file_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run, "RAW", tmp_path)
    monkeypatch.setattr(run, "_public", _public)
    run._save("sources.json", run.fetch_record())
    assert run.load_record()[-1][0] == D(2026, 1, 2)
    (tmp_path / "membership.csv").write_bytes(b'date,tickers\n2026-01-02,"AAA"\n')
    with pytest.raises(SystemExit):
        run.load_record()


def test_index_fund_prices_that_stop_early_are_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    good = _service([])

    def get(url: str, query: dict, key: str, secret: str) -> dict:
        page = good(url, query, key, secret)
        if url == run.BARS_URL and query["symbols"] == "SPY":
            page["bars"]["SPY"] = [b for b in page["bars"].get("SPY", []) if b["t"][:10] <= "2026-06-30"]
        return page

    monkeypatch.setattr(run, "RAW", tmp_path / "raw")
    monkeypatch.setattr(run, "PAUSE", 0)
    monkeypatch.setattr(run, "_get", get)
    monkeypatch.setattr(run, "_public", _public)
    with pytest.raises(SystemExit):
        run.fetch("PKfake", "fake")
    assert not (tmp_path / "raw" / "spy.json").exists()
