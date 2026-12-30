"""Yearly leader: the monthly page. Definitions are MONTHLY.md, fixed before this was written.

  monthly.py [--asof YYYY-MM-DD]     print the page for prices through that day (default: yesterday)

Reads market data only and sends no orders. The key comes from ALPACA_API_KEY / ALPACA_SECRET_KEY and is never printed.
Nothing is saved: no prices are written anywhere, and the page holds dollar values and percentages only.
"""

from __future__ import annotations

import http.client
import json
import os
import sys
import urllib.error
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run  # noqa: E402  the committed rule: membership, ranking, share classes, and the key-safe request helpers

STAKE, COST = run.STAKE, run.COST
FUNDS = ("SPMO", "SSO", "SPY")
LINES = ("Hold", "Rebalanced", "Top 10", "SPMO", "SSO", "S&P 500")
HISTORY_YEARS = range(2022, 2027)
HISTORY = HERE / "picks_history.json"  # the chosen rule's picks for January 2022 to 2026, worked out once by year_end.py
PICKS = HERE / "picks.json"  # the clean record from January 2027; absent until Part 2 is approved and a pick is saved
WORST_PICK, EARLY_STOP = 4_000.0, 0.5
GAP_DAYS = 10  # a stock whose prices end within this many days of the page's day has a data gap, not a confirmed stop
OLDEST = date(2015, 12, 1)  # where the search for a company's first price starts, as in year_end.py
FIRST_PICK_YEAR = 2027  # the first January of the clean record
LAST_PICK_YEAR = 2031  # the last January of the clean record (PROPOSAL.md, Part 2)
LIST_DAYS = 120  # the index list's last change may be this many days before the page's day; older and the race is not shown
LATE_DAYS = 4  # the index fund's latest close may be this many days before the day asked for (weekends, holidays)

Prices = dict[date, float]


class Missing(Exception):
    """A price the page needs did not come back. The section that needed it shows no figures."""


@dataclass(frozen=True)
class Purchase:
    year: int
    buy_day: date
    ticker: str
    top10: tuple[str, ...]


# ---------- arithmetic (no network) ----------


def last_price(px: Prices, asof: date) -> float:
    days = [d for d in px if d <= asof]
    if not days:
        raise Missing("a price on or before the page's day")
    return px[max(days)]


def bought(px: Prices, buy_day: date, asof: date, stake: float, name: str) -> float:
    """`stake` put in at the buy day's close less the cost, held to the last price on record (a stopped stock stays there)."""
    if not px.get(buy_day, 0) > 0:
        raise Missing(f"{name} on {buy_day}")
    return stake * (1 - COST) * last_price(px, asof) / px[buy_day]


def ends(px: Prices, latest: date, name: str) -> date | None:
    """None when the prices run to the page's day; the last price date when the stock stopped well before it.
    Prices that end only a few days short are a gap in the data, not a stop: the section is not shown."""
    last = max(px)
    if last >= latest:
        return None
    if (latest - last).days <= GAP_DAYS:
        raise Missing(f"{name} after {last} (its prices end {(latest - last).days} days short)")
    return last


def rebalanced(purchases: list[tuple[date, str]], series: dict[str, Prices], asof: date) -> float:
    """MONTHLY.md line 2. At each buy day's close, in one step: value everything, add the new money less its cost, split equally
    between the companies picked so far that are still trading. One company is one share however often it was picked. A company
    that stopped trading gets no share and its cash joins the split. No cost on the rebalancing itself."""
    units: dict[str, float] = {}
    cash = 0.0
    for buy_day, company in sorted(purchases):
        total, cash, live = cash + STAKE * (1 - COST), 0.0, []
        for c in sorted(set(units) | {company}):
            px = series[c]
            if max(px) < buy_day:  # stopped trading before this buy day
                if c == company and c not in units:
                    raise Missing(f"{c} on {buy_day}")
                total += units.pop(c, 0.0) * px[max(px)]
            elif not px.get(buy_day, 0) > 0:
                raise Missing(f"{c} on {buy_day}")
            else:
                total += units.get(c, 0.0) * px[buy_day]
                live.append(c)
        units = {c: total / len(live) / series[c][buy_day] for c in live}
        if not live:
            cash = total
    return cash + sum(n * last_price(series[c], asof) for c, n in units.items())


def record_values(purchases: list[Purchase], stocks: dict[tuple[int, str], Prices], funds: dict[str, Prices], companies: dict[tuple[int, str], str], asof: date) -> dict:
    """The six lines for one record, and each pick against the same money in the index."""
    picks = []
    stopped = {f"{t} (January {y} list)": ends(px, asof, t) for (y, t), px in sorted(stocks.items())}
    for p in purchases:
        px = stocks[(p.year, p.ticker)]
        picks.append({"year": p.year, "ticker": p.ticker, "value": bought(px, p.buy_day, asof, STAKE, p.ticker),
                      "index": bought(funds["SPY"], p.buy_day, asof, STAKE, "SPY"), "stopped": max(px) < asof})  # fmt: skip
    first: dict[str, Prices] = {}
    for p in purchases:  # one company, one price history: the one from the first year it was picked
        first.setdefault(companies[(p.year, p.ticker)], stocks[(p.year, p.ticker)])
    lines = {
        "Hold": sum(x["value"] for x in picks),
        "Rebalanced": rebalanced([(p.buy_day, companies[(p.year, p.ticker)]) for p in purchases], first, asof),
        "Top 10": sum(bought(stocks[(p.year, t)], p.buy_day, asof, STAKE / 10, t) for p in purchases for t in p.top10),
        "SPMO": sum(bought(funds["SPMO"], p.buy_day, asof, STAKE, "SPMO") for p in purchases),
        "SSO": sum(bought(funds["SSO"], p.buy_day, asof, STAKE, "SSO") for p in purchases),
        "S&P 500": sum(x["index"] for x in picks),
    }
    return {"money_in": STAKE * len(purchases), "lines": lines, "picks": picks, "stopped": {k: v for k, v in stopped.items() if v}}


def flags(clean: dict) -> list[str]:
    """Things to know about the clean record. Information only; nothing here is acted on in the month."""
    out = [f"{x['ticker']} (bought January {x['year']}) is worth ${x['value']:,.0f}, under the $4,000 worst-pick line." for x in clean["picks"] if x["value"] < WORST_PICK]
    hold, half = clean["lines"]["Hold"], EARLY_STOP * clean["lines"]["S&P 500"]
    where = "BELOW the Part 2 early-stop line" if hold < half else "above the Part 2 early-stop line"
    return [*out, f"The picks together are worth ${hold:,.0f}; half the comparison is ${half:,.0f}: {where}."]


# ---------- the saved picks ----------


def history_purchases() -> list[Purchase]:
    """January 2022 to 2026 under the chosen rule, read from the saved file and never worked out again."""
    years = json.loads(HISTORY.read_text())["years"]
    out = []
    for b in HISTORY_YEARS:
        y = years[str(b)]
        if len(set(y["top10"])) != 10 or y["top10"][0] != y["pick"] or date.fromisoformat(y["buy_day"]).year != b:
            raise SystemExit(f"refused: the saved picks have no sound top 10 for {b}")
        out.append(Purchase(b, date.fromisoformat(y["buy_day"]), y["pick"], tuple(y["top10"])))
    return out


def clean_purchases(path: Path | None = None) -> list[Purchase]:
    """The clean record's picks, if any have been saved. Never invented here; a malformed entry stops the section."""
    path = path or PICKS
    if not path.exists():
        return []
    raw = json.loads(path.read_text())["purchases"]
    if not all(isinstance(p.get("top10"), list) and isinstance(p.get("ticker"), str) for p in raw):
        raise Missing("a sound saved pick (a ticker and a list of ten names)")
    out = [Purchase(int(p["year"]), date.fromisoformat(p["buy_day"]), p["ticker"], tuple(p["top10"])) for p in raw]
    for p in out:
        names_ok = isinstance(p.ticker, str) and all(isinstance(t, str) and t for t in p.top10) and p.top10[:1] == (p.ticker,)
        if not names_ok or len(p.top10) != 10 or len(set(p.top10)) != 10 or p.buy_day < date(2027, 1, 4) or p.buy_day.year != p.year:
            raise Missing(f"a sound saved pick for {p.year} (ten names and a buy day in that year, from 2027-01-04)")
    if len({p.year for p in out}) != len(out):
        raise Missing("one saved pick per year")
    return out


# ---------- market data ----------


def bars(symbols: list[str], start: date, end: date, asof: date | None, key: str, secret: str) -> dict[str, Prices]:
    """Adjusted daily closes per ticker. `asof` names each company by the ticker it had on that date. A rejected request is split
    in half until the one bad ticker is alone; that ticker comes back with no prices, which the caller treats as missing."""
    out: dict[str, Prices] = {s: {} for s in symbols}
    token = None
    while True:
        query = {"symbols": ",".join(symbols), "timeframe": "1Day", "start": start.isoformat(), "end": end.isoformat(), "adjustment": "all", "feed": "sip", "limit": "10000"}
        if asof:
            query["asof"] = asof.isoformat()
        if token:
            query["page_token"] = token
        try:
            page = run._get(run.BARS_URL, query, key, secret)
        except urllib.error.HTTPError as exc:
            if exc.code not in (400, 404, 422):
                raise
            if len(symbols) == 1:
                return {symbols[0]: {}}  # rejected alone: no prices at all, never part of a history
            half = len(symbols) // 2
            return {**bars(symbols[:half], start, end, asof, key, secret), **bars(symbols[half:], start, end, asof, key, secret)}
        for sym, rows in (page.get("bars") or {}).items():
            for b in rows:
                day = date.fromisoformat(str(b["t"])[:10])
                if not start <= day <= end:
                    raise SystemExit(f"refused: a bar dated {day} is outside {start} to {end}")
                out.setdefault(sym, {})[day] = float(b["c"])
        token = page.get("next_page_token")
        run.time.sleep(run.PAUSE)
        if not token:
            return out


def name_changes(start: date, end: date, key: str, secret: str) -> list[run.Change]:
    out: list[run.Change] = []
    token = None
    while True:
        query = {"types": "name_change", "start": start.isoformat(), "end": end.isoformat(), "limit": "1000"}
        if token:
            query["page_token"] = token
        page = run._get(run.ACTIONS_URL, query, key, secret)
        out += [run.Change(c["old_symbol"], c["new_symbol"], date.fromisoformat(str(c["process_date"])[:10])) for c in (page.get("corporate_actions") or {}).get("name_changes", [])]
        token = page.get("next_page_token")
        run.time.sleep(run.PAUSE)
        if not token:
            if not out:  # years of ticker changes cannot be empty: an empty answer is a failed source, not "no renames"
                raise Missing("any ticker change on record (the source answered with none)")
            return out


def membership() -> run.Record:
    listing = json.loads(run._public(run.RECORD_LIST_URL))
    found = [f for f in listing if f.get("name", "").startswith(run.RECORD_PREFIX) and f["name"].endswith(".csv")]
    if len(found) != 1:
        raise Missing("the index membership file (expected exactly one)")
    return run.parse_record(run._public(found[0]["download_url"]).decode("utf-8-sig"))


def record_from_market(purchases: list[Purchase], funds: dict[str, Prices], changes: list[run.Change], sessions: dict[int, tuple[date, date]], asof: date, key: str, secret: str) -> dict:
    """Fetch what one record needs and work out its six lines. Any missing price raises Missing."""
    stocks: dict[tuple[int, str], Prices] = {}
    companies: dict[tuple[int, str], str] = {}
    for p in purchases:
        year_end = sessions[p.year - 1][1]
        names = list(dict.fromkeys((p.ticker, *p.top10)))
        got = bars(names, p.buy_day, asof, year_end, key, secret)
        for t in names:
            if not got.get(t):
                raise Missing(f"any price for {t} (bought January {p.year})")
            stocks[(p.year, t)] = got[t]
        companies[(p.year, p.ticker)] = run.company(p.ticker, year_end, changes)[0]
    return record_values(purchases, stocks, funds, companies, asof)


def members_at_close(record: run.Record, changes: list[run.Change], first: date, last: date) -> list[str]:
    """Companies in the index at the close of `last`, each named by the ticker it has then. The same rule as year_end.py's
    function of this name (a check holds the two together); kept here so the page does not import the back-test."""
    known = [c for c in changes if c.day <= last]
    day, tickers = run.rows_in_year(record, first, last)[-1]
    return sorted({run.company(t, day, known, tickers)[0] for t in tickers})


def standings(record: run.Record, changes: list[run.Change], sessions: dict[int, tuple[date, date]], latest: date, key: str, secret: str) -> dict:
    """Every company in the index at the close of `latest`, ranked by its return since the last close of the year before
    (YEAR-END-MEMBERS.md). A company whose first price anywhere is dated inside the year has no full-year return: it is not ranked,
    and is named. Any other member without usable prices is left out, and more than the limit of those stops the ranking."""
    first, prev_end = sessions[latest.year][0], sessions[latest.year - 1][1]
    if (latest - record[-1][0]).days > LIST_DAYS:
        raise Missing(f"an up-to-date index list (its last change is dated {record[-1][0]})")
    if prev_end != final_session(latest.year - 1):
        raise Missing(f"the final trading day of {latest.year - 1} (prices show {prev_end})")
    members = members_at_close(record, changes, first, latest)
    prev: dict[str, float] = {}
    end: dict[str, float] = {}
    for i in range(0, len(members), 100):
        chunk = members[i : i + 100]
        for day, into in ((prev_end, prev), (latest, end)):
            into.update({t: px[day] for t, px in bars(chunk, day, day, latest, key, secret).items() if day in px})
    ranked, missing = run.rank_year(members, prev, end)
    new: dict[str, date] = {}
    first_bar: dict[str, date] = {}  # the first price on record of every member that has a close now but none a year ago
    for t in [t for t in missing if end.get(t, 0) > 0]:
        days = bars([t], OLDEST, latest, latest, key, secret)[t]  # its whole history: only a first-ever price inside the year excuses it
        if days:
            first_bar[t] = min(days)
        if days and min(days).year == latest.year:
            new[t] = min(days)
    left_out = [t for t in missing if t not in new]
    if len(left_out) > run.MAX_MISSING:
        raise Missing(f"prices for {len(left_out)} of the {len(members)} index members")
    return {"year": latest.year, "through": latest, "members": members, "prev": prev, "end": end, "ranked": ranked, "left_out": left_out, "first_traded": new, "first_bar": first_bar, "list_dated": record[-1][0]}


def race(record: run.Record, changes: list[run.Change], sessions: dict[int, tuple[date, date]], latest: date, key: str, secret: str) -> dict:
    """The five best so far in the year of the latest close, for the page."""
    got = standings(record, changes, sessions, latest, key, secret)
    return {"year": got["year"], "through": latest, "members": len(got["members"]), "left_out": got["left_out"], "first_traded": got["first_traded"], "top": got["ranked"][:5], "list_dated": got["list_dated"]}


# ---------- the page ----------


def money(x: float) -> str:
    return f"${x:,.0f}"


def versus(x: float, index: float) -> str:
    gap = x - index
    return "level" if round(gap) == 0 else f"{money(abs(gap))} {'ahead' if gap > 0 else 'behind'} ({100 * gap / index:+.1f}%)"


def record_section(title: str, rec: dict | str) -> list[str]:
    if isinstance(rec, str):
        return [f"### {title}", "", rec, ""]
    index = rec["lines"]["S&P 500"]
    out = [f"### {title}", "", f"Money in on every line: {money(rec['money_in'])}.", "", "| Line | Worth now | Against the S&P 500 |", "|---|---|---|"]
    out += [f"| {name} | {money(rec['lines'][name])} | {'the yardstick' if name == 'S&P 500' else versus(rec['lines'][name], index)} |" for name in LINES]
    out += ["", "| Bought | Pick | Worth now | Same money in the S&P 500 | |", "|---|---|---|---|---|"]
    out += [f"| January {x['year']} | {x['ticker']}{' (stopped trading)' if x['stopped'] else ''} | {money(x['value'])} | {money(x['index'])} | {'ahead' if x['value'] > x['index'] else 'behind'} |" for x in rec["picks"]]
    return [*out, ""]


def page(asof: date, history: dict | str, clean: dict | str, racing: dict | str, problems: list[str], year_over: bool = False, asked: date | None = None) -> str:
    out = [f"# Yearly leader: monthly page, prices through {asof}" + (f" (asked for {asked}; the latest close on record is earlier)" if asked and asked != asof else ""), "",
           "This page changes nothing. Look monthly, decide yearly. Lines 2 to 5 are for comparison only; SPMO and SSO are yardsticks, not suggestions.", "",
           "## The record so far", ""]  # fmt: skip
    out += record_section("History: the five purchases of January 2022 to 2026 (already seen when the rule was written)", history)
    out += record_section("Clean record: purchases from January 2027 on", clean)
    out += ["## This year's race", ""]
    if isinstance(racing, str):
        out += [racing, ""]
    else:
        out += [f"{racing['year']}, through the close of {racing['through']}, among {racing['members']} companies in the index at that close:", ""]
        out += [f"{i}. {t} {100 * r:+.1f}%" for i, (t, r) in enumerate(racing["top"], 1)]
        if not racing["top"]:
            out += ["", "No ranking yet."]
        elif year_over:
            out += ["", f"That year is finished. By the rule, January's pick is {racing['top'][0][0]}, if it has a price on the buy day."]
        else:
            out += ["", f"If the year ended today, January's pick would be {racing['top'][0][0]}."]
        if racing["left_out"]:
            out += [f"Left out for no usable prices, so the list may be missing a leader: {', '.join(racing['left_out'])}."]
        if racing["first_traded"]:
            out += ["Not ranked because they first traded this year (worth a look in case one is an older company under a new ticker): " + ", ".join(f"{t} ({d})" for t, d in sorted(racing["first_traded"].items())) + "."]
        out += [f"Index list last changed on {racing['list_dated']}.", ""]
    out += ["## Things to know (no action in the month)", ""]
    notes = flags(clean) if isinstance(clean, dict) else []
    for rec in (history, clean):
        if isinstance(rec, dict):
            notes += [f"{name}: prices end on {last}. Treated as stopped trading and held at that last price." for name, last in rec["stopped"].items()]
    out += [f"- {n}" for n in notes] or ["Nothing to flag."]
    out += ["", "## What could not be checked", ""]
    out += [f"- {p}" for p in problems] or ["Everything this page needs was read."]
    return "\n".join(out) + "\n"


FAILURES = (urllib.error.URLError, http.client.HTTPException, OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError, SystemExit)


def final_session(year: int) -> date:
    """The last trading day of a year: December 31, or the Friday before when that falls on a weekend."""
    d = date(year, 12, 31)
    return d - timedelta(days=max(0, d.weekday() - 4))


def why(exc: BaseException) -> str:
    return f"HTTP {exc.code}" if isinstance(exc, urllib.error.HTTPError) else str(exc) if isinstance(exc, SystemExit) else type(exc).__name__


def build(asof: date, key: str, secret: str) -> tuple[str, int]:
    """The page and an exit code: 0 when everything was read, 1 when anything could not be checked."""

    def nothing(reason: str) -> tuple[str, int]:
        text = page(asof, "Not shown.", "Not shown.", "Not shown.", [f"{reason} Nothing on this page could be worked out."])
        return text.replace(f"prices through {asof}", f"no usable prices (asked for {asof})", 1), 1

    try:  # the login check: if this fails nothing else is tried
        funds = bars(list(FUNDS), date(2021, 12, 1), asof, None, key, secret)
    except FAILURES as exc:
        return nothing(f"The price service could not be read ({why(exc)}).")
    lacking = [f for f in FUNDS if not funds.get(f)]
    if lacking:
        return nothing(f"No prices came back for {', '.join(lacking)}.")
    latest = max(funds["SPY"])
    if (asof - latest).days > LATE_DAYS:
        return nothing(f"The index fund's prices end on {latest}, well before {asof}.")
    behind = [f for f in FUNDS if max(funds[f]) != latest]
    if behind:
        return nothing(f"Prices for {', '.join(behind)} do not run to {latest}.")
    sessions = run.sessions_by_year(sorted(funds["SPY"]))
    problems: list[str] = []

    def attempt(what: str, fn):  # noqa: ANN001, ANN202
        try:
            return fn()
        except Missing as exc:
            problems.append(f"{what}: could not read {exc}. No figures are shown for it.")
        except FAILURES as exc:
            problems.append(f"{what}: a source failed ({why(exc)}). No figures are shown for it.")
        return "Could not be checked this month; see the end of the page."

    changes = attempt("Ticker changes", lambda: name_changes(date(2021, 1, 1), latest, key, secret))
    if isinstance(changes, str):
        history = clean = racing = changes
    else:
        history = attempt("The history record", lambda: record_from_market(history_purchases(), funds, changes, sessions, latest, key, secret))
        saved = attempt("The clean record", clean_purchases)
        if isinstance(saved, str):
            clean = saved
        else:
            # a January whose buy day is over should have a saved pick; a missed save is said out loud, never left looking normal
            have = {p.year for p in saved}
            unsaved = [b for b in range(FIRST_PICK_YEAR, min(latest.year, LAST_PICK_YEAR) + 1) if b in sessions and sessions[b][0] < latest and b not in have]
            if unsaved:
                problems.append(f"The clean record: no pick is saved for January {', '.join(map(str, unsaved))}, though the first trading day of that January has passed. No pick has been saved by the pick step (pick.py).")
            if saved:
                clean = attempt("The clean record", lambda: record_from_market(saved, funds, changes, sessions, latest, key, secret))
            elif unsaved:
                clean = "Not started. No pick has been saved, though the first paper purchase was due at the January 4, 2027 close; see the end of the page."
            else:
                clean = "Not started. No pick has been saved yet. The first paper purchase is at the January 4, 2027 close (approved by Devin on 2026-12-29: a written record only, no orders, no real money)."
        if asof.year > latest.year and latest != final_session(latest.year):
            problems.append(f"This year's race: prices end on {latest}, before the final trading day of {latest.year} ({final_session(latest.year)}), so the finished year's leader cannot be named. No figures are shown for it.")
            racing = "Could not be checked this month; see the end of the page."
        else:
            racing = attempt("This year's race", lambda: race(membership(), changes, sessions, latest, key, secret))
        if isinstance(racing, dict) and racing["left_out"]:
            problems.append(f"This year's race: {len(racing['left_out'])} index member(s) had no usable prices and were left out ({', '.join(racing['left_out'])}); the list may be missing a leader.")
    return page(latest, history, clean, racing, problems, year_over=asof.year > latest.year, asked=asof), 1 if problems else 0


def main(argv: list[str]) -> int:
    asof = date.today() - timedelta(days=1)
    if len(argv) == 3 and argv[1] == "--asof":
        asof = date.fromisoformat(argv[2])
    elif len(argv) != 1:
        print(__doc__)
        return 2
    key, secret = os.environ.get("ALPACA_API_KEY", "").strip(), os.environ.get("ALPACA_SECRET_KEY", "").strip()
    if not key.startswith("PK") or not secret or not (key + secret).isprintable() or " " in key + secret:
        print("Could not start: the paper data login is missing. It needs a paper key (its id starts with PK) in ALPACA_API_KEY and ALPACA_SECRET_KEY.")
        return 1
    text, code = build(asof, key, secret)
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
