"""4:30 PM ET recap. DRY RUN by default: builds the text from data and prints it. Nothing is read from
or written to a broker or database here: inputs come from a JSON file (--input) or the built-in sample.

  python scripts/recap.py --sample             # sample data, prints the recap, can never be sent
  python scripts/recap.py --input day.json     # a real day exported by the reconcile job; prints it
  python scripts/recap.py --input day.json --send   # held: needs DESK_IMESSAGE_TO and a deliberate go-ahead; run on God
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from desk import ibs, ledger, notify  # noqa: E402

SAMPLE = {
    "day": "2026-12-08", "mode": "execute", "equity": 83000.0,
    "decisions": [{"symbol": "QQQM", "action": "buy", "qty": 3, "reason": "closed near the low (IBS 0.14 < 0.2)"},
                  {"symbol": "SPYM", "action": "none", "reason": "no signal (IBS 0.55)"}],
    "positions": [{"symbol": "QQQM", "qty": 3, "unrealized_pct": 0.0}],
    "closed_today": [],
}


def build(data: dict) -> str:
    # Only trades whose both legs carry desk order ids score; anything else is ignored, not guessed at.
    def ok(t: dict) -> bool:
        return ledger.is_desk_trade_id(t.get("entry_client_order_id")) and ledger.is_desk_trade_id(t.get("exit_client_order_id"))

    fields = set(ibs.ClosedTrade.__dataclass_fields__)
    mk = lambda t: ibs.ClosedTrade(**{k: v for k, v in t.items() if k in fields})  # noqa: E731
    closed = [mk(t) for t in data.get("closed_today", []) if ok(t)]
    all_trades = [mk(t) for t in data.get("all_trades", []) if ok(t)]
    bar = ibs.pass_bar(all_trades, **data.get("pass_bar_args", {})) if all_trades else {"n": 0}
    edge = ibs.edge_check(all_trades) if all_trades else {}
    return ibs.recap_text(day=data["day"], mode=data["mode"], decisions=data["decisions"],
                          positions=data["positions"], equity=data.get("equity"), closed_today=closed,
                          bar=bar, edge=edge)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--send", action="store_true")
    a = ap.parse_args()
    if bool(a.input) == a.sample:
        print("give exactly one of --input FILE or --sample", file=sys.stderr)
        return 2
    if a.send and a.sample:
        print("refusing to send sample data", file=sys.stderr)
        return 2
    data = json.loads(Path(a.input).read_text()) if a.input else SAMPLE
    try:
        text = build(data)
    except (KeyError, TypeError) as exc:
        print(f"bad input: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(text)
    res = notify.send_imessage(text, send=a.send)
    print(f"\n[{'dry run' if res.dry_run else 'live'}] {res.detail}", file=sys.stderr)
    return 0 if (res.dry_run or res.delivered) else 1


if __name__ == "__main__":
    raise SystemExit(main())
