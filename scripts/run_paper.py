"""Daily IBS run against the Alpaca PAPER account. Not scheduled. Sends nothing unless DESK_PAPER_ARMED=1.

Needs (names only, values come from 1Password through `op run`): DESK_ALPACA_PAPER_API_KEY,
DESK_ALPACA_PAPER_SECRET, SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY (pause switch), DESK_PAPER_BOOK_USD
(the dollars the rule sizes against), and caps.json. Missing any of them = no buys or no run, never a guess.
Every run that reaches the broker appends to var/paper_run_log.jsonl: the planned orders BEFORE anything is sent
(if that line cannot be written, nothing is sent), then the result. The database run row is not wired yet.
Exit 0 = ok or nothing to do, 2 = failed or something to look at.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from desk import caps as caps_mod  # noqa: E402
from desk import credentials, paper_run  # noqa: E402

_spec = importlib.util.spec_from_file_location("desk_dry_run_for_paper", ROOT / "scripts/dry_run.py")
dr = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = dr
_spec.loader.exec_module(dr)


def main() -> int:
    from alpaca.trading.client import TradingClient  # noqa: PLC0415
    from alpaca.trading.enums import QueryOrderStatus  # noqa: PLC0415
    from alpaca.trading.requests import GetOrdersRequest  # noqa: PLC0415

    armed = os.environ.get("DESK_PAPER_ARMED") == "1"
    try:
        key, secret = credentials.load_paper_credentials()
    except RuntimeError as exc:
        print(f"NO RUN: {exc}")
        return 2
    try:
        book = float(os.environ.get("DESK_PAPER_BOOK_USD", "nan"))
    except ValueError:
        book = float("nan")  # buys are refused with the reason; exits still run
    try:
        caps, caps_error = caps_mod.load_caps(), ""
    except caps_mod.CapsViolation as exc:
        caps, caps_error = None, str(exc)
    now = datetime.now(dr.ET)
    trading = TradingClient(key, secret, paper=True)
    recent = GetOrdersRequest(status=QueryOrderStatus.ALL, symbols=sorted(dr.plan_mod.SYMBOLS), limit=500, after=now - timedelta(days=45))
    log = dr.VAR / "paper_run_log.jsonl"

    def write(row: dict) -> None:
        dr.VAR.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"at": datetime.now(dr.ET).isoformat(), "armed": armed, **row}) + "\n")

    out = paper_run.run(now, trading=trading, dr=dr, caps=caps, caps_error=caps_error, book_usd=book, armed=armed,
                        list_orders=lambda: trading.get_orders(filter=recent),
                        before_send=lambda intents: write({"planned": [asdict(i) for i in intents]}))
    line = f"{out.record.outcome}: {out.record.detail}"
    print(line)  # first, so a full disk below cannot hide what was sent
    for r in out.results:
        print(f"  {r.symbol} {r.side} {r.qty}: {r.status} {r.order_id or r.reason}")
    code = out.exit_code
    try:
        write({"run": out.record.as_row(), "loss_stop": out.loss_stop, "notes": out.notes,
               "intents": [asdict(i) for i in out.intents], "results": [asdict(r) for r in out.results]})
    except OSError as exc:
        print(f"LOG NOT WRITTEN ({type(exc).__name__}): the lines above are the only record of this run")
        code = 2
    dr.banner(line[:180])
    return code


if __name__ == "__main__":
    raise SystemExit(main())
