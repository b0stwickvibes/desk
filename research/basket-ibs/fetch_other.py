"""Second price source for the one basket stock the public source no longer serves (WBA, delisted 2025).

Market-data requests only, with a paper data key read from the environment. No orders, no account calls.
Writes raw/WBA.csv in the same shape and adjustment (splits and dividends) as run.py's fetch.

    op run --env-file=<file with ALPACA_API_KEY / ALPACA_SECRET_KEY references> -- python research/basket-ibs/fetch_other.py
"""

from __future__ import annotations

import csv
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run  # noqa: E402

URL = "https://data.alpaca.markets/v2/stocks/{symbol}/bars"  # the data host only; never the trading host


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the key to another host: refuse it, so the download just fails."""

    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


_OPEN = urllib.request.build_opener(_NoRedirect).open


def rows_from(pages: list[dict], window: tuple[date, date]) -> list[tuple[str, float, float, float]]:
    """Turn the service's answer into day/high/low/close rows; a day outside the window is refused before its numbers are read."""
    out: list[tuple[str, float, float, float]] = []
    for page in pages:
        for bar in page.get("bars") or []:
            day = date.fromisoformat(str(bar["t"])[:10])
            if not window[0] <= day <= window[1]:
                raise SystemExit(f"refused: a bar dated {day} is outside {window[0]} to {window[1]}")
            out.append((day.isoformat(), round(float(bar["h"]), 6), round(float(bar["l"]), 6), round(float(bar["c"]), 6)))
    if len({r[0] for r in out}) != len(out):
        raise SystemExit("refused: the same day came back twice")
    return sorted(out)


def fetch(symbol: str, window: tuple[date, date], key: str, secret: str) -> list[dict]:
    if window[1] > run.FIRST_LOOK[1]:
        raise SystemExit("refused: the held-back years are not opened by this script")
    pages: list[dict] = []
    token = None
    while True:
        query = {"timeframe": "1Day", "start": window[0].isoformat(), "end": window[1].isoformat(), "adjustment": "all",
                 "feed": "sip", "limit": "10000"}
        if token:
            query["page_token"] = token
        req = urllib.request.Request(URL.format(symbol=symbol) + "?" + urllib.parse.urlencode(query),
                                     headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
        with _OPEN(req, timeout=30) as resp:
            page = json.load(resp)
        pages.append(page)
        token = page.get("next_page_token")
        if not token:
            return pages


def main() -> int:
    key, secret = os.environ.get("ALPACA_API_KEY", "").strip(), os.environ.get("ALPACA_SECRET_KEY", "").strip()
    if not key or not secret:
        print("ALPACA_API_KEY / ALPACA_SECRET_KEY are not set: nothing downloaded")
        return 1
    if not key.startswith("PK"):  # paper key ids start PK; a live key id is refused
        print("refused: the key id does not look like a paper key")
        return 1
    run.RAW.mkdir(exist_ok=True)
    failed = False
    for s in sorted(run.OTHER_SOURCE):
        (run.RAW / f"{s}.csv").unlink(missing_ok=True)  # an older file never stands in for a failed or refused download
        try:
            rows = rows_from(fetch(s, run.FIRST_LOOK, key, secret), run.FIRST_LOOK)
            if not rows:
                raise ValueError("no rows")
        except Exception as exc:  # noqa: BLE001 - name the failure, never the key or the response body
            code = f" {exc.code}" if isinstance(exc, urllib.error.HTTPError) else ""
            print(f"{s}: NOT downloaded ({type(exc).__name__}{code})")
            failed = True
            continue
        with (run.RAW / f"{s}.csv").open("w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([("day", "high", "low", "close"), *rows])
        print(f"{s}: {len(rows)} days, {rows[0][0]} to {rows[-1][0]}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
