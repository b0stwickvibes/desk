"""Yearly leader, Part 1: rebuild the January picks for 2018 to 2026 by code. The rule is PROPOSAL.md, fixed before this was written.

  run.py fetch   download the membership file, name changes and prices once (market data only, no orders); kept and reused
  run.py part1   rank, pick, value and judge the three stop lines from the kept downloads; the first output is never overwritten

Paper research only. The key is read from ALPACA_API_KEY / ALPACA_SECRET_KEY and is never printed or written.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
START, END = date(2016, 1, 4), date(2026, 12, 24)  # the price source starts in 2016; nothing after END is asked for
BUY_YEARS = range(2018, 2027)  # the pick bought in January of year B ranks year B-1
FIVE = range(2022, 2027)  # stop line 3
TYPED = {2018: "NRG", 2019: "AMD", 2020: "AMD", 2021: "TSLA", 2022: "DVN", 2023: "OXY", 2024: "NVDA", 2025: "PLTR", 2026: "WDC"}
STAKE, COST = 10_000.0, 0.0005
MAX_UNEXPLAINED, MAX_MISSING = 1, 5
STALE_DAYS = 60  # how long after a recorded ticker change the membership file may still show the old ticker
TOP, DEPTH = 10, 15  # top 10 is reported only; 15 names are downloaded per year in case some have no price on the buy day
CLASS_GROUPS = [{"GOOG", "GOOGL"}, {"FOX", "FOXA"}, {"NWS", "NWSA"}, {"UA", "UAA"}, {"DISCA", "DISCK"}]
PAUSE = 0.32  # seconds between requests
BARS_URL = "https://data.alpaca.markets/v2/stocks/bars"
ACTIONS_URL = "https://data.alpaca.markets/v1/corporate-actions"
RECORD_LIST_URL = "https://api.github.com/repos/fja05680/sp500/contents"
RECORD_PREFIX = "S&P 500 Historical Components"

Record = list[tuple[date, frozenset[str]]]


@dataclass(frozen=True)
class Change:
    """One ticker or name change in the price source's record: OLD before `day`, NEW from `day` on."""

    old: str
    new: str
    day: date


# ---------- the rule (no network below this line until "downloads") ----------


def parse_record(text: str) -> Record:
    """The membership file: one row per change date, with every ticker in the index from that date."""
    rows = [(date.fromisoformat(r["date"][:10]), frozenset(t.strip() for t in r["tickers"].split(",") if t.strip())) for r in csv.DictReader(io.StringIO(text))]
    if not rows:
        raise SystemExit("refused: the membership file has no rows")
    return sorted(rows)


def sessions_by_year(days: list[date]) -> dict[int, tuple[date, date]]:
    """First and last trading day of each year, read from the days the index fund traded."""
    out: dict[int, tuple[date, date]] = {}
    for d in sorted(days):
        first, _ = out.get(d.year, (d, d))
        out[d.year] = (first, d)
    return out


def company(ticker: str, on: date, changes: list[Change], listed: frozenset[str] = frozenset()) -> tuple[str, Change | None]:
    """The company a ticker stood for on a date, named by the last ticker it took, and the change that was applied late, if any.
    Only recorded changes link two tickers. The membership file can go on showing an old ticker for a while after the change:
    when the change is at most STALE_DAYS old and the new ticker is not in the same row, the old ticker is read as the new one."""
    late = [c for c in changes if c.old == ticker and 0 <= (on - c.day).days <= STALE_DAYS and c.new not in listed]
    stale = max(late, key=lambda c: c.day) if late else None
    if stale:
        ticker, on = stale.new, stale.day
    for _ in range(20):
        later = [c for c in changes if c.old == ticker and c.day > on]
        if not later:
            return ticker, stale
        step = min(later, key=lambda c: c.day)
        ticker, on = step.new, step.day
    raise SystemExit(f"refused: the name-change record loops at {ticker}")


def rows_in_year(record: Record, first: date, last: date) -> Record:
    """The row in force on the first trading day, then every row dated up to and including the last trading day."""
    before = [r for r in record if r[0] <= first]
    if not before:
        raise SystemExit(f"refused: the membership file starts after {first}")
    return [before[-1]] + [r for r in record if first < r[0] <= last]


def members_all_year(record: Record, changes: list[Change], first: date, last: date) -> tuple[list[str], list[dict], list[dict]]:
    """Companies in the index from the first trading day through the close of the last, each named by its ticker at year end.
    Only changes dated up to the last trading day are used, so nothing that happened later can alter the year.
    Also, for information: every company that left or entered with no recorded change linking it to another, and every row
    where an old ticker was read as its new one."""
    known = [c for c in changes if c.day <= last]
    rows = rows_in_year(record, first, last)
    named, stale = [], []
    for day, tickers in rows:
        names: dict[str, str] = {}
        for t in sorted(tickers):
            name, late = company(t, day, known, tickers)
            if name in names:  # two tickers of one company in one row (old and new both listed, or two classes merged): one company
                stale.append({"row": day.isoformat(), "listed_as": t, "read_as": name, "same_company_as": names[name]})
                continue
            names[name] = t
            if late:
                stale.append({"row": day.isoformat(), "listed_as": t, "read_as": late.new, "changed_on": late.day.isoformat()})
        named.append(names)
    stay = set(named[0])
    moves = []
    for (day, _), prev, cur in zip(rows[1:], named, named[1:], strict=False):
        stay &= set(cur)
        moves += [{"day": day.isoformat(), "left": c} for c in sorted(set(prev) - set(cur))]
        moves += [{"day": day.isoformat(), "entered": c} for c in sorted(set(cur) - set(prev))]
    return sorted(stay), moves, stale


def same_company_classes(a: str, b: str) -> bool:
    """Two share classes of one company: the same ticker before a dot, or one of the known pairs."""
    return a != b and (("." in a and "." in b and a.split(".")[0] == b.split(".")[0]) or any(a in g and b in g for g in CLASS_GROUPS))


def rank_year(members: list[str], prev_close: dict[str, float], end_close: dict[str, float]) -> tuple[list[tuple[str, float]], list[str]]:
    """Ranked (ticker, year return), best first, ties A to Z, a second share class skipped; and the members left out for no usable prices."""
    tickers = sorted(members)
    left_out = [t for t in tickers if not (prev_close.get(t, 0) > 0 and end_close.get(t, 0) > 0)]
    scored = sorted(((t, end_close[t] / prev_close[t] - 1) for t in tickers if t not in left_out), key=lambda x: (-x[1], x[0]))
    ranked: list[tuple[str, float]] = []
    for t, r in scored:
        if not any(same_company_classes(t, kept) for kept, _ in ranked):
            ranked.append((t, r))
    return ranked, left_out


def value_at_end(series: list[tuple[date, float]], buy_day: date) -> dict | None:
    """$10,000 bought at the buy day's close less the cost, held to the last price on record (a stock that stopped trading stays at
    its last price as cash). None when there is no price on the buy day."""
    prices = dict(series)
    if not prices.get(buy_day, 0) > 0:
        return None
    last_day = max(d for d in prices if d >= buy_day)
    return {"value": STAKE * (1 - COST) * prices[last_day] / prices[buy_day], "buy_close": prices[buy_day], "last_day": last_day.isoformat(), "stopped_trading": last_day < END}


def buy(ranked: list[tuple[str, float]], series: dict[str, list[tuple[date, float]]], buy_day: date, n: int) -> tuple[list[dict], list[str]]:
    """The first n names on the list that have a price on the buy day, with their value now; and the names passed over."""
    held, passed = [], []
    for ticker, ret in ranked:
        if len(held) == n:
            break
        got = value_at_end(series.get(ticker, []), buy_day)
        if got is None:
            passed.append(ticker)
        else:
            held.append({"ticker": ticker, "year_return_pct": 100 * ret, **got})
    return held, passed


def versus_typed(pick: str, typed: str, members: list[str]) -> str:
    """same, explained (the typed name was not in the index all year on the record), or unexplained."""
    if pick == typed:
        return "same"
    return "explained" if typed not in members else "unexplained"


def judge(years: dict[int, dict]) -> dict:
    """The three stop lines of Part 1. Any one closes the track."""
    unexplained = [b for b, y in years.items() if y["versus_typed"] == "unexplained"]
    missing = {b: len(y["left_out"]) for b, y in years.items() if len(y["left_out"]) > MAX_MISSING}
    picks = sum(years[b]["pick"]["value"] for b in FIVE)
    index = sum(years[b]["index"]["value"] for b in FIVE)
    lines = {"1_unexplained_differences": len(unexplained) <= MAX_UNEXPLAINED, "2_missing_prices_in_a_year": not missing, "3_five_years_not_below_index": picks >= index}
    return {"unexplained_years": unexplained, "years_over_the_missing_limit": missing, "five_year_picks": picks, "five_year_index": index, "lines_ok": lines, "track_closed": not all(lines.values())}


# ---------- downloads ----------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the key to another host: refuse it, so the request just fails."""

    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


_OPEN = urllib.request.build_opener(_NoRedirect).open


def _get(url: str, query: dict[str, str], key: str, secret: str) -> dict:
    """One GET to the price source. Waits and retries when it says slow down; any other failure is raised."""
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(query), headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
    for attempt in range(6):
        try:
            with _OPEN(req, timeout=60) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 5:
                raise
            time.sleep(20)
    raise RuntimeError("unreachable")


def _public(url: str) -> bytes:
    """One GET to a public page. No key is ever sent here."""
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research-script"}), timeout=60) as resp:  # noqa: S310
        return resp.read()


def fetch_record() -> dict:
    """The membership file, once. Exactly one file in the public folder may carry the expected name."""
    listing = json.loads(_public(RECORD_LIST_URL))
    found = [f for f in listing if f.get("name", "").startswith(RECORD_PREFIX) and f["name"].endswith(".csv")]
    if len(found) != 1:
        raise SystemExit(f"refused: expected one membership file, found {[f.get('name') for f in found]}")
    body = _public(found[0]["download_url"])
    (RAW / "membership.csv").write_bytes(body)
    return {"file": found[0]["name"], "git_blob": found[0].get("sha"), "sha256": hashlib.sha256(body).hexdigest(), "downloaded": date.today().isoformat()}


def closes(page: dict) -> list[tuple[str, date, float]]:
    """(ticker, day, close) from one answer; a bar dated outside the allowed span is refused before its price is read."""
    out = []
    for sym, bars in (page.get("bars") or {}).items():
        for b in bars:
            day = date.fromisoformat(str(b["t"])[:10])
            if not START <= day <= END:
                raise SystemExit(f"refused: a bar dated {day} is outside {START} to {END}")
            out.append((sym, day, float(b["c"])))
    return out


def fetch_bars(symbols: list[str], start: date, end: date, asof: date | None, key: str, secret: str) -> tuple[list[tuple[str, date, float]], list[str]]:
    """Adjusted daily closes, and the tickers the service rejected when asked for alone. `asof` names the company by the ticker
    it had on that date, so a later rename does not lose it. A rejected request is split in half until the bad ticker is alone."""
    if end > END or start < START:
        raise SystemExit("refused: outside the allowed span")
    rows: list[tuple[str, date, float]] = []
    token = None
    while True:
        query = {"symbols": ",".join(symbols), "timeframe": "1Day", "start": start.isoformat(), "end": end.isoformat(), "adjustment": "all", "feed": "sip", "limit": "10000"}
        if asof:
            query["asof"] = asof.isoformat()
        if token:
            query["page_token"] = token
        try:
            page = _get(BARS_URL, query, key, secret)
        except urllib.error.HTTPError as exc:
            if exc.code not in (400, 404, 422):
                raise
            if len(symbols) == 1:
                return [], list(symbols)
            half = len(symbols) // 2
            a, b = fetch_bars(symbols[:half], start, end, asof, key, secret), fetch_bars(symbols[half:], start, end, asof, key, secret)
            return a[0] + b[0], a[1] + b[1]
        rows += closes(page)
        token = page.get("next_page_token")
        time.sleep(PAUSE)
        if not token:
            return rows, []


def fetch_changes(key: str, secret: str) -> list[dict]:
    """Every ticker or name change the price source records for the span."""
    out: list[dict] = []
    token = None
    while True:
        query = {"types": "name_change", "start": START.isoformat(), "end": END.isoformat(), "limit": "1000"}
        if token:
            query["page_token"] = token
        page = _get(ACTIONS_URL, query, key, secret)
        out += [{"old": c["old_symbol"], "new": c["new_symbol"], "day": str(c["process_date"])[:10]} for c in (page.get("corporate_actions") or {}).get("name_changes", [])]
        token = page.get("next_page_token")
        time.sleep(PAUSE)
        if not token:
            return out


def _save(name: str, obj: object) -> None:
    tmp = RAW / (name + ".tmp")
    tmp.write_text(json.dumps(obj))
    tmp.replace(RAW / name)


def _load(name: str) -> object:
    return json.loads((RAW / name).read_text())


def load_changes() -> list[Change]:
    return [Change(c["old"], c["new"], date.fromisoformat(c["day"])) for c in _load("changes.json")]  # type: ignore[union-attr]


def load_record() -> Record:
    """The kept membership file, checked against the fingerprint taken when it was downloaded, and refused if it stops early."""
    body = (RAW / "membership.csv").read_bytes()
    if hashlib.sha256(body).hexdigest() != _load("sources.json")["sha256"]:  # type: ignore[index]
        raise SystemExit("refused: the kept membership file no longer matches its fingerprint")
    record = parse_record(body.decode("utf-8-sig"))
    if record[-1][0] < date(2026, 1, 1):
        raise SystemExit(f"refused: the membership file stops on {record[-1][0]}, before 2026")
    return record


def ranked_year(b: int, record: Record, changes: list[Change], sessions: dict[int, tuple[date, date]]) -> dict:
    """Members, ranking, left-out names and the information lists for the year before buy year b, from the kept downloads."""
    first, last = sessions[b - 1]
    members, moves, stale = members_all_year(record, changes, first, last)
    kept = _load(f"closes_{b - 1}.json")
    ranked, left_out = rank_year(members, kept["prev"], kept["end"])  # type: ignore[index]
    return {"members": members, "moves": moves, "stale": stale, "ranked": ranked, "left_out": left_out, "rejected": kept.get("rejected", [])}  # type: ignore[union-attr]


def fetch(key: str, secret: str) -> int:
    if (RAW / "complete.json").exists():
        raise SystemExit("refused: the downloads are complete and are kept as they are; run part1")
    RAW.mkdir(exist_ok=True)
    if not (RAW / "sources.json").exists():
        _save("sources.json", fetch_record())
    record = load_record()
    if not (RAW / "spy.json").exists():
        spy = fetch_bars(["SPY"], START, END, None, key, secret)[0]
        got_days = sorted(d for _, d, _ in spy)
        if len(spy) < 2500 or got_days[0] != START or got_days[-1] != END:
            raise SystemExit(f"refused: the index fund's prices came back incomplete ({len(spy)} days)")
        _save("spy.json", [[d.isoformat(), c] for _, d, c in spy])
    sessions = sessions_by_year([date.fromisoformat(d) for d, _ in _load("spy.json")])  # type: ignore[union-attr]
    if not (RAW / "changes.json").exists():
        _save("changes.json", fetch_changes(key, secret))
    changes = load_changes()
    for b in BUY_YEARS:
        y = b - 1
        if (RAW / f"closes_{y}.json").exists():
            continue
        first, last = sessions[y]
        tickers = members_all_year(record, changes, first, last)[0]
        got: dict = {"prev": {}, "end": {}, "rejected": []}
        for which, day in (("prev", sessions[y - 1][1]), ("end", last)):
            for i in range(0, len(tickers), 100):
                rows, rejected = fetch_bars(tickers[i : i + 100], day, day, last, key, secret)
                got[which].update({sym: close for sym, _, close in rows})
                got["rejected"] += [t for t in rejected if t not in got["rejected"]]
        if min(len(got["prev"]), len(got["end"])) < len(tickers) / 2:
            raise SystemExit(f"refused: {y} came back with prices for under half of its {len(tickers)} members; nothing was kept for that year")
        _save(f"closes_{y}.json", got)
        print(f"{y}: {len(tickers)} members, {len(got['prev'])} and {len(got['end'])} closes, {len(got['rejected'])} rejected", flush=True)
    for b in BUY_YEARS:
        if (RAW / f"series_{b}.json").exists():
            continue
        buy_day, last = sessions[b][0], sessions[b - 1][1]
        series = {}
        for ticker, _ in ranked_year(b, record, changes, sessions)["ranked"][:DEPTH]:
            series[ticker] = [[d.isoformat(), c] for _, d, c in fetch_bars([ticker], buy_day, END, last, key, secret)[0]]
        if not any(series.values()):
            raise SystemExit(f"refused: no price history came back for any of the top {DEPTH} bought in {b}; nothing was kept for that year")
        _save(f"series_{b}.json", series)
        print(f"{b}: price histories for {sum(1 for v in series.values() if v)} of the top {len(series)}", flush=True)
    _save("complete.json", {"finished": date.today().isoformat()})
    print("downloads finished")
    return 0


def typed_on_record(typed: str, members: list[str], moves: list[dict]) -> dict:
    """Why a typed name does or does not count: whether it was in the index all year, and the days it entered or left."""
    return {"in_the_index_all_year": typed in members, "entered_or_left": [m for m in moves if typed in (m.get("left"), m.get("entered"))]}


def part1(out: Path) -> int:
    if not (RAW / "complete.json").exists():
        raise SystemExit("refused: the downloads are not complete; run fetch")
    if out.exists():
        raise SystemExit(f"refused: {out.name} exists and is kept as it came out; a corrected run goes to another file")
    record, changes = load_record(), load_changes()
    spy = [(date.fromisoformat(d), c) for d, c in _load("spy.json")]  # type: ignore[union-attr]
    sessions = sessions_by_year([d for d, _ in spy])
    years: dict[int, dict] = {}
    for b in BUY_YEARS:
        buy_day = sessions[b][0]
        y = ranked_year(b, record, changes, sessions)
        series = {t: [(date.fromisoformat(d), c) for d, c in rows] for t, rows in _load(f"series_{b}.json").items()}  # type: ignore[union-attr]
        held, passed = buy(y["ranked"], series, buy_day, TOP)
        index = value_at_end(spy, buy_day)
        if not held or index is None:
            raise SystemExit(f"refused: nothing in the top {DEPTH} for {b}, or the index fund, has a price on {buy_day}")
        years[b] = {
            "ranked_year": b - 1, "buy_day": buy_day.isoformat(), "members": len(y["members"]), "left_out": y["left_out"], "rejected_by_the_price_source": y["rejected"],
            "passed_over_no_price_on_buy_day": passed, "top_names_with_no_price_history": sorted(t for t, rows in series.items() if not rows), "pick": held[0], "typed": TYPED[b], "versus_typed": versus_typed(held[0]["ticker"], TYPED[b], y["members"]),
            "typed_on_record": typed_on_record(TYPED[b], y["members"], y["moves"]),
            "top10_value_at_1000_each": sum(h["value"] for h in held) / 10 if len(held) == TOP else None, "top10": [h["ticker"] for h in held], "index": index,
            "ranked": [[t, round(100 * r, 2)] for t, r in y["ranked"]],
            "left_or_entered_without_a_recorded_change": y["moves"], "old_ticker_read_as_new": y["stale"],
        }  # fmt: skip
    result = {"rule": "research/yearly-leader/PROPOSAL.md", "valued_at": END.isoformat(), "sources": _load("sources.json"), "name_changes_on_record": len(changes),
              "years": years, "judgement": judge(years)}  # fmt: skip
    out.write_text(json.dumps(result, indent=1))
    for b, y in years.items():
        print(f"{b}: {y['pick']['ticker']:6} {y['pick']['year_return_pct']:+7.1f}% in {b - 1}  now ${y['pick']['value']:>10,.0f}  index ${y['index']['value']:>8,.0f}  typed {y['typed']:5} {y['versus_typed']}  left out {y['left_out']}")
        for case in y["old_ticker_read_as_new"]:
            print(f"      {b - 1} ticker read as another: {case}")
        if y["passed_over_no_price_on_buy_day"]:
            print(f"      {b} passed over, no price on the buy day: {y['passed_over_no_price_on_buy_day']}")
    print(json.dumps(result["judgement"], indent=1))
    return 0


def main(argv: list[str]) -> int:
    if argv[1:] == ["fetch"]:
        key, secret = os.environ.get("ALPACA_API_KEY", "").strip(), os.environ.get("ALPACA_SECRET_KEY", "").strip()
        if not key.startswith("PK") or not secret or not (key + secret).isprintable() or " " in key + secret:
            raise SystemExit("refused: needs a paper data key (its id starts with PK) in ALPACA_API_KEY and ALPACA_SECRET_KEY")
        return fetch(key, secret)
    if argv[1:] == ["part1"]:
        return part1(HERE / "result_part1.json")
    if argv[1:] == ["part1", "--corrected"]:
        if not (HERE / "result_part1.json").exists():
            raise SystemExit("refused: there is no first result to correct")
        return part1(HERE / "result_part1_corrected.json")
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
