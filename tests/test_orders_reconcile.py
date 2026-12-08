from __future__ import annotations

from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

pytest.importorskip("alpaca")

from desk import caps as caps_mod  # noqa: E402
from desk import halt, ibs, orders, reconcile  # noqa: E402

DAY = date(2026, 12, 8)
CAPS = caps_mod.Caps(1000, 1500)


class _Trading:
    def __init__(self, number="PA1", raises=None, oid="abc"):
        self.number, self.raises, self.oid, self.sent = number, raises, oid, []

    def get_account(self):
        return SimpleNamespace(account_number=self.number)

    def submit_order(self, req):
        if self.raises:
            raise self.raises
        self.sent.append(req)
        return SimpleNamespace(id=self.oid)


@pytest.fixture(autouse=True)
def _open(monkeypatch):
    monkeypatch.setattr(halt, "assert_entries_allowed", lambda: None)
    monkeypatch.delenv("DESK_LIVE_UNLOCKED", raising=False)


def _go(t, **kw):
    a = dict(symbol="qqq", side="buy", qty=1, day=DAY, price=500.0, caps=CAPS)
    a.update(kw)
    return orders.submit_moc(t, **a)


def test_client_id_is_deterministic() -> None:
    assert orders.client_order_id(DAY, "qqq", "buy") == "desk-2026-12-08-QQQ-buy"


def test_buy_is_cls_with_client_id() -> None:
    t = _Trading()
    r = _go(t)
    assert r.status == "submitted" and r.order_id == "abc"
    req = t.sent[0]
    assert req.client_order_id == "desk-2026-12-08-QQQ-buy" and str(req.time_in_force).lower().endswith("cls")


def test_caps_refuse_entry_but_not_exit() -> None:
    assert _go(_Trading(), qty=3).status == "refused"  # $1500 > $1000 per order
    assert _go(_Trading(), side="sell", qty=50, price=500.0).status == "submitted"


def test_halt_blocks_entry_but_exit_goes_through(monkeypatch) -> None:
    def boom():
        raise halt.OperatorHaltActive("halted")
    monkeypatch.setattr(halt, "assert_entries_allowed", boom)
    assert _go(_Trading()).status == "refused"
    assert _go(_Trading(), side="sell").status == "submitted"


def test_live_account_refused_for_paper_desk() -> None:
    assert _go(_Trading(number="123456789")).status == "refused"


def test_live_needs_env_and_confirm(monkeypatch) -> None:
    with pytest.raises(orders.LiveLocked):
        _go(_Trading(number="123456789"), live=True, confirm=True)
    monkeypatch.setenv("DESK_LIVE_UNLOCKED", "1")
    with pytest.raises(orders.LiveLocked):
        _go(_Trading(number="123456789"), live=True, confirm=False)


def test_exception_is_unknown_not_failure() -> None:
    r = _go(_Trading(raises=TimeoutError("boom")))
    assert r.status == "unknown" and "reconcile" in r.reason


def test_duplicate_client_id_is_not_a_failure() -> None:
    r = _go(_Trading(raises=RuntimeError("client_order_id must be unique")))
    assert r.status == "duplicate"


def test_no_order_id_back_is_unknown() -> None:
    assert _go(_Trading(oid="")).status == "unknown"


def test_bad_side_and_qty_refused() -> None:
    assert _go(_Trading(), side="short").status == "refused"
    assert _go(_Trading(), qty=0).status == "refused"


def _o(cid, status="filled", qty=1, px=500.0, sym="QQQ", side="buy"):
    return SimpleNamespace(client_order_id=cid, status=status, filled_qty=qty, filled_avg_price=px, symbol=sym,
                           side=side, filled_at=datetime(2026, 12, 8, 21, 0, tzinfo=timezone.utc))


def test_fills_only_desk_prefix_and_filled() -> None:
    f = reconcile.fills_from_orders([_o("desk-a"), _o("ibs_swing-x"), _o("desk-b", qty=0)])
    assert len(f) == 1 and isinstance(f[0], ibs.Fill) and f[0].side == "buy"


def test_reconcile_orders_codes() -> None:
    exp = [{"client_order_id": "desk-1", "qty": 1}, {"client_order_id": "desk-2", "qty": 1},
           {"client_order_id": "desk-3", "qty": 2}, {"client_order_id": "desk-4", "qty": 1}]
    brk = [_o("desk-1"), _o("desk-3", qty=1), _o("desk-4", status="new"), _o("desk-9")]
    codes = {i.code for i in reconcile.reconcile_orders(exp, brk, after_close=True)}
    assert codes == {"missing_at_broker", "qty_differs", "still_pending", "unexpected_order"}
    assert reconcile.reconcile_orders(exp[:1], [_o("desk-1")], after_close=True) == []
    assert not [i for i in reconcile.reconcile_orders(exp[3:], [_o("desk-4", status="new")], after_close=False)]


def test_rejected_is_flagged() -> None:
    i = reconcile.reconcile_orders([{"client_order_id": "desk-1", "qty": 1}], [_o("desk-1", status="rejected")], after_close=False)
    assert i[0].code == "not_filled"


def test_reconcile_positions() -> None:
    led = [{"symbol": "QQQ", "qty": 3}, {"symbol": "SPY", "qty": 1}]
    brk = [{"symbol": "QQQ", "qty": 2}, {"symbol": "IWM", "qty": 1}]
    codes = sorted(i.code for i in reconcile.reconcile_positions(led, brk))
    assert codes == ["ghost_position", "qty_mismatch", "untracked_position"]
    assert reconcile.reconcile_positions(led, [{"symbol": "qqq", "qty": 3}, {"symbol": "spy", "qty": 1}]) == []


def test_fill_vs_close() -> None:
    fills = [ibs.Fill("QQQ", "buy", 1, 500.10, "t"), ibs.Fill("SPY", "buy", 1, 600.0, "t"), ibs.Fill("IWM", "buy", 1, 1.0, "t")]
    r = reconcile.fill_vs_close(fills, {"QQQ": 500.0, "SPY": 600.0})
    assert r["n"] == 2 and r["missing_close"] == 1 and r["within_limit"] is True
    assert reconcile.fill_vs_close([], {})["within_limit"] is False
