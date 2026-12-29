"""Checks for the year-end-member version on made-up data. No network, no real prices."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from datetime import date
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("yearly_leader_year_end", Path(__file__).with_name("year_end.py"))
ye = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ye
_spec.loader.exec_module(ye)
run = ye.run
D = date

RECORD = [(D(2015, 12, 1), frozenset({"AAA", "BBB", "CCC"})), (D(2020, 6, 1), frozenset({"AAA", "BBB", "JJJ"})), (D(2026, 1, 5), frozenset({"AAA", "BBB", "JJJ"}))]


def test_a_mid_year_joiner_counts_at_year_end_and_a_leaver_does_not() -> None:
    first, last = D(2020, 1, 2), D(2020, 12, 31)
    assert ye.members_at_close(RECORD, [], first, last) == ["AAA", "BBB", "JJJ"]
    assert run.members_all_year(RECORD, [], first, last)[0] == ["AAA", "BBB"]


def test_a_renamed_member_is_named_by_its_year_end_ticker() -> None:
    changes = [run.Change("BBB", "BBX", D(2020, 9, 1)), run.Change("AAA", "AAX", D(2021, 2, 1))]  # the second is after the year: ignored
    assert ye.members_at_close(RECORD, changes, D(2020, 1, 2), D(2020, 12, 31)) == ["AAA", "BBX", "JJJ"]


def test_only_a_first_bar_inside_the_year_excuses_a_missing_start_price() -> None:
    end = {"NEW": 5.0, "GAP": 5.0, "OLD": 5.0}
    first_bar = {"NEW": "2021-03-01", "GAP": None, "OLD": "2019-05-01"}
    assert ye.split_left_out(["GAP", "GONE", "NEW", "OLD"], end, first_bar, 2021) == (["NEW"], ["GAP", "GONE", "OLD"])


def test_the_all_year_version_uses_only_part_1s_closes() -> None:
    sessions = {2020: (D(2020, 1, 2), D(2020, 12, 31))}
    saved = {"prev": {"AAA": 10.0, "BBB": 10.0}, "end": {"AAA": 12.0, "BBB": 11.0}}
    extra = {"prev": {"JJJ": 10.0, "AAA": 1.0}, "end": {"JJJ": 80.0, "AAA": 99.0}, "first_bar": {}}
    assert [t for t, _ in ye.rank("all_year", 2020, RECORD, [], sessions, saved, extra)["ranked"]] == ["AAA", "BBB"]
    got = ye.rank("year_end", 2020, RECORD, [], sessions, saved, extra)
    assert [t for t, _ in got["ranked"]] == ["JJJ", "AAA", "BBB"] and got["ranked"][1][1] == pytest.approx(0.2)  # Part 1's close wins for AAA


def test_stop_line_2_names_every_difference_from_part_1() -> None:
    year = {"all_year": {"pick": {"ticker": "AAA", "value": 12_000.0}, "members": ["AAA", "BBB"], "left_out": [], "index": 11_000.0}}
    part1 = {"years": {"2021": {"pick": {"ticker": "AAA", "value": 12_000.0}, "members": 2, "left_out": [], "index": {"value": 11_000.0}}}}
    assert ye.matches_part1({2021: year}, part1) == []
    part1["years"]["2021"]["pick"] = {"ticker": "BBB", "value": 12_000.5}
    part1["years"]["2021"]["members"] = 3
    assert [line.split(":")[0] for line in ye.matches_part1({2021: year}, part1)] == ["2021 pick", "2021 value", "2021 members"]


# ---------- download then result, against a made-up price service ----------

RATE = {"SPY": 0.10, "AAA": 0.30, "BBB": 0.05, "CCC": 0.02, "JJJ": 0.90, "NEW": 2.00, "NVDA": 0.50}
BORN = {"NEW": D(2021, 3, 1)}
SOURCE_STARTS = D(2016, 1, 4)


def _days(start: date, end: date) -> list[date]:
    return [D.fromordinal(n) for n in range(max(start, SOURCE_STARTS).toordinal(), end.toordinal() + 1) if D.fromordinal(n).weekday() < 5]


def _price(t: str, d: date) -> float:
    return 100 * (1 + RATE[t]) ** ((d - SOURCE_STARTS).days / 365.25)


def _bars(symbols: list[str], start: date, end: date, asof: date | None, key: str, secret: str) -> dict:
    return {t: {d: _price(t, d) for d in _days(max(start, BORN.get(t, start)), end)} for t in symbols}


def _setup(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raw = tmp / "raw"
    raw.mkdir()
    body = b'date,tickers\n2015-12-01,"AAA,BBB,CCC"\n2020-06-01,"AAA,BBB,CCC,JJJ"\n2021-11-01,"AAA,BBB,CCC,JJJ,NEW"\n2026-01-05,"AAA,BBB,CCC,JJJ,NEW"\n'
    (raw / "membership.csv").write_bytes(body)
    (raw / "sources.json").write_text(json.dumps({"sha256": hashlib.sha256(body).hexdigest()}))
    (raw / "changes.json").write_text("[]")
    spy = _days(SOURCE_STARTS, run.END)
    (raw / "spy.json").write_text(json.dumps([[d.isoformat(), _price("SPY", d)] for d in spy]))
    monkeypatch.setattr(run, "RAW", raw)
    monkeypatch.setattr(ye, "RAW2", tmp / "raw_year_end")
    monkeypatch.setattr(ye.monthly, "bars", _bars)
    record, sessions = run.load_record(), run.sessions_by_year(spy)
    for y in range(2017, 2026):  # what Part 1 kept: closes for its all-year members, and their price histories from the next buy day
        members = run.members_all_year(record, [], *sessions[y])[0]
        prev, last = sessions[y - 1][1], sessions[y][1]
        (raw / f"closes_{y}.json").write_text(json.dumps({"prev": {t: _price(t, prev) for t in members if BORN.get(t, prev) <= prev}, "end": {t: _price(t, last) for t in members}}))
        (raw / f"series_{y + 1}.json").write_text(json.dumps({t: [[d.isoformat(), _price(t, d)] for d in _days(sessions[y + 1][0], run.END)] for t in members}))


def test_download_then_result_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    _setup(tmp_path, monkeypatch)
    assert ye.fetch("PKfake", "fakesecret") == 0
    with pytest.raises(SystemExit):
        ye.fetch("PKfake", "fakesecret")  # kept downloads are never fetched again
    part1, out = tmp_path / "part1.json", tmp_path / "out.json"
    monkeypatch.setattr(ye, "PART1", part1)
    part1.write_text(json.dumps({"years": {}}))
    assert ye.result(tmp_path / "probe.json") == 0
    probe = json.loads((tmp_path / "probe.json").read_text())["years"]
    part1.write_text(json.dumps({"years": {b: {"pick": {"ticker": y["all_year"]["pick"]["ticker"], "value": y["all_year"]["pick"]["value"]}, "members": len(y["all_year"]["members"]),
                                               "left_out": y["all_year"]["left_out"], "index": {"value": y["all_year"]["index"]}} for b, y in probe.items() if int(b) >= 2018}}))  # fmt: skip
    assert ye.result(out) == 0
    got = json.loads(out.read_text())
    years = got["years"]
    assert years["2017"]["year_end"]["typed_not_picked_by_code"] and years["2017"]["year_end"]["pick"]["ticker"] == "NVDA"  # the source has no 2015 prices
    assert (years["2021"]["all_year"]["pick"]["ticker"], years["2021"]["year_end"]["pick"]["ticker"], years["2021"]["differs"]) == ("AAA", "JJJ", True)
    assert years["2022"]["year_end"]["first_traded_this_year"] == {"NEW": "2021-03-01"} and years["2022"]["year_end"]["left_out"] == []
    assert years["2023"]["year_end"]["pick"]["ticker"] == "NEW" and not years["2023"]["differs"]
    assert got["stop_line_1"] == {"left_out": 0, "limit": 5, "tripped": False}
    k = 10_000 * (1 - run.COST)
    buy_day = D.fromisoformat(years["2021"]["buy_day"])
    assert years["2021"]["year_end"]["pick"]["value"] == pytest.approx(k * _price("JJJ", run.END) / _price("JJJ", buy_day))
    ten = got["totals"]["year_end"]["ten_2017_2026"]
    assert ten["picks"] == pytest.approx(sum(y["year_end"]["pick"]["value"] for y in years.values())) and ten["picks_without_the_cost"] == pytest.approx(ten["picks"] / (1 - run.COST))
    printed = capsys.readouterr().out
    assert "fakesecret" not in printed and "ranking 2021: NEW first traded on 2021-03-01" in printed and "NO 2015 PRICES" in printed
    assert got["purchases_typed_not_picked_by_code"] == [2017] and "include a typed pick" in printed
    with pytest.raises(SystemExit):
        ye.result(out)  # the first result is never overwritten
    part1.write_text(json.dumps({"years": {"2019": {"pick": {"ticker": "ZZZ", "value": 1.0}, "members": 1, "left_out": [], "index": {"value": 1.0}}}}))
    assert ye.result(tmp_path / "again.json") == 1 and not (tmp_path / "again.json").exists()  # stop line 2: no result file
    assert "stop_line_2" in json.loads((tmp_path / "again_stopped.json").read_text())  # the stopped output is kept and named


def test_with_2015_prices_the_2017_purchase_is_picked_by_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys.modules[__name__], "SOURCE_STARTS", D(2015, 12, 1))
    _setup(tmp_path, monkeypatch)
    spy = [[d.isoformat(), _price("SPY", d)] for d in _days(D(2016, 1, 4), run.END)]  # Part 1's kept index file starts in 2016
    (tmp_path / "raw" / "spy.json").write_text(json.dumps(spy))
    monkeypatch.setattr(ye, "PART1", tmp_path / "part1.json")
    (tmp_path / "part1.json").write_text(json.dumps({"years": {}}))
    assert ye.fetch("PKfake", "fakesecret") == 0 and ye.result(tmp_path / "out.json") == 0
    got = json.loads((tmp_path / "out.json").read_text())
    first = got["years"]["2017"]["year_end"]
    assert "typed_not_picked_by_code" not in first and first["pick"]["ticker"] == "AAA" and got["purchases_typed_not_picked_by_code"] == []


def test_a_member_with_no_bars_at_all_is_left_out_not_excused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(tmp_path, monkeypatch)
    monkeypatch.setitem(BORN, "JJJ", D(2030, 1, 1))  # in the index from mid-2020 but the source has nothing for it
    monkeypatch.setattr(ye, "PART1", tmp_path / "part1.json")
    (tmp_path / "part1.json").write_text(json.dumps({"years": {}}))
    assert ye.fetch("PKfake", "fakesecret") == 0 and ye.result(tmp_path / "out.json") == 0
    got = json.loads((tmp_path / "out.json").read_text())
    assert got["years"]["2021"]["year_end"]["left_out"] == ["JJJ"] and got["years"]["2021"]["year_end"]["first_traded_this_year"] == {}
    assert got["stop_line_1"]["left_out"] >= 1
