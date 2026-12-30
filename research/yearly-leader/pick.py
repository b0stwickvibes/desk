"""Works out and saves one January's yearly-leader pick for the paper record (YEAR-END-MEMBERS.md). A written record only:
market-data requests with the paper data key, no orders of any kind.

  pick.py 2027          after the final trading day of 2026: prints the ranking and the names a person should look at. Adds nothing
                        to the pick record. The first time, it stamps the day the pick was worked out (pick_seen.json: names and
                        a date, no prices).
  pick.py 2027 --save   on a day after the buy day: works it out again, has pick_check.py work it out separately from the same
                        downloaded figures, and only if the two agree adds the pick to picks.json. A saved year is never changed.

The buy day follows the written rule (PROPOSAL.md, Part 2). A pick first worked out on or before the first trading day of
January is bought at that day's close. A pick first worked out later is bought at the close of the first trading day on or
after the day it was worked out, and marked late: it is never written in at an earlier price. More than five trading days
late needs the reason:  pick.py 2027 --save --reason "why it was late"
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import monthly  # noqa: E402

run = monthly.run
KEPT = HERE / "raw_pick"  # the figures a pick was worked out from; holds prices, so it is git-ignored
CHECK = HERE / "pick_check.py"
SEEN = HERE / "pick_seen.json"  # the day each year's pick was first worked out; names and dates only
FIRST_YEAR = 2027
DEPTH = 30  # how far down the ranking to look for ten names with a price on the buy day


def today() -> date:
    """The date in New York, where the market keeps its days."""
    return datetime.now(ZoneInfo("America/New_York")).date()


def first_session(b: int) -> date:
    """The first trading day of January by the calendar: the first weekday after New Year's Day, which is kept on Monday when
    January 1 falls on a Sunday. If the market shut on that day for any other reason, a person has to decide; nothing is saved."""
    d = date(b, 1, 3 if date(b, 1, 1).weekday() == 6 else 2)
    while d.weekday() > 4:
        d += timedelta(days=1)
    return d


def record_text() -> str:
    """The index membership file as text, kept whole so the second script can read it its own way."""
    listing = json.loads(run._public(run.RECORD_LIST_URL))
    found = [f for f in listing if f.get("name", "").startswith(run.RECORD_PREFIX) and f["name"].endswith(".csv")]
    if len(found) != 1:
        raise monthly.Missing("the index membership file (expected exactly one)")
    return run._public(found[0]["download_url"]).decode("utf-8-sig")


def stamp(b: int, names: list[str]) -> date:
    """The day this year's pick was first worked out. Written once and never changed; a later ranking that differs stops."""
    seen = json.loads(SEEN.read_text()) if SEEN.exists() else {}
    if str(b) not in seen:
        seen[str(b)] = {"seen_on": today().isoformat(), "ranked": names}
        draft = SEEN.with_name(SEEN.name + ".new")
        draft.write_text(json.dumps(seen, indent=1) + "\n")
        draft.replace(SEEN)
    mark = seen[str(b)]
    if mark.get("ranked") != names:
        raise monthly.Missing(f"the same ranking as on {mark.get('seen_on')}, when the pick was first worked out (it was {mark.get('ranked', [])[:3]}..., now {names[:3]}...); a person has to look")
    day = date.fromisoformat(mark["seen_on"])
    if day > today():
        raise monthly.Missing(f"a sound stamp for {b} (it is dated {day}, after today)")
    return day


def work_out(b: int, key: str, secret: str) -> dict:
    """Everything the pick for January of year b rests on. Raises monthly.Missing when the finished year cannot be ranked."""
    y = b - 1
    spy = monthly.bars(["SPY"], date(y - 1, 12, 1), today() - timedelta(days=1), None, key, secret)["SPY"]  # finished days only
    sessions = run.sessions_by_year(sorted(spy))
    last = monthly.final_session(y)
    if last >= today() or y not in sessions or sessions[y][1] != last or y - 1 not in sessions:  # the day itself may hold a part-day price
        raise monthly.Missing(f"prices through the final trading day of {y} ({last}); run this on a later day")
    changes = monthly.name_changes(date(2021, 1, 1), last, key, secret)
    text = record_text()
    got = monthly.standings(run.parse_record(text), changes, sessions, last, key, secret)
    names = [t for t, _ in got["ranked"][:DEPTH]]
    seen_on = stamp(b, names)
    opening = sessions[b][0] if b in sessions else None  # the first day of the new year with prices, if any yet
    late = seen_on > first_session(b)
    # on time: the first trading day's close. Late: the close of the first trading day on or after the day it was worked out.
    buy_day = next((d for d in sorted(spy) if d >= seen_on), None) if late else opening
    behind = len([d for d in spy if first_session(b) < d <= buy_day]) if late and buy_day else 0
    # the names are the tickers each company had at the year's last close, so the prices are asked for under those tickers
    buy = {t: px[buy_day] for t, px in monthly.bars(names, buy_day, buy_day, last, key, secret).items() if buy_day in px} if buy_day else {}
    top10 = [t for t in names if buy.get(t, 0) > 0][:10]
    return {"year": b, "ranked_year": y, "first": sessions[y][0], "last": last, "buy_day": buy_day, "got": got, "buy": buy, "top10": top10,
            "seen_on": seen_on, "opening": opening, "late": late, "behind": behind,
            "passed_over": [t for t in names[: names.index(top10[-1]) + 1] if t not in top10] if top10 else [], "text": text, "changes": changes}


def keep(w: dict) -> Path:
    """Writes the downloaded figures for the second script. Dates as text; nothing here goes into git."""
    KEPT.mkdir(exist_ok=True)
    out = KEPT / f"{w['year']}.json"
    got = w["got"]
    out.write_text(json.dumps({"year": w["year"], "ranked_year": w["ranked_year"], "first": w["first"].isoformat(), "last": w["last"].isoformat(),
                               "buy_day": w["buy_day"].isoformat(), "csv": w["text"], "changes": [[c.old, c.new, c.day.isoformat()] for c in w["changes"]],
                               "prev": got["prev"], "end": got["end"], "first_bar": {t: d.isoformat() for t, d in got["first_bar"].items()}, "buy": w["buy"]}))
    return out


def check(kept: Path) -> dict:
    """The second script's answer from the same figures. It shares no code with this one and runs on its own."""
    try:
        done = subprocess.run([sys.executable, "-I", str(CHECK), str(kept)], capture_output=True, text=True, timeout=120, check=False)
    except subprocess.TimeoutExpired:
        raise monthly.Missing("an answer from the second script (it did not finish in two minutes)") from None
    if done.returncode != 0:
        raise monthly.Missing(f"an answer from the second script ({done.stderr.strip()[-200:] or 'it stopped'})")
    return json.loads(done.stdout)


def show(w: dict) -> None:
    got, y = w["got"], w["ranked_year"]
    print(f"Yearly leader pick for January {w['year']}: the best stock of {y} among {len(got['members'])} companies in the index at the close of {w['last']}.")
    print(f"Index list last changed on {got['list_dated']}.")
    for n, (t, r) in enumerate(got["ranked"][:10], 1):
        print(f"  {n:>2}. {t:<6} {100 * r:+.1f}%")
    if got["first_traded"]:
        print("Not ranked because they first traded in " + f"{y}. Look at each before the pick is saved, in case one is an older company under a new ticker: "
              + ", ".join(f"{t} ({d})" for t, d in sorted(got["first_traded"].items())) + ".")
    if got["left_out"]:
        print(f"Left out for no usable prices, so the list may be missing a leader: {', '.join(got['left_out'])}.")
    print(f"First worked out on {w['seen_on']}." + (f" That is after the first trading day of {w['year']} ({first_session(w['year'])}), so this pick is late: "
                                                     "it is bought at the close of the first trading day on or after that date, never at an earlier price." if w["late"] else ""))
    if w["buy_day"] is None:
        print("The buy day has no prices yet, so the buy day's close and the final ten are not known.")
    else:
        print(f"Buy day: {w['buy_day']}. Ten names with a price that day: {' '.join(w['top10'])}.")
        if w["passed_over"]:
            print(f"Passed over for no price on the buy day: {', '.join(w['passed_over'])}.")


def save(w: dict, reason: str = "") -> str | None:
    """Adds the pick to picks.json, or returns the reason it was refused."""
    b, buy_day = w["year"], w["buy_day"]
    monthly.clean_purchases()  # every pick already saved must be sound before anything is added
    raw = json.loads(monthly.PICKS.read_text()) if monthly.PICKS.exists() else {"purchases": []}
    if any(int(p["year"]) == b for p in raw["purchases"]):
        return f"a pick for {b} is already saved; a saved year is never changed"
    if buy_day is None or buy_day < date(FIRST_YEAR, 1, 4) or buy_day >= today():
        return f"the buy day ({buy_day}) must be a finished trading day on or after {FIRST_YEAR}-01-04"
    if w["opening"] != first_session(b):
        return f"prices show {w['opening']} as the first trading day of {b} but the calendar says {first_session(b)}; a person has to look"
    if w["late"] and w["behind"] > 5 and not reason.strip():
        return f"this pick is {w['behind']} trading days late; more than five needs the reason, given as --reason \"...\""
    if len(w["top10"]) != 10:
        return f"only {len(w['top10'])} of the top {DEPTH} names had a price on the buy day"
    other = check(keep(w))
    mine = {"pick": w["top10"][0], "top10": w["top10"], "members": len(w["got"]["members"]), "left_out": sorted(w["got"]["left_out"]), "first_traded": sorted(w["got"]["first_traded"])}
    if other != mine:
        return f"the second script disagrees. This one: {mine}. The second: {other}"
    raw["purchases"].append({"year": b, "buy_day": buy_day.isoformat(), "ticker": w["top10"][0], "top10": w["top10"], "saved_on": today().isoformat(),
                             "rule": "in the index at the close of the last trading day of the year before", "left_out": mine["left_out"], "first_traded_not_ranked": mine["first_traded"], "passed_over_no_buy_day_price": w["passed_over"],
                             "first_worked_out_on": w["seen_on"].isoformat(), "late": w["late"], "trading_days_late": w["behind"], **({"late_reason": reason.strip()} if w["late"] and reason.strip() else {})})
    draft = monthly.PICKS.with_name(monthly.PICKS.name + ".new")
    draft.write_text(json.dumps(raw, indent=1) + "\n")
    try:
        monthly.clean_purchases(draft)  # the monthly page must be able to read it, checked before it replaces the saved file
    except monthly.Missing as exc:
        draft.unlink()
        return f"the new pick would not be readable by the monthly page ({exc})"
    draft.replace(monthly.PICKS)  # one step: the saved file is either the old one or the new one, never half of each
    return None


def main(argv: list[str]) -> int:
    reason = argv[4] if len(argv) == 5 and argv[2:4] == ["--save", "--reason"] else ""
    if len(argv) < 2 or not argv[1].isdigit() or (argv[2:] not in ([], ["--save"]) and not reason.strip()) or not FIRST_YEAR <= int(argv[1]) <= monthly.LAST_PICK_YEAR:
        print(__doc__)
        return 2
    key, secret = os.environ.get("ALPACA_API_KEY", "").strip(), os.environ.get("ALPACA_SECRET_KEY", "").strip()
    if not key.startswith("PK") or not secret or not (key + secret).isprintable() or " " in key + secret:
        print("Could not start: the paper data login is missing. It needs a paper key (its id starts with PK) in ALPACA_API_KEY and ALPACA_SECRET_KEY.")
        return 1
    try:
        w = work_out(int(argv[1]), key, secret)
        show(w)
        if argv[2:3] != ["--save"]:
            print("Nothing saved to the pick record. This was a look only.")
            return 0
        refused = save(w, reason)
    except monthly.Missing as exc:
        print(f"Could not work out the pick: could not read {exc}. Nothing saved.")
        return 1
    except monthly.FAILURES as exc:
        print(f"Could not work out the pick: a source failed ({monthly.why(exc)}). Nothing saved.")
        return 1
    if refused:
        print(f"Not saved: {refused}.")
        return 1
    print(f"Saved: January {w['year']} pick {w['top10'][0]}, paper purchase at the close of {w['buy_day']}{' (late)' if w['late'] else ''}. A written record only; no order was placed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
