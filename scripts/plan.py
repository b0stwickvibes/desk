"""15:45 ET plan. DRY RUN ONLY: turns today's partial bars and the ledger's positions into the orders the executor
WOULD send, prints them, and stops. It imports no broker, database or order code and cannot place anything.

  python scripts/plan.py --sample
  python scripts/plan.py --input day.json     # {"day","equity","bars":{SYM:{high,low,close}},"positions":[{symbol,qty,entry_day}],"holidays":[...]}
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from desk import ibs  # noqa: E402

SAMPLE = {"day": "2026-12-08", "equity": 83000.0, "holidays": [],
          "bars": {"QQQ": {"high": 612.0, "low": 600.0, "close": 601.5}, "SPY": {"high": 690.0, "low": 684.0, "close": 688.0}},
          "positions": [{"symbol": "SPY", "qty": 40, "entry_day": "2026-12-03"}]}


def plan(data: dict) -> list[ibs.Decision]:
    day = date.fromisoformat(data["day"])
    hold = {str(p["symbol"]).upper(): p for p in data.get("positions", [])}
    decisions = []
    for sym in ("QQQ", "SPY"):
        p = hold.get(sym)
        qty = float(p["qty"]) if p else 0.0
        held_days = None
        if p:
            held_days = ibs.trading_days_held(date.fromisoformat(p["entry_day"]), day, {date.fromisoformat(h) for h in data.get("holidays", [])})
        d = ibs.decide(sym, data["bars"].get(sym), held_qty=qty, days_held=held_days)
        if d.action == "sell":
            d.qty = int(qty)  # exits the whole position
        decisions.append(d)
    value = {s: float(p["qty"]) * float(data["bars"].get(s, {}).get("close") or 0) for s, p in hold.items()}
    return ibs.size_buys(decisions, equity=float(data["equity"]), held_value=value)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--sample", action="store_true")
    g.add_argument("--input")
    a = ap.parse_args()
    data = SAMPLE if a.sample else json.loads(Path(a.input).read_text(encoding="utf-8"))
    print(f"PLAN for {data['day']} (dry run, nothing sent{', SAMPLE DATA' if a.sample else ''})")
    for d in plan(data):
        order = f"  -> would send MOC {d.action} {d.qty} {d.symbol} as desk-{data['day']}-{d.symbol}-{d.action}" if d.action in ("buy", "sell") and d.qty else ""
        print(f"{d.symbol}: {d.action} - {d.reason}{order}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
