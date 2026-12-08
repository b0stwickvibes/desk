"""4:30 PM ET recap. DRY RUN by default: builds the text from data and prints it. Nothing is read from
or written to a broker or database here: inputs come from a JSON file (--input) or the built-in sample.

  python scripts/recap.py                      # sample data, prints the recap, sends nothing
  python scripts/recap.py --input day.json     # real day exported by the reconcile job
  python scripts/recap.py --send               # held: needs DESK_IMESSAGE_TO and a deliberate go-ahead; run on God
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from desk import ibs, notify  # noqa: E402

SAMPLE = {
    "day": "2026-12-08", "mode": "execute", "equity": 83000.0,
    "decisions": [{"symbol": "QQQ", "action": "buy", "qty": 3, "reason": "closed near the low (IBS 0.14 < 0.2)"},
                  {"symbol": "SPY", "action": "none", "reason": "no signal (IBS 0.55)"}],
    "positions": [{"symbol": "QQQ", "qty": 3, "unrealized_pct": 0.0}],
    "closed_today": [],
}


def build(data: dict) -> str:
    closed = [ibs.ClosedTrade(**t) for t in data.get("closed_today", [])]
    all_trades = [ibs.ClosedTrade(**t) for t in data.get("all_trades", [])]
    bar = ibs.pass_bar(all_trades, **data.get("pass_bar_args", {})) if all_trades else {"n": 0}
    edge = ibs.edge_check(all_trades) if all_trades else {}
    return ibs.recap_text(day=data["day"], mode=data["mode"], decisions=data["decisions"],
                          positions=data["positions"], equity=data.get("equity"), closed_today=closed,
                          bar=bar, edge=edge)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input")
    ap.add_argument("--send", action="store_true")
    a = ap.parse_args()
    data = json.loads(Path(a.input).read_text()) if a.input else SAMPLE
    text = build(data)
    print(text)
    res = notify.send_imessage(text, send=a.send)
    print(f"\n[{'dry run' if res.dry_run else 'live'}] {res.detail}", file=sys.stderr)
    return 0 if (res.dry_run or res.delivered) else 1


if __name__ == "__main__":
    raise SystemExit(main())
