from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from desk import caps as caps_mod
from desk import executor, halt
from desk.ibs import Decision

DAY = date(2026, 12, 8)
CAPS = caps_mod.Caps(50000.0, 90000.0)


def ok_halt() -> None: return None


def blocked() -> None: raise halt.OperatorHaltUnavailable("unreadable; entries blocked")


def buy(sym="QQQM", qty=10, px=600.0): return Decision(sym, "buy", "x", 0.1, px, None, qty)


def sell(sym="SPYM", qty=40): return Decision(sym, "sell", "x", 0.9, 688.0, 3, qty)


def run(decs, held=None, caps=CAPS, h=ok_halt, pos=None):
    return executor.run_dry(decs, DAY, held=held or {}, position_usd=pos or {}, caps=caps, entries_allowed=h)


def test_buy_would_send_with_client_id() -> None:
    [i] = run([buy()])
    assert i.status == "would_send" and i.client_order_id == "desk-2026-12-08-QQQM-buy"


def test_exits_first_and_not_blocked_by_halt_or_caps() -> None:
    r = run([buy(), sell()], held={"SPYM": 40}, caps=None, h=blocked)
    assert [i.side for i in r] == ["sell", "buy"]
    assert r[0].status == "would_send" and r[1].status == "refused"


@pytest.mark.parametrize("d,held", [(sell(qty=41), {"SPYM": 40}), (sell(), {}), (buy(qty=0), {}), (buy(qty=1.5), {}),
                                     (buy(px=float("nan")), {}), (buy(px=-1), {}), (buy("AAPL"), {}), (buy(), {"QQQM": 5})])
def test_refusals(d, held) -> None:
    assert run([d], held=held)[0].status == "refused"


def test_caps_and_halt_refuse_buys() -> None:
    assert run([buy(qty=100)])[0].status == "refused"            # $60k > $50k order cap
    assert run([buy()], h=blocked)[0].status == "refused"
    assert run([buy()], caps=None)[0].status == "refused"


def test_duplicate_decision_refused() -> None:
    r = run([buy(), buy()])
    assert [i.status for i in r] == ["would_send", "refused"]


def test_outcome_and_record() -> None:
    now = datetime(2026, 12, 8, 20, 45, tzinfo=timezone.utc)
    decs = [buy(), buy("SPYM", qty=0)]
    r = run(decs)
    assert executor.outcome(r, decs)[0] == "findings"
    rec = executor.record(DAY, now, r, decs, now=now)
    assert rec.run_key == "submit-2026-12-08" and rec.detail.startswith("DRY RUN")
    assert executor.outcome([], [Decision("QQQM", "none", "x", 0.5)])[0] == "skipped"


def test_no_broker_imports() -> None:
    src = open(executor.__file__).read()
    assert "import alpaca" not in src and "submit_moc" not in src.replace("submit_moc applies", "")


def test_review_fixes() -> None:
    assert run([Decision("QQQM", "sell", "x", 0.9, None, 3, 5)], held={"QQQM": 5})[0].status == "refused"   # price required
    assert run([sell()], held={"SPYM": 40.0})[0].status == "refused"                                       # float held
    assert run([Decision("QQQM", "BUY", "x", 0.1, 600.0, None, 5)])[0].status == "refused"                 # unknown action not dropped
    r = run([buy(qty=0), buy()])
    assert [i.status for i in r] == ["refused", "would_send"]                                             # refused one doesn't poison
    assert run([buy()], held={"QQQM": -5})[0].status == "refused"
    assert run([buy()], pos={"QQQM": "x"})[0].status == "refused"                                          # TypeError -> refusal


def test_first_decision_owns_client_id_and_naive_clock_fails_row() -> None:
    r = run([buy(qty=5000), buy(qty=1)])
    assert [i.status for i in r] == ["refused", "refused"]
    naive = datetime(2026, 12, 8, 20, 45)
    assert executor.record(DAY, naive, [], [], now=naive).outcome == "failed"
