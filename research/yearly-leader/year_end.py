"""Yearly leader, second version: every company in the index at year end counts. Rule: YEAR-END-MEMBERS.md, fixed before this ran.

  year_end.py fetch     download only what Part 1 did not keep (market data; key from ALPACA_API_KEY / ALPACA_SECRET_KEY)
  year_end.py result    no network: both versions side by side, January 2017 to 2026, from the kept downloads
  year_end.py history   no network: the pick and top ten for January 2022 to 2026 under this rule, with no prices, for the monthly page

Part 1's code, downloads and result are read and never written. Sends no orders. The key is never printed.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import monthly  # noqa: E402  its bar reader has no fixed start date
import run  # noqa: E402  the first rule, reused unchanged

RAW2 = HERE / "raw_year_end"
OUT = HERE / "result_year_end.json"
PART1 = HERE / "result_part1_no_prices.json"
HISTORY = HERE / "picks_history.json"
BUYS = range(2017, 2027)
EARLY = date(2015, 12, 1)  # where the search for older prices starts; the source may hold nothing this old
MAX_LEFT_OUT = 5  # stop line 1
# The outside claim Devin pasted on 2026-12-29, typed here for comparison only. It never chooses a pick, with one stated
# exception: if the price source cannot rank 2016, the January 2017 purchase is valued for the claim's name and marked typed.
CLAIM = {2017: "NVDA", 2018: "NRG", 2019: "AMD", 2020: "AMD", 2021: "TSLA", 2022: "DVN", 2023: "OXY", 2024: "NVDA", 2025: "PLTR", 2026: "WDC"}
CLAIM_TOTAL, CLAIM_INDEX = 1_080_524, 228_506

Sessions = dict[int, tuple[date, date]]


# ---------- the rule (no network) ----------


def members_at_close(record: run.Record, changes: list[run.Change], first: date, last: date) -> list[str]:
    """Companies in the index at the close of the year's last trading day, each named by its ticker at year end."""
    known = [c for c in changes if c.day <= last]
    day, tickers = run.rows_in_year(record, first, last)[-1]
    return sorted({run.company(t, day, known, tickers)[0] for t in tickers})


def split_left_out(left_out: list[str], end: dict[str, float], first_bar: dict[str, str | None], year: int) -> tuple[list[str], list[str]]:
    """(first traded during the year, so not ranked; left out for a missing price). Only a first bar dated inside the year excuses."""
    new = [t for t in left_out if end.get(t, 0) > 0 and (first_bar.get(t) or "")[:4] == str(year)]
    return new, [t for t in left_out if t not in new]


def rank(version: str, y: int, record: run.Record, changes: list[run.Change], sessions: Sessions, saved: dict | None, extra: dict) -> dict:
    """One year's ranking under one version. `saved` is Part 1's kept closes for its all-year members; `extra` is what this script
    downloaded for everyone else. The all-year version of a year Part 1 covered uses Part 1's closes only."""
    first, last = sessions[y]
    members = run.members_all_year(record, changes, first, last)[0] if version == "all_year" else members_at_close(record, changes, first, last)
    prev = {**extra.get("prev", {}), **(saved or {}).get("prev", {})} if version == "year_end" or saved is None else saved["prev"]
    end = {**extra.get("end", {}), **(saved or {}).get("end", {})} if version == "year_end" or saved is None else saved["end"]
    ranked, left_out = run.rank_year(members, prev, end)
    new, left = split_left_out(left_out, end, extra.get("first_bar", {}), y) if version == "year_end" else ([], left_out)
    return {"members": members, "ranked": ranked, "first_traded_this_year": {t: extra["first_bar"][t] for t in new}, "left_out": left}


def matches_part1(years: dict[int, dict], part1: dict) -> list[str]:
    """Stop line 2: switched back to 'member all year', every Part 1 year must come out the same. Returns the differences."""
    bad = []
    for b, y in part1["years"].items():
        got = years[int(b)]["all_year"]
        want = {"pick": y["pick"]["ticker"], "value": y["pick"]["value"], "members": y["members"], "left_out": y["left_out"], "index": y["index"]["value"]}
        have = {"pick": got["pick"]["ticker"], "value": got["pick"]["value"], "members": len(got["members"]), "left_out": got["left_out"], "index": got["index"]}
        bad += [f"{b} {k}: Part 1 has {want[k]}, this run has {have[k]}" for k in want if (abs(want[k] - have[k]) > 0.005 if isinstance(want[k], float) else want[k] != have[k])]
    return bad


def totals(years: dict[int, dict], version: str, span: range) -> dict:
    rows = [years[b] for b in span]
    picks, index = sum(r[version]["pick"]["value"] for r in rows), sum(r[version]["index"] for r in rows)
    return {"purchases": len(rows), "picks": picks, "index": index, "ahead": sum(r[version]["pick"]["value"] > r[version]["index"] for r in rows),
            "picks_without_the_cost": picks / (1 - run.COST), "index_without_the_cost": index / (1 - run.COST)}  # fmt: skip


# ---------- kept downloads ----------


def _load2(name: str) -> dict:
    return json.loads((RAW2 / name).read_text())


def _save2(name: str, obj: object) -> None:
    tmp = RAW2 / (name + ".tmp")
    tmp.write_text(json.dumps(obj))
    tmp.replace(RAW2 / name)


def _saved_closes(y: int) -> dict | None:
    return run._load(f"closes_{y}.json") if (run.RAW / f"closes_{y}.json").exists() else None  # type: ignore[return-value]


def _spy() -> dict[date, float]:
    return {date.fromisoformat(d): c for d, c in [*_load2("spy_early.json"), *run._load("spy.json")]}  # type: ignore[misc]


def _series(b: int) -> dict[str, list[tuple[date, float]]]:
    kept = run._load(f"series_{b}.json") if (run.RAW / f"series_{b}.json").exists() else {}
    return {t: [(date.fromisoformat(d), c) for d, c in rows] for t, rows in {**_load2(f"series_extra_{b}.json"), **kept}.items()}  # type: ignore[dict-item]


# ---------- downloads ----------


def fetch(key: str, secret: str) -> int:
    if (RAW2 / "complete.json").exists():
        raise SystemExit("refused: these downloads are complete and are kept as they are; run result")
    RAW2.mkdir(exist_ok=True)
    record, changes = run.load_record(), run.load_changes()
    if not (RAW2 / "spy_early.json").exists():
        early = monthly.bars(["SPY"], EARLY, date(2016, 1, 1), None, key, secret)["SPY"]
        _save2("spy_early.json", [[d.isoformat(), c] for d, c in sorted(early.items())])
        print(f"index fund before 2016: {len(early)} days" + ("" if early else "  <- NO 2015 PRICES: 2016 cannot be ranked; the January 2017 purchase will be the typed name"), flush=True)
    sessions = run.sessions_by_year(sorted(_spy()))
    for b in BUYS:
        y = b - 1
        if (RAW2 / f"closes_extra_{y}.json").exists():
            continue
        if y - 1 not in sessions:  # the source has no close for the last trading day of the year before: the year cannot be ranked
            _save2(f"closes_extra_{y}.json", {"unranked": True})
            print(f"{y}: cannot be ranked, the price source has no {y - 1} prices", flush=True)
            continue
        first, last = sessions[y]
        saved = _saved_closes(y)
        everyone = members_at_close(record, changes, first, last)
        need = [t for t in everyone if saved is None or t not in set(run.members_all_year(record, changes, first, last)[0])]
        got: dict = {"prev": {}, "end": {}, "first_bar": {}}
        for which, day in (("prev", sessions[y - 1][1]), ("end", last)):
            for i in range(0, len(need), 100):
                got[which].update({t: px[day] for t, px in monthly.bars(need[i : i + 100], day, day, last, key, secret).items() if day in px})
        for t in [t for t in need if t in got["end"] and t not in got["prev"]]:
            days = monthly.bars([t], EARLY, last, last, key, secret)[t]
            got["first_bar"][t] = min(days).isoformat() if days else None
        if saved is None and min(len(got["prev"]), len(got["end"])) < len(need) / 2:
            raise SystemExit(f"refused: {y} came back with prices for under half of its {len(need)} members; nothing was kept for that year")
        _save2(f"closes_extra_{y}.json", got)
        print(f"{y}: {len(everyone)} in the index at year end, {len(need)} looked up, {len(got['first_bar'])} with no earlier close", flush=True)
    for b in BUYS:
        if (RAW2 / f"series_extra_{b}.json").exists():
            continue
        y, extra = b - 1, _load2(f"closes_extra_{b - 1}.json")
        if extra.get("unranked"):
            want = [CLAIM[b]]
        else:
            lists = [rank(v, y, record, changes, sessions, _saved_closes(y), extra)["ranked"][: run.DEPTH] for v in ("all_year", "year_end")]
            want = list(dict.fromkeys(t for ranked in lists for t, _ in ranked))
        kept = run._load(f"series_{b}.json") if (run.RAW / f"series_{b}.json").exists() else {}
        series = {}
        for t in [t for t in want if t not in kept]:
            px = monthly.bars([t], sessions[b][0], run.END, sessions[y][1], key, secret)[t]
            series[t] = [[d.isoformat(), c] for d, c in sorted(px.items())]
        _save2(f"series_extra_{b}.json", series)
        print(f"{b}: {len(series)} more price histories", flush=True)
    _save2("complete.json", {"finished": date.today().isoformat()})
    print("downloads finished")
    return 0


# ---------- the result ----------


def result(out: Path) -> int:
    if out.exists():
        raise SystemExit(f"refused: {out.name} exists; the first result is never overwritten")
    record, changes, spy = run.load_record(), run.load_changes(), _spy()
    sessions = run.sessions_by_year(sorted(spy))
    years: dict[int, dict] = {}
    for b in BUYS:
        y, buy_day, extra, series = b - 1, sessions[b][0], _load2(f"closes_extra_{b - 1}.json"), _series(b)
        index = run.value_at_end(sorted(spy.items()), buy_day)["value"]  # type: ignore[index]
        row: dict = {"buy_day": buy_day.isoformat(), "claim": CLAIM[b]}
        for v in ("all_year", "year_end"):
            if extra.get("unranked"):
                got = run.value_at_end(series.get(CLAIM[b], []), buy_day)
                if got is None:
                    raise SystemExit(f"refused: no price for {CLAIM[b]} on {buy_day}")
                row[v] = {"typed_not_picked_by_code": True, "members": [], "left_out": [], "first_traded_this_year": {}, "passed_over": [],
                          "pick": {"ticker": CLAIM[b], **got}, "index": index}  # fmt: skip
                continue
            r = rank(v, y, record, changes, sessions, _saved_closes(y), extra)
            held, passed = run.buy(r["ranked"], series, buy_day, 1)
            if not held:
                raise SystemExit(f"refused: no name on the {y} list ({v}) had a price on {buy_day}")
            row[v] = {"members": r["members"], "left_out": r["left_out"], "first_traded_this_year": r["first_traded_this_year"], "passed_over": passed,
                      "pick": held[0], "index": index, "top5": [[t, round(100 * x, 1)] for t, x in r["ranked"][:5]]}  # fmt: skip
        row["differs"] = row["all_year"]["pick"]["ticker"] != row["year_end"]["pick"]["ticker"]
        years[b] = row
    wrong = matches_part1(years, json.loads(PART1.read_text()))  # stop line 2, before the new output is read or written
    if wrong:
        stopped = out.with_name(out.stem + "_stopped.json")
        stopped.write_text(json.dumps({"stop_line_2": wrong, "years": years}, indent=1, default=str))
        print(f"STOP LINE 2: switched back to 'member all year', this run does not reproduce Part 1. No result is reported; the output is kept as {stopped.name}.")
        print("\n".join(wrong))
        return 1
    left = sum(len(r["year_end"]["left_out"]) for r in years.values())
    typed_buys = [b for b, r in years.items() if r["year_end"].get("typed_not_picked_by_code")]
    report = {"stop_line_1": {"left_out": left, "limit": MAX_LEFT_OUT, "tripped": left > MAX_LEFT_OUT}, "purchases_typed_not_picked_by_code": typed_buys,
              "totals": {v: {name: totals(years, v, span) for name, span in (("ten_2017_2026", BUYS), ("nine_2018_2026", range(2018, 2027)), ("five_2022_2026", range(2022, 2027)))} for v in ("all_year", "year_end")},
              "claim": {"picks": CLAIM, "total": CLAIM_TOTAL, "index": CLAIM_INDEX}, "years": years}  # fmt: skip
    out.write_text(json.dumps(report, indent=1, default=str))
    for b, r in years.items():
        a, e = r["all_year"], r["year_end"]
        typed = " (typed, not picked by code)" if e.get("typed_not_picked_by_code") else ""
        print(f"{b}  all year: {a['pick']['ticker']:5} ${a['pick']['value']:>10,.0f}   year end: {e['pick']['ticker']:5} ${e['pick']['value']:>10,.0f}{typed}   "
              f"index ${e['index']:>8,.0f}   claim {r['claim']}{'' if e['pick']['ticker'] == r['claim'] else '  <- differs from the claim'}")  # fmt: skip
    for v, spans in report["totals"].items():
        for name, t in spans.items():
            print(f"{v:9} {name:15} picks ${t['picks']:>12,.0f}  index ${t['index']:>10,.0f}  ahead {t['ahead']} of {t['purchases']}  (no cost: ${t['picks_without_the_cost']:,.0f} / ${t['index_without_the_cost']:,.0f})")
    for b, r in years.items():
        for t, first in r["year_end"]["first_traded_this_year"].items():
            print(f"ranking {b - 1}: {t} first traded on {first}, so it is not ranked that year")
        for v in ("all_year", "year_end"):
            if r[v]["left_out"] or r[v]["passed_over"]:
                print(f"ranking {b - 1} ({v}): left out for a missing price {r[v]['left_out']}; passed over for no price on the buy day {r[v]['passed_over']}")
    if typed_buys:
        print(f"the ten-purchase totals include a typed pick, not picked by code: {typed_buys}")
    print(f"claim: ${CLAIM_TOTAL:,} against ${CLAIM_INDEX:,}, no costs")
    print(f"stop line 1: {left} left out (limit {MAX_LEFT_OUT}){' TRIPPED' if left > MAX_LEFT_OUT else ''}")
    return 0


def history(out: Path) -> int:
    """The chosen rule's pick and top ten for each January 2022 to 2026, worked out once from the kept downloads. Names and
    dates only, so it can be committed; the monthly page reads it and never works these out again."""
    if out.exists():
        raise SystemExit(f"refused: {out.name} exists; it is worked out once")
    record, changes, spy = run.load_record(), run.load_changes(), _spy()
    sessions = run.sessions_by_year(sorted(spy))
    years = {}
    for b in run.FIVE:
        r = rank("year_end", b - 1, record, changes, sessions, _saved_closes(b - 1), _load2(f"closes_extra_{b - 1}.json"))
        held, passed = run.buy(r["ranked"], _series(b), sessions[b][0], 10)
        if len(held) != 10:
            raise SystemExit(f"refused: only {len(held)} of the top names bought in {b} have a kept price history")
        years[str(b)] = {"buy_day": sessions[b][0].isoformat(), "pick": held[0]["ticker"], "top10": [h["ticker"] for h in held], "passed_over_no_price_on_buy_day": passed}
        print(f"{b}: {held[0]['ticker']}  top ten {' '.join(h['ticker'] for h in held)}")
    out.write_text(json.dumps({"rule": "in the index at the close of the last trading day of the year before (YEAR-END-MEMBERS.md)", "years": years}, indent=1) + "\n")
    return 0


def main(argv: list[str]) -> int:
    if argv[1:] == ["history"]:
        return history(HISTORY)
    if argv[1:] == ["result"]:
        return result(OUT)
    if argv[1:] == ["fetch"]:
        key, secret = os.environ.get("ALPACA_API_KEY", "").strip(), os.environ.get("ALPACA_SECRET_KEY", "").strip()
        if not key.startswith("PK") or not secret or not (key + secret).isprintable() or " " in key + secret:
            print("Could not start: the paper data login is missing (a paper key, id starting PK, in ALPACA_API_KEY and ALPACA_SECRET_KEY).")
            return 1
        return fetch(key, secret)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
