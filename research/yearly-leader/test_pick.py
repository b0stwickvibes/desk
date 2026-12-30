"""Checks for the January pick step on made-up data. No network, no real prices."""

from __future__ import annotations

import importlib.util
import json
import sys
import urllib.error
from datetime import date
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("yearly_leader_pick", Path(__file__).with_name("pick.py"))
pick = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = pick
_spec.loader.exec_module(pick)
monthly, run = pick.monthly, pick.run

D = date
NAMES = [f"M{i:02d}" for i in range(12)]  # M00 gains most over the year, M11 least
RATE = {n: 1.2 - 0.1 * i for i, n in enumerate(NAMES)} | {"SPY": 0.1, "JOIN": 2.0, "NEW": 5.0, "GOOG": 3.0, "GOOGL": 2.9}
BORN = {"NEW": D(2026, 3, 2)}
NO_BUY: set[str] = set()  # names with no price on the buy day, set per test
RENAMED: set[str] = set()  # tickers that stop answering when asked for by a date after the year end, set per test
ROWS = '2025-06-02,"' + ",".join(NAMES) + '"\n2026-09-21,"' + ",".join(NAMES + ["JOIN", "NEW", "GOOG", "GOOGL"]) + '"\n'


def _days() -> list[date]:
    span = range(D(2025, 12, 1).toordinal(), D(2027, 1, 8).toordinal() + 1)
    return [d for d in map(D.fromordinal, span) if d.weekday() < 5 and d != D(2027, 1, 1)]


def _get(url: str, query: dict, key: str, secret: str) -> dict:
    if url == run.ACTIONS_URL:
        return {"corporate_actions": {"name_changes": [{"old_symbol": "ZZA", "new_symbol": "ZZB", "process_date": "2022-06-01"}]}}
    start, end = D.fromisoformat(query["start"]), D.fromisoformat(query["end"])
    out: dict = {"bars": {}, "next_page_token": None}
    for s in query["symbols"].split(","):
        if s in RENAMED and D.fromisoformat(query.get("asof", "2026-12-31")) > D(2026, 12, 31):
            continue
        if s not in RATE:
            raise urllib.error.HTTPError(url, 400, "unknown", None, None)
        for d in _days():
            if start <= d <= end and not (s in BORN and d < BORN[s]) and not (s in NO_BUY and d == D(2027, 1, 4)):
                price = 100 * (1 + RATE[s]) ** ((d - D(2025, 12, 1)).days / 365.25)
                out["bars"].setdefault(s, []).append({"t": f"{d}T05:00:00Z", "c": price})
    return out


def _public(url: str) -> bytes:
    if url == run.RECORD_LIST_URL:
        return b'[{"name": "S&P 500 Historical Components.csv", "download_url": "https://example.invalid/file"}]'
    return ("date,tickers\n" + ROWS).encode()


@pytest.fixture()
def made_up(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    monkeypatch.setattr(run, "PAUSE", 0)
    monkeypatch.setattr(run, "_get", _get)
    monkeypatch.setattr(run, "_public", _public)
    monkeypatch.setattr(monthly, "PICKS", tmp_path / "picks.json")
    monkeypatch.setattr(pick, "KEPT", tmp_path / "raw_pick")
    monkeypatch.setattr(pick, "SEEN", tmp_path / "pick_seen.json")
    monkeypatch.setenv("ALPACA_API_KEY", "PKfake")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "fakesecret")
    monkeypatch.setattr(sys.modules[__name__], "NO_BUY", set())
    monkeypatch.setattr(sys.modules[__name__], "RENAMED", set())
    monkeypatch.setattr(pick, "today", lambda: D(2027, 1, 1))
    assert pick.main(["pick.py", "2027"]) == 0  # the look on New Year's Day, before the buy day: the pick is on time
    capsys.readouterr()
    monkeypatch.setattr(pick, "today", lambda: D(2027, 1, 5))
    return tmp_path


def test_a_look_ranks_the_finished_year_and_saves_nothing(made_up: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert pick.main(["pick.py", "2027"]) == 0
    text = capsys.readouterr().out
    assert "among 16 companies in the index at the close of 2026-12-31" in text and " 1. GOOG " in text and "GOOGL" not in text.split("Buy day")[0].split("Not ranked")[0]
    assert "NEW (2026-03-02)" in text and "Nothing saved" in text and not monthly.PICKS.exists()


def test_save_writes_a_pick_the_monthly_page_can_read_and_both_scripts_agree(made_up: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert pick.main(["pick.py", "2027", "--save"]) == 0
    saved = json.loads(monthly.PICKS.read_text())["purchases"]
    assert saved[0]["ticker"] == "GOOG" and saved[0]["top10"] == ["GOOG", "JOIN", *NAMES[:8]] and saved[0]["buy_day"] == "2027-01-04"
    assert saved[0]["first_traded_not_ranked"] == ["NEW"] and [(p.year, p.ticker) for p in monthly.clean_purchases()] == [(2027, "GOOG")]
    assert "no order was placed" in capsys.readouterr().out
    assert pick.main(["pick.py", "2027", "--save"]) == 1 and "already saved" in capsys.readouterr().out
    assert len(json.loads(monthly.PICKS.read_text())["purchases"]) == 1


def test_a_name_with_no_price_on_the_buy_day_is_passed_over_by_both_scripts(made_up: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(sys.modules[__name__], "NO_BUY", {"GOOG"})
    assert pick.main(["pick.py", "2027", "--save"]) == 0
    saved = json.loads(monthly.PICKS.read_text())["purchases"][0]
    assert saved["top10"] == ["JOIN", *NAMES[:9]]
    assert saved["passed_over_no_buy_day_price"] == ["GOOG"]  # the saved record says who was skipped, not only the screen
    assert "Passed over for no price on the buy day: GOOG" in capsys.readouterr().out


@pytest.mark.parametrize(("now", "why"), [(D(2027, 1, 4), "finished trading day"), (D(2026, 12, 31), "final trading day of 2026"), (D(2027, 1, 1), "finished trading day"), (D(2027, 1, 2), "finished trading day")])
def test_nothing_is_saved_before_the_buy_day_is_over(made_up: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], now: date, why: str) -> None:
    monkeypatch.setattr(pick, "today", lambda: now)
    monkeypatch.setattr(sys.modules[__name__], "_days", lambda: [d for d in _DAYS if d <= now])
    assert pick.main(["pick.py", "2027", "--save"]) == 1
    assert why in capsys.readouterr().out and not monthly.PICKS.exists()


_DAYS = _days()


def test_a_disagreeing_second_script_stops_the_save(made_up: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(pick, "check", lambda kept: {"pick": "M00", "top10": NAMES[:10], "members": 16, "left_out": [], "first_traded": ["NEW"]})
    assert pick.main(["pick.py", "2027", "--save"]) == 1
    assert "the second script disagrees" in capsys.readouterr().out and not monthly.PICKS.exists()


def test_a_missing_login_or_an_early_year_never_starts(made_up: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    assert pick.main(["pick.py", "2026", "--save"]) == 2
    monkeypatch.setenv("ALPACA_API_KEY", "AKlive")
    assert pick.main(["pick.py", "2027"]) == 1 and "paper data login is missing" in capsys.readouterr().out


def test_a_leader_renamed_after_the_year_end_is_still_priced_under_its_year_end_ticker(made_up: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys.modules[__name__], "RENAMED", {"GOOG"})
    assert pick.main(["pick.py", "2027", "--save"]) == 0
    assert json.loads(monthly.PICKS.read_text())["purchases"][0]["ticker"] == "GOOG"


def test_a_buy_day_that_is_not_the_calendars_first_trading_day_is_refused(made_up: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(sys.modules[__name__], "NO_BUY", {"SPY"})  # the fund's January 4 price is missing, so prices make January 5 look first
    monkeypatch.setattr(pick, "today", lambda: D(2027, 1, 6))
    assert pick.main(["pick.py", "2027", "--save"]) == 1
    assert "the calendar says 2027-01-04" in capsys.readouterr().out and not monthly.PICKS.exists()
    assert [pick.first_session(b) for b in (2027, 2028, 2029, 2034)] == [D(2027, 1, 4), D(2028, 1, 3), D(2029, 1, 2), D(2034, 1, 3)]


def test_an_unsound_saved_file_is_left_exactly_as_it_was(made_up: Path, capsys: pytest.CaptureFixture[str]) -> None:
    before = json.dumps({"purchases": [{"year": 2028, "buy_day": "2028-01-03", "ticker": "AAA", "top10": ["AAA"]}]})
    monthly.PICKS.write_text(before)
    assert pick.main(["pick.py", "2027", "--save"]) == 1
    assert "Nothing saved" in capsys.readouterr().out and monthly.PICKS.read_text() == before and not list(made_up.glob("*.new"))


def test_a_second_script_that_stops_is_never_read_as_agreement(made_up: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    broken = made_up / "broken check.py"
    broken.write_text("raise SystemExit('made-up failure')\n")
    monkeypatch.setattr(pick, "CHECK", broken)
    assert pick.main(["pick.py", "2027", "--save"]) == 1
    assert "an answer from the second script" in capsys.readouterr().out and not monthly.PICKS.exists()


def test_a_second_script_that_hangs_is_a_plain_refusal(made_up: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def hang(*args: object, **kwargs: object) -> None:
        raise pick.subprocess.TimeoutExpired(cmd="pick_check.py", timeout=120)

    monkeypatch.setattr(pick.subprocess, "run", hang)
    assert pick.main(["pick.py", "2027", "--save"]) == 1
    out = capsys.readouterr().out
    assert "did not finish in two minutes" in out and "Nothing saved." in out and not monthly.PICKS.exists()


def _fresh(monkeypatch: pytest.MonkeyPatch, now: date, until: date = D(2027, 1, 8)) -> None:
    """No look has happened yet, and today is `now`."""
    pick.SEEN.unlink()
    monkeypatch.setattr(pick, "today", lambda: now)
    span = range(D(2025, 12, 1).toordinal(), until.toordinal() + 1)
    monkeypatch.setattr(sys.modules[__name__], "_days", lambda: [d for d in map(D.fromordinal, span) if d.weekday() < 5 and d != D(2027, 1, 1)])


def test_the_look_stamps_the_day_once_and_an_on_time_pick_is_not_late(made_up: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    first = pick.SEEN.read_text()
    assert json.loads(first)["2027"]["seen_on"] == "2027-01-01" and "c" not in first and "100." not in first  # names and a date, no prices
    monkeypatch.setattr(pick, "today", lambda: D(2027, 1, 7))
    assert pick.main(["pick.py", "2027"]) == 0 and pick.SEEN.read_text() == first  # a later look never moves the stamp
    assert pick.main(["pick.py", "2027", "--save"]) == 0
    saved = json.loads(monthly.PICKS.read_text())["purchases"][0]
    assert saved["buy_day"] == "2027-01-04" and saved["late"] is False and saved["trading_days_late"] == 0 and saved["first_worked_out_on"] == "2027-01-01"


def test_a_pick_first_worked_out_after_the_buy_day_is_bought_at_the_later_close_and_marked_late(made_up: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    _fresh(monkeypatch, D(2027, 1, 6))
    assert pick.main(["pick.py", "2027", "--save"]) == 1  # worked out today for the first time: today's close is not in yet
    out = capsys.readouterr().out
    assert "this pick is late" in out and "finished trading day" in out and not monthly.PICKS.exists()
    monkeypatch.setattr(pick, "today", lambda: D(2027, 1, 7))
    assert pick.main(["pick.py", "2027", "--save"]) == 0
    saved = json.loads(monthly.PICKS.read_text())["purchases"][0]
    assert saved["buy_day"] == "2027-01-06" and saved["late"] is True and saved["trading_days_late"] == 2  # never the January 4 price
    assert "(late)" in capsys.readouterr().out and [(p.year, p.buy_day) for p in monthly.clean_purchases()] == [(2027, D(2027, 1, 6))]


def test_more_than_five_trading_days_late_needs_the_reason(made_up: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    _fresh(monkeypatch, D(2027, 1, 13), until=D(2027, 1, 20))
    assert pick.main(["pick.py", "2027"]) == 0
    monkeypatch.setattr(pick, "today", lambda: D(2027, 1, 14))
    assert pick.main(["pick.py", "2027", "--save"]) == 1
    assert "7 trading days late; more than five needs the reason" in capsys.readouterr().out and not monthly.PICKS.exists()
    assert pick.main(["pick.py", "2027", "--save", "--reason", " "]) == 2 and not monthly.PICKS.exists()
    assert pick.main(["pick.py", "2027", "--save", "--reason", "the laptop was away"]) == 0
    saved = json.loads(monthly.PICKS.read_text())["purchases"][0]
    assert saved["buy_day"] == "2027-01-13" and saved["late_reason"] == "the laptop was away" and saved["trading_days_late"] == 7


def test_a_ranking_that_differs_from_the_stamped_one_stops(made_up: Path, capsys: pytest.CaptureFixture[str]) -> None:
    seen = json.loads(pick.SEEN.read_text())
    seen["2027"]["ranked"] = ["M05", *seen["2027"]["ranked"][1:]]
    pick.SEEN.write_text(json.dumps(seen))
    assert pick.main(["pick.py", "2027", "--save"]) == 1
    assert "a person has to look" in capsys.readouterr().out and not monthly.PICKS.exists()


def test_a_stamp_dated_after_today_and_a_year_past_the_last_one_are_refused(made_up: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    assert pick.main(["pick.py", "2032", "--save"]) == 2  # the paper record ends with January 2031
    seen = json.loads(pick.SEEN.read_text())
    seen["2027"]["seen_on"] = "2027-01-09"
    pick.SEEN.write_text(json.dumps(seen))
    assert pick.main(["pick.py", "2027", "--save"]) == 1 and "a sound stamp" in capsys.readouterr().out and not monthly.PICKS.exists()
