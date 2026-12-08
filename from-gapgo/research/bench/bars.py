"""Consolidated one-minute bars, fetched once and cached per ticker-day.

Outcomes are scored on the consolidated tape (feed=sip), which the free data
plan serves for anything older than 15 minutes. Live detection ran on one
venue's bars; grading on the full tape removes that venue's gaps from the
outcome side. Credentials are read from the environment and sent in headers.

Crypto pairs (a symbol with a slash, such as BTC/USD) come from the free crypto
bars endpoint of the same provider. They trade around the clock, so their day
file holds every minute from midnight to 16:00 New York time, not just the
regular session.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
OPEN_MIN = 9 * 60 + 30
CLOSE_MIN = 16 * 60
DATA_URL = "https://data.alpaca.markets/v2/stocks/bars"
CRYPTO_URL = "https://data.alpaca.markets/v1beta3/crypto/us/bars"
MIN_DELAY_MIN = 16  # the free plan serves the consolidated tape after 15 minutes


class MinuteBar(NamedTuple):
    minute: int  # minutes after midnight, New York time, at the bar's start
    open: float
    high: float
    low: float
    close: float
    volume: float


class DayBars:
    """One ticker's regular-session bars for one day, oldest first."""

    __slots__ = ("bars", "_minutes")

    def __init__(self, bars: list[MinuteBar]) -> None:
        self.bars = sorted(bars, key=lambda b: b.minute)
        self._minutes = [b.minute for b in self.bars]

    def __len__(self) -> int:
        return len(self.bars)

    def first_index_at_or_after(self, minute: int) -> int:
        lo, hi = 0, len(self._minutes)
        while lo < hi:
            mid = (lo + hi) // 2
            if self._minutes[mid] < minute:
                lo = mid + 1
            else:
                hi = mid
        return lo

    def last_before(self, minute: int) -> MinuteBar | None:
        idx = self.first_index_at_or_after(minute) - 1
        return self.bars[idx] if idx >= 0 else None

    def at_or_before(self, minute: int) -> MinuteBar | None:
        return self.last_before(minute + 1)


@dataclass
class FetchStats:
    api_calls: int = 0
    ticker_days_fetched: int = 0
    ticker_days_cached: int = 0
    ticker_days_empty: int = 0
    seconds: float = 0.0


def is_crypto(symbol: str) -> bool:
    return "/" in symbol


def cache_path(root: Path, ticker: str, day: str) -> Path:
    safe = "".join(ch if ch.isalnum() else "_" for ch in ticker.upper())
    return root / safe / f"{day}.json"


def read_cached(root: Path, ticker: str, day: str) -> DayBars | None:
    path = cache_path(root, ticker, day)
    if not path.exists():
        return None
    rows = json.loads(path.read_text(encoding="utf-8"))["bars"]
    return DayBars([MinuteBar(int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5])) for r in rows])


def _write_cached(root: Path, ticker: str, day: str, bars: list[MinuteBar], feed: str = "sip") -> None:
    path = cache_path(root, ticker, day)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"ticker": ticker, "day": day, "feed": feed, "bars": [list(b) for b in bars]}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def _parse(raw: list[dict], lo: int = OPEN_MIN) -> list[MinuteBar]:
    out = []
    for r in raw:
        et = datetime.fromisoformat(str(r["t"]).replace("Z", "+00:00")).astimezone(ET)
        minute = et.hour * 60 + et.minute
        if lo <= minute < CLOSE_MIN:
            out.append(MinuteBar(minute, float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])))
    return out


def _request(params: dict[str, str], key: str, secret: str, url: str = DATA_URL) -> dict:
    req = urllib.request.Request(
        f"{url}?{urllib.parse.urlencode(params)}",
        headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret, "Accept": "application/json"},
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 - fixed https host
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt < 3:
                time.sleep(5 * (attempt + 1))
                continue
            # Status only: the request object carries the credentials.
            raise RuntimeError(f"bar request failed: HTTP {exc.code}") from None
    raise RuntimeError("bar request failed: rate limited")


def _fetch_stock_rows(
    symbols: list[str], start: datetime, end: datetime, key: str, secret: str, stats: FetchStats
) -> dict[str, list[dict]]:
    got: dict[str, list[dict]] = {s: [] for s in symbols}
    for chunk_start in range(0, len(symbols), 25):
        chunk = symbols[chunk_start : chunk_start + 25]
        token: str | None = None
        while True:
            params = {
                "symbols": ",".join(chunk),
                "timeframe": "1Min",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "feed": "sip",
                "adjustment": "raw",
                "limit": "10000",
                "sort": "asc",
            }
            if token:
                params["page_token"] = token
            body = _request(params, key, secret)
            stats.api_calls += 1
            for sym, rows in (body.get("bars") or {}).items():
                got.setdefault(sym, []).extend(rows)
            token = body.get("next_page_token")
            if not token:
                break
            time.sleep(0.35)
        time.sleep(0.35)
    return got


def _fetch_crypto_rows(
    symbols: list[str], start: datetime, end: datetime, key: str, secret: str, stats: FetchStats
) -> dict[str, list[dict]]:
    """Free crypto bars: midnight to 16:00 New York time, one request per symbol and page."""
    got: dict[str, list[dict]] = {s: [] for s in symbols}
    for sym in symbols:
        token: str | None = None
        while True:
            params = {
                "symbols": sym,
                "timeframe": "1Min",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "limit": "10000",
                "sort": "asc",
            }
            if token:
                params["page_token"] = token
            body = _request(params, key, secret, CRYPTO_URL)
            stats.api_calls += 1
            for name, rows in (body.get("bars") or {}).items():
                got.setdefault(name, []).extend(rows)
            token = body.get("next_page_token")
            if not token:
                break
            time.sleep(0.35)
        time.sleep(0.35)
    return got


def fetch_day(symbols: list[str], day: str, root: Path, stats: FetchStats, *, now: datetime | None = None) -> None:
    """Fetch and cache one day's bars for every symbol not already cached.

    Equities: regular-session bars on the consolidated tape. Crypto pairs: every
    minute from midnight to 16:00 New York time.
    """
    need = [s for s in sorted(set(symbols)) if not cache_path(root, s, day).exists()]
    stats.ticker_days_cached += len(set(symbols)) - len(need)
    if not need:
        return
    session_start = datetime.fromisoformat(f"{day}T09:30:00").replace(tzinfo=ET)
    midnight = datetime.fromisoformat(f"{day}T00:00:00").replace(tzinfo=ET)
    end = datetime.fromisoformat(f"{day}T16:00:00").replace(tzinfo=ET)
    if (now or datetime.now(ET)) < end + timedelta(minutes=MIN_DELAY_MIN):
        raise RuntimeError(f"{day} is not complete on the delayed consolidated tape yet; fetch it after the close")
    key = os.environ.get("ALPACA_PAPER_API_KEY", "").strip()
    secret = os.environ.get("ALPACA_PAPER_SECRET", "").strip()
    if not key or not secret:
        raise RuntimeError("ALPACA_PAPER_API_KEY / ALPACA_PAPER_SECRET are not set in this environment")
    started = time.monotonic()
    stocks = [s for s in need if not is_crypto(s)]
    coins = [s for s in need if is_crypto(s)]
    got: dict[str, list[dict]] = {}
    if stocks:
        got.update(_fetch_stock_rows(stocks, session_start, end, key, secret, stats))
    if coins:
        got.update(_fetch_crypto_rows(coins, midnight, end, key, secret, stats))
    for sym in need:
        crypto = is_crypto(sym)
        bars = _parse(got.get(sym, []), lo=0 if crypto else OPEN_MIN)
        _write_cached(root, sym, day, bars, feed="alpaca_crypto" if crypto else "sip")
        stats.ticker_days_fetched += 1
        if not bars:
            stats.ticker_days_empty += 1
    stats.seconds += time.monotonic() - started


def manifest_hash(root: Path, ticker_days: list[tuple[str, str]]) -> str:
    """One hash over every cached file a run read, so a receipt pins its bars."""
    digest = hashlib.sha256()
    for ticker, day in sorted(set(ticker_days)):
        path = cache_path(root, ticker, day)
        digest.update(f"{ticker}|{day}|".encode())
        digest.update(hashlib.sha256(path.read_bytes()).digest() if path.exists() else b"missing")
    return digest.hexdigest()
