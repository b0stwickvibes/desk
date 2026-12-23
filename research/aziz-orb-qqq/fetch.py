"""Read-only market data: QQQ historical SIP bars (1-minute regular hours, plus daily). No trading client.

Loads only the two Alpaca key variables, never prints them. Fails closed (BLOCKED) if SIP does not
load; there is no IEX fallback. Writes data/*.csv.gz and data/manifest.json.
"""
import gzip
import hashlib
import io
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from alpaca.data.enums import Adjustment, DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ENV = Path("/Users/devin/claude-os/projects/gap-go-v2/.env")
FIRST, LAST = "2016-01-01", "2026-12-22"  # last closed session when the study was run


def load_keys() -> tuple[str, str]:
    want = {"ALPACA_API_KEY": None, "ALPACA_SECRET_KEY": None}
    for line in ENV.read_text().splitlines():
        line = line.strip().removeprefix("export ").strip()
        name, sep, value = line.partition("=")
        if sep and name.strip() in want:
            want[name.strip()] = value.strip().strip('"').strip("'")
    missing = [n for n, v in want.items() if not v]
    if missing:
        sys.exit(f"BLOCKED: key variable(s) not set: {missing}")
    return want["ALPACA_API_KEY"], want["ALPACA_SECRET_KEY"]


def pull(client: StockHistoricalDataClient, timeframe: TimeFrame, start: datetime, end: datetime) -> pd.DataFrame:
    for attempt in range(5):
        try:
            res = client.get_stock_bars(StockBarsRequest(
                symbol_or_symbols="QQQ", timeframe=timeframe, start=start, end=end,
                adjustment=Adjustment.RAW, feed=DataFeed.SIP))
            return res.df.reset_index() if len(res.df) else pd.DataFrame()
        except Exception as e:  # type and status only: never echo a request or header
            print(f"retry {attempt} {start.date()} {type(e).__name__} status={getattr(e, 'status_code', '?')}", flush=True)
            time.sleep(10 * (attempt + 1))
    sys.exit(f"BLOCKED: SIP bars did not load for {start.date()}..{end.date()}")


def save(df: pd.DataFrame, name: str) -> str:
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:  # mtime=0: same data, same hash
        gz.write(df.to_csv(index=False).encode())
    (DATA / name).write_bytes(buf.getvalue())
    return hashlib.sha256(buf.getvalue()).hexdigest()


def main() -> None:
    DATA.mkdir(exist_ok=True)
    client = StockHistoricalDataClient(*load_keys())
    utc = timezone.utc
    last = pd.Timestamp(LAST, tz="America/New_York") + pd.Timedelta(hours=23, minutes=59)

    minute, raw_rows = [], 0
    for start in pd.date_range(FIRST, LAST, freq="MS"):
        s = start.to_pydatetime().replace(tzinfo=utc)
        e = min((start + pd.offsets.MonthBegin(1) - pd.Timedelta(seconds=1)).tz_localize(utc), last.tz_convert(utc))
        df = pull(client, TimeFrame.Minute, s, e.to_pydatetime())
        if df.empty:
            sys.exit(f"BLOCKED: no SIP minute bars for {start:%Y-%m}")
        raw_rows += len(df)
        ny = pd.to_datetime(df["timestamp"], utc=True).dt.tz_convert("America/New_York")
        hhmm = ny.dt.hour * 100 + ny.dt.minute
        keep = df.loc[(hhmm >= 930) & (hhmm <= 1559)].copy()
        keep["date"] = ny[keep.index].dt.strftime("%Y-%m-%d")
        keep["time"] = ny[keep.index].dt.strftime("%H:%M")
        minute.append(keep[["date", "time", "open", "high", "low", "close", "volume", "trade_count"]])
        if start.month == 12:
            print(f"{start.year} done, raw rows so far {raw_rows}", flush=True)
    m = pd.concat(minute, ignore_index=True).drop_duplicates(["date", "time"]).sort_values(["date", "time"])

    d = pull(client, TimeFrame.Day, datetime(2016, 1, 1, tzinfo=utc), last.tz_convert(utc).to_pydatetime())
    d["date"] = pd.to_datetime(d["timestamp"], utc=True).dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")
    d = d[["date", "open", "high", "low", "close", "volume", "trade_count"]].drop_duplicates("date").sort_values("date")

    manifest = {
        "symbol": "QQQ", "feed": "sip", "adjustment": "raw", "bar_stamp": "bar start, America/New_York",
        "fetched_utc": datetime.now(utc).isoformat(timespec="seconds"),
        "minute_rows_all_hours": raw_rows,
        "minute_rows_0930_1559": len(m), "minute_first": m.date.iloc[0], "minute_last": m.date.iloc[-1],
        "daily_rows": len(d), "daily_first": d.date.iloc[0], "daily_last": d.date.iloc[-1],
        "sha256": {"qqq_1min_rth.csv.gz": save(m, "qqq_1min_rth.csv.gz"), "qqq_daily.csv.gz": save(d, "qqq_daily.csv.gz")},
    }
    (DATA / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
