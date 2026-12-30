"""Checks for the monthly page on made-up data. No network, no real prices."""

from __future__ import annotations

import importlib.util
import json
import sys
import urllib.error
from datetime import date
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("yearly_leader_monthly", Path(__file__).with_name("monthly.py"))
monthly = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = monthly
_spec.loader.exec_module(monthly)
run = monthly.run

D = date
K = 1 - monthly.COST
B1, B2, B3, NOW = D(2022, 1, 3), D(2023, 1, 3), D(2024, 1, 2), D(2024, 6, 28)


def test_bought_is_the_stake_less_cost_scaled_by_price_and_needs_a_buy_day_price() -> None:
    assert monthly.bought({B1: 50.0, NOW: 75.0}, B1, NOW, 10_000, "AAA") == pytest.approx(10_000 * K * 1.5)
    with pytest.raises(monthly.Missing):
        monthly.bought({B2: 50.0, NOW: 75.0}, B1, NOW, 10_000, "AAA")


def test_a_stopped_stock_stays_at_its_last_price_and_later_prices_are_not_used() -> None:
    assert monthly.bought({B1: 50.0, B2: 20.0}, B1, NOW, 10_000, "AAA") == pytest.approx(10_000 * K * 0.4)
    assert monthly.bought({B1: 50.0, B2: 60.0, NOW: 999.0}, B1, B2, 10_000, "AAA") == pytest.approx(10_000 * K * 1.2)


def test_rebalanced_with_one_purchase_equals_hold() -> None:
    assert monthly.rebalanced([(B1, "AAA")], {"AAA": {B1: 10.0, NOW: 30.0}}, NOW) == pytest.approx(10_000 * K * 3)


def test_rebalanced_splits_equally_at_the_second_buy_day() -> None:
    series = {"AAA": {B1: 10.0, B2: 20.0, NOW: 20.0}, "BBB": {B2: 5.0, NOW: 10.0}}
    pot = 10_000 * K * 2 + 10_000 * K  # AAA doubled, plus the new money less its cost; no cost on the rebalancing itself
    assert monthly.rebalanced([(B1, "AAA"), (B2, "BBB")], series, NOW) == pytest.approx(pot / 2 * 1 + pot / 2 * 2)


def test_a_company_picked_twice_is_one_share() -> None:
    series = {"AAA": {B1: 10.0, B2: 20.0, B3: 20.0, NOW: 40.0}, "BBB": {B2: 5.0, B3: 5.0, NOW: 5.0}}
    pot2 = 10_000 * K * 2 + 10_000 * K
    pot3 = pot2 + 10_000 * K  # nothing moved between B2 and B3; AAA is picked again and still gets one share of two
    assert monthly.rebalanced([(B1, "AAA"), (B2, "BBB"), (B3, "AAA")], series, NOW) == pytest.approx(pot3 / 2 * 2 + pot3 / 2 * 1)


def test_a_stopped_company_gets_no_share_and_its_cash_joins_the_split() -> None:
    gone_at = D(2022, 9, 1)
    series = {"AAA": {B1: 10.0, gone_at: 4.0}, "BBB": {B2: 5.0, NOW: 10.0}}
    pot = 10_000 * K * 0.4 + 10_000 * K
    assert monthly.rebalanced([(B1, "AAA"), (B2, "BBB")], series, NOW) == pytest.approx(pot * 2)


def test_rebalanced_refuses_a_live_company_with_no_price_on_a_buy_day() -> None:
    with pytest.raises(monthly.Missing):
        monthly.rebalanced([(B1, "AAA"), (B2, "BBB")], {"AAA": {B1: 10.0, NOW: 9.0}, "BBB": {B2: 5.0, NOW: 10.0}}, NOW)


def _made_up() -> tuple[list, dict, dict, dict]:
    tens = tuple(f"T{i}" for i in range(10))
    purchases = [monthly.Purchase(2022, B1, "AAA", tens), monthly.Purchase(2023, B2, "BBB", tens)]
    flat = {B1: 10.0, B2: 10.0, NOW: 10.0}
    stocks = {(2022, "AAA"): {B1: 10.0, B2: 20.0, NOW: 30.0}, (2023, "BBB"): {B2: 5.0, NOW: 2.5}}
    stocks |= {(y, t): ({B1: 10.0, B2: 10.0, NOW: 20.0} if t == "T0" else flat) for y in (2022, 2023) for t in tens}
    funds = {"SPY": {B1: 100.0, B2: 80.0, NOW: 120.0}, "SPMO": {B1: 50.0, B2: 50.0, NOW: 100.0}, "SSO": {B1: 40.0, B2: 20.0, NOW: 40.0}}
    companies = {(2022, "AAA"): "AAA", (2023, "BBB"): "BBB"}
    return purchases, stocks, funds, companies


def test_the_six_lines_on_a_worked_example() -> None:
    rec = monthly.record_values(*_made_up(), NOW)
    s = 10_000 * K
    assert rec["money_in"] == 20_000
    assert rec["lines"]["Hold"] == pytest.approx(s * 3 + s * 0.5)
    assert rec["lines"]["S&P 500"] == pytest.approx(s * 1.2 + s * 1.5)
    assert rec["lines"]["SPMO"] == pytest.approx(s * 2 + s * 2)
    assert rec["lines"]["SSO"] == pytest.approx(s * 1 + s * 2)
    assert rec["lines"]["Top 10"] == pytest.approx((s / 10) * (2 + 9) + (s / 10) * (2 + 9))
    pot = s * 2 + s
    assert rec["lines"]["Rebalanced"] == pytest.approx(pot / 2 * 1.5 + pot / 2 * 0.5)
    assert [(x["ticker"], x["value"] > x["index"]) for x in rec["picks"]] == [("AAA", True), ("BBB", False)]
    assert list(rec["lines"]) == list(monthly.LINES)


def test_flags_name_a_pick_under_the_worst_pick_line_and_the_early_stop_line() -> None:
    quiet = {"picks": [{"ticker": "AAA", "year": 2027, "value": 9_000.0}], "lines": {"Hold": 9_000.0, "S&P 500": 10_000.0}}
    assert len(monthly.flags(quiet)) == 1 and "above the Part 2 early-stop line" in monthly.flags(quiet)[0]
    loud = {"picks": [{"ticker": "AAA", "year": 2027, "value": 3_999.0}], "lines": {"Hold": 3_999.0, "S&P 500": 10_000.0}}
    assert len(monthly.flags(loud)) == 2 and "$4,000" in monthly.flags(loud)[0] and "BELOW the Part 2 early-stop" in monthly.flags(loud)[1]


def test_history_picks_come_from_the_saved_file_under_the_chosen_rule() -> None:
    got = monthly.history_purchases()
    assert [(p.year, p.ticker) for p in got] == [(2022, "DVN"), (2023, "OXY"), (2024, "NVDA"), (2025, "PLTR"), (2026, "WDC")]
    assert all(len(p.top10) == 10 and p.buy_day.year == p.year and p.buy_day.month == 1 for p in got)


def test_no_clean_record_is_invented(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(monthly, "PICKS", tmp_path / "picks.json")
    assert monthly.clean_purchases() == []


# ---------- the whole page against a made-up price service ----------

LIST = b'date,tickers\n2021-12-01,"AAA,BBB,CCC"\n2023-12-18,"AAA,BBB,CCC"\n2024-06-24,"AAA,BBB,CCC"\n'  # the made-up index list
BORN: dict[str, date] = {}  # made-up tickers whose prices start late, set per test
HOLE: dict[str, tuple[date, date]] = {}  # made-up tickers with a stretch of missing prices, set per test
CUT: dict[str, date] = {}  # made-up tickers whose prices end early, set per test
RATE = {"SPY": 0.10, "SPMO": 0.15, "SSO": 0.18, "AAA": 0.40, "BBB": -0.20, "CCC": 0.05}
ASOF = D(2024, 6, 28)


def _all_days() -> list[date]:
    return [D.fromordinal(n) for n in range(D(2021, 12, 1).toordinal(), ASOF.toordinal() + 1) if D.fromordinal(n).weekday() < 5]


def _days() -> list[date]:
    return _all_days()


def _price(name: str, day: date) -> float:
    return 100 * (1 + RATE.get(name, 0.0)) ** ((day - D(2021, 12, 1)).days / 365.25)


def _service(calls: list[dict], fail: str | None = None):
    def get(url: str, query: dict, key: str, secret: str) -> dict:
        calls.append({"url": url, **query})
        if url == run.ACTIONS_URL:
            if fail == "changes":
                raise urllib.error.HTTPError(url, 500, "down", None, None)
            if fail == "nochanges":
                return {}
            return {"corporate_actions": {"name_changes": [{"old_symbol": "ZZA", "new_symbol": "ZZB", "process_date": "2022-06-01"}]}}
        symbols = query["symbols"].split(",")
        if fail == "login":
            raise urllib.error.HTTPError(url, 401, "no", None, None)
        start, end = D.fromisoformat(query["start"]), D.fromisoformat(query["end"])
        flat = [(s, {"t": f"{d}T05:00:00Z", "c": _price(s, d)}) for s in symbols if not (fail == "stock" and s == "T3") for d in _days()
                if start <= d <= end and not (s in CUT and d > CUT[s]) and not (s in BORN and d < BORN[s]) and not (s in HOLE and HOLE[s][0] <= d <= HOLE[s][1])]
        at = int(query.get("page_token", 0))
        out: dict = {"bars": {}, "next_page_token": str(at + 2000) if at + 2000 < len(flat) else None}
        for s, bar in flat[at : at + 2000]:
            out["bars"].setdefault(s, []).append(bar)
        return out

    return get


def _public(url: str) -> bytes:
    if url == run.RECORD_LIST_URL:
        return b'[{"name": "S&P 500 Historical Components.csv", "download_url": "https://example.invalid/file"}]'
    return LIST


def _setup(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fail: str | None = None) -> list[dict]:
    calls: list[dict] = []
    tens = tuple(f"T{i}" for i in range(10))
    monkeypatch.setattr(sys.modules[__name__], "CUT", {})
    monkeypatch.setattr(run, "PAUSE", 0)
    monkeypatch.setattr(run, "_get", _service(calls, fail))
    monkeypatch.setattr(run, "_public", _public)
    monkeypatch.setattr(monthly, "PICKS", tmp_path / "picks.json")
    monkeypatch.setattr(monthly, "history_purchases", lambda: [monthly.Purchase(2022, D(2022, 1, 3), "AAA", tens), monthly.Purchase(2023, D(2023, 1, 2), "BBB", tens)])
    return calls


def test_the_page_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _setup(monkeypatch, tmp_path)
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 0 and "Everything this page needs was read." in text
    assert f"prices through {ASOF}" in text
    s = 10_000 * K
    hold = s * _price("AAA", ASOF) / _price("AAA", D(2022, 1, 3)) + s * _price("BBB", ASOF) / _price("BBB", D(2023, 1, 2))
    index = s * _price("SPY", ASOF) / _price("SPY", D(2022, 1, 3)) + s * _price("SPY", ASOF) / _price("SPY", D(2023, 1, 2))
    assert f"| Hold | ${hold:,.0f} |" in text and f"| S&P 500 | ${index:,.0f} | the yardstick |" in text
    assert [line.split(" | ")[0].strip("| ") for line in text.splitlines() if line.startswith("| ") and line.split(" | ")[0].strip("| ") in monthly.LINES] == list(monthly.LINES)
    assert "Not started. No pick has been saved" in text  # the clean record is never invented
    assert "1. AAA" in text and "January's pick would be AAA" in text  # this year's race
    assert "fakesecret" not in text and "PKfake" not in text
    assert all(c["url"] in (run.BARS_URL, run.ACTIONS_URL) for c in calls)  # market data only: no order or account call
    assert all(c["end"] <= ASOF.isoformat() for c in calls)


def test_a_failed_login_shows_no_figures(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path, fail="login")
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "HTTP 401" in text and "$" not in text and "fakesecret" not in text


def test_a_missing_stock_blanks_only_the_section_that_needed_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path, fail="stock")
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "The history record: could not read any price for T3" in text
    assert "| Hold |" not in text  # no history figures at all, not a partial table
    assert "1. AAA" in text  # the race did not depend on it


def test_a_failed_source_that_everything_needs_blanks_everything(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path, fail="changes")
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "Ticker changes: a source failed (HTTP 500)" in text and "| Hold |" not in text and "1. AAA" not in text


def test_a_saved_clean_record_is_shown_with_its_flags(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path)
    tens = [f"T{i}" for i in range(10)]
    monkeypatch.setattr(monthly, "clean_purchases", lambda: [monthly.Purchase(2023, D(2023, 1, 2), "BBB", tuple(tens))])
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 0 and "Not started." not in text
    assert text.count("| Hold |") == 2 and "half the comparison" in text


def test_saved_picks_must_be_sound(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(monthly, "PICKS", tmp_path / "picks.json")
    tens = [f"T{i}" for i in range(10)]
    good = {"year": 2027, "buy_day": "2027-01-04", "ticker": "T0", "top10": tens}
    (tmp_path / "picks.json").write_text(json.dumps({"purchases": [good]}))
    assert [p.ticker for p in monthly.clean_purchases()] == ["T0"]
    for bad in ({**good, "top10": tens[:9]}, {**good, "buy_day": "2026-01-05", "year": 2026}, {**good, "buy_day": "2028-01-04"}):
        (tmp_path / "picks.json").write_text(json.dumps({"purchases": [bad]}))
        with pytest.raises(monthly.Missing):
            monthly.clean_purchases()
    _setup(monkeypatch, tmp_path)
    (tmp_path / "picks.json").write_text(json.dumps({"purchases": [{**good, "top10": tens[:9]}]}))
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "The clean record: could not read a sound saved pick" in text and text.count("| Hold |") == 1


def test_a_fund_or_index_series_that_stops_early_blanks_the_page(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(sys.modules[__name__], "CUT", {"SPMO": D(2024, 5, 31)})
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "Prices for SPMO do not run to" in text and "$" not in text
    monkeypatch.setattr(sys.modules[__name__], "CUT", {"SPY": D(2024, 5, 31)})
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "well before" in text and "$" not in text


def test_a_short_gap_in_a_stock_is_not_called_a_stop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(sys.modules[__name__], "CUT", {"T4": D(2024, 6, 26)})
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "The history record: could not read T4 after 2024-06-26" in text and "| Hold |" not in text and "stopped" not in text


def test_a_stock_that_stopped_long_ago_is_held_at_its_last_price_and_named(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(sys.modules[__name__], "CUT", {"T4": D(2023, 9, 1)})
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 0 and "| Hold |" in text
    assert "T4 (January 2022 list): prices end on 2023-09-01. Treated as stopped trading" in text


def test_race_members_without_prices_are_reported_and_too_many_blank_the_race(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(sys.modules[__name__], "CUT", {"AAA": D(2024, 6, 27)})
    monkeypatch.setattr(monthly, "history_purchases", lambda: [monthly.Purchase(2023, D(2023, 1, 2), "BBB", tuple(f"T{i}" for i in range(10)))])
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "1. CCC" in text and "left out (AAA); the list may be missing a leader" in text
    monkeypatch.setattr(run, "MAX_MISSING", 0)
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "This year's race: could not read prices for 1 of the 3 index members" in text and "1. CCC" not in text


def test_a_broken_connection_is_reported_not_raised(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path)
    import http.client

    def get(url: str, query: dict, key: str, secret: str) -> dict:
        raise http.client.IncompleteRead(b"")

    monkeypatch.setattr(run, "_get", get)
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "IncompleteRead" in text and "$" not in text


def test_the_january_page_says_the_year_is_finished() -> None:
    racing = {"year": 2023, "through": D(2023, 12, 29), "members": 3, "left_out": [], "first_traded": {}, "top": [("AAA", 0.4)], "list_dated": D(2023, 12, 18)}
    text = monthly.page(D(2023, 12, 29), "x", "y", racing, [], year_over=True)
    assert "That year is finished. By the rule, January's pick is AAA" in text and "if the year ended today" not in text.lower()


def test_main_refuses_without_a_paper_login(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setenv("ALPACA_API_KEY", "AKlive")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "x")
    assert monthly.main(["monthly.py"]) == 1
    assert "paper data login is missing" in capsys.readouterr().out


def test_final_session_rolls_back_over_a_weekend() -> None:
    assert monthly.final_session(2026) == D(2026, 12, 31)  # a Thursday
    assert monthly.final_session(2022) == D(2022, 12, 30)  # the 31st was a Saturday
    assert monthly.final_session(2023) == D(2023, 12, 29)  # the 31st was a Sunday


def test_a_january_page_missing_the_years_last_day_names_no_pick(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(sys.modules[__name__], "_days", lambda: [d for d in _all_days() if d <= D(2023, 12, 28)])
    text, code = monthly.build(D(2024, 1, 1), "PKfake", "fakesecret")
    assert code == 1 and "before the final trading day of 2023 (2023-12-29)" in text
    assert "January's pick" not in text and "1. AAA" not in text
    assert "asked for 2024-01-01" in text
    monkeypatch.setattr(sys.modules[__name__], "_days", lambda: [d for d in _all_days() if d <= D(2023, 12, 29)])
    text, code = monthly.build(D(2024, 1, 1), "PKfake", "fakesecret")
    assert code == 0 and "That year is finished. By the rule, January's pick is AAA" in text


def test_a_saved_pick_must_lead_its_own_top_ten(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(monthly, "PICKS", tmp_path / "picks.json")
    tens = [f"T{i}" for i in range(10)]
    for bad in ({"year": 2027, "buy_day": "2027-01-04", "ticker": "ZZZ", "top10": tens}, {"year": 2027, "buy_day": "2027-01-04", "ticker": "A", "top10": "ABCDEFGHIJ"}):
        (tmp_path / "picks.json").write_text(json.dumps({"purchases": [bad]}))
        with pytest.raises(monthly.Missing):
            monthly.clean_purchases()
    _setup(monkeypatch, tmp_path)
    (tmp_path / "picks.json").write_text(json.dumps({"purchases": [{"year": 2027, "buy_day": "2027-01-04", "ticker": None, "top10": None}]}))
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "The clean record: could not read a sound saved pick" in text and text.count("| Hold |") == 1
    (tmp_path / "picks.json").write_text(json.dumps({"purchases": None}))
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "The clean record: a source failed (TypeError)" in text and text.count("| Hold |") == 1


def test_an_out_of_date_index_list_blanks_the_race(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(sys.modules[__name__], "LIST", b'date,tickers\n2021-12-01,"AAA,BBB,CCC"\n')
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "This year's race: could not read an up-to-date index list (its last change is dated 2021-12-01)" in text
    assert "1. AAA" not in text and "January's pick" not in text and "| Hold |" in text


def test_a_blank_page_does_not_claim_prices(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path, fail="login")
    text, _ = monthly.build(ASOF, "PKfake", "fakesecret")
    assert text.startswith(f"# Yearly leader: monthly page, no usable prices (asked for {ASOF})")


def test_an_empty_ticker_change_answer_is_a_failed_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path, fail="nochanges")
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "Ticker changes: could not read any ticker change on record" in text
    assert "| Hold |" not in text and "1. AAA" not in text and "January's pick" not in text


def test_the_race_counts_a_mid_year_joiner_and_names_a_company_that_first_traded_this_year(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(sys.modules[__name__], "LIST", b'date,tickers\n2021-12-01,"AAA,BBB,CCC"\n2024-05-20,"AAA,BBB,CCC,JJJ,NEW"\n')
    monkeypatch.setitem(RATE, "JJJ", 0.90)  # joined the index in May: counts under the chosen rule, and leads
    monkeypatch.setitem(BORN, "NEW", D(2024, 3, 1))  # first traded this year: no full-year return, not ranked, named
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 0 and "1. JJJ" in text and "among 5 companies in the index at that close" in text
    assert "first traded this year" in text and "NEW (2024-03-01)" in text and "Left out" not in text


def test_the_page_and_the_back_test_agree_on_who_is_in_the_index_at_a_close() -> None:
    spec = importlib.util.spec_from_file_location("yearly_leader_year_end_for_monthly", Path(__file__).with_name("year_end.py"))
    ye = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ye)
    record = [(D(2019, 12, 1), frozenset({"AAA", "BBB", "CCC"})), (D(2020, 6, 1), frozenset({"AAA", "BBB", "JJJ"}))]
    changes = [run.Change("BBB", "BBX", D(2020, 9, 1)), run.Change("AAA", "AAX", D(2021, 2, 1))]
    args = (record, changes, D(2020, 1, 2), D(2020, 12, 31))
    assert monthly.members_at_close(*args) == ye.members_at_close(*args) == ["AAA", "BBX", "JJJ"]


def test_a_company_with_older_prices_and_a_hole_is_left_out_not_called_new(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(sys.modules[__name__], "LIST", b'date,tickers\n2021-12-01,"AAA,BBB,CCC"\n2024-05-20,"AAA,BBB,CCC,GAP"\n')
    monkeypatch.setitem(HOLE, "GAP", (D(2023, 1, 1), D(2024, 2, 29)))  # traded in 2022, nothing through February 2024, prices again from March
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert "first traded this year" not in text and "Left out for no usable prices" in text and "GAP" in text


def test_a_missed_save_is_said_out_loud(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(monthly, "FIRST_PICK_YEAR", 2024)  # the made-up prices end in 2024, so the clean record is made to start there
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "no pick is saved for January 2024, though the first trading day of that January has passed" in text
    assert "No pick has been saved, though the first paper purchase was due" in text and "saved yet" not in text
    assert "| Hold |" in text and "1. AAA" in text  # the rest of the page is still shown


def test_a_later_january_without_a_pick_is_flagged_beside_the_saved_ones(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(monthly, "FIRST_PICK_YEAR", 2023)
    tens = tuple(f"T{i}" for i in range(10))
    monkeypatch.setattr(monthly, "clean_purchases", lambda: [monthly.Purchase(2023, D(2023, 1, 2), "BBB", tens)])
    text, code = monthly.build(ASOF, "PKfake", "fakesecret")
    assert code == 1 and "no pick is saved for January 2024" in text and "January 2023," not in text
    assert text.count("| Hold |") == 2  # the saved pick's record is still shown


def test_the_buy_day_itself_is_not_yet_a_missed_save(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(monthly, "FIRST_PICK_YEAR", 2024)
    on_the_day, _ = monthly.build(D(2024, 1, 1), "PKfake", "fakesecret")  # the made-up year's first trading day
    day_after, _ = monthly.build(D(2024, 1, 2), "PKfake", "fakesecret")
    assert "no pick is saved for January" not in on_the_day and "no pick is saved for January 2024" in day_after


def test_no_pick_is_asked_for_after_the_last_january(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(monthly, "FIRST_PICK_YEAR", 2022)
    monkeypatch.setattr(monthly, "LAST_PICK_YEAR", 2023)
    text, _ = monthly.build(ASOF, "PKfake", "fakesecret")
    assert "no pick is saved for January 2022, 2023, though" in text and "2024, though" not in text
