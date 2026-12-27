from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("alpaca")

from desk import caps as caps_mod  # noqa: E402
from desk import halt, paper_run, safety  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ET = paper_run.ET
NOW = datetime(2026, 12, 8, 15, 45, tzinfo=ET)
CAPS = caps_mod.Caps(12_000, 12_000)
DIP, FLAT, STRONG = (612.0, 600.0, 601.5), (690.0, 684.0, 687.0), (620.0, 605.0, 619.0)

_spec = importlib.util.spec_from_file_location("desk_dry_run_p", ROOT / "scripts/dry_run.py")
dr = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = dr
_spec.loader.exec_module(dr)


class _Trading:
    def __init__(self, equity=82_000.0, last=82_000.0, number="PA1", positions=(), orders=()):
        self.acct = SimpleNamespace(account_number=number, equity=equity, last_equity=last)
        self.positions, self.orders, self.sent = list(positions), list(orders), []

    def get_account(self):
        return self.acct

    def get_all_positions(self):
        return self.positions

    def submit_order(self, req):
        self.sent.append(req)
        return SimpleNamespace(id=f"o{len(self.sent)}")


def _pos(sym, qty, px):
    return SimpleNamespace(symbol=sym, qty=str(qty), market_value=str(qty * px))


def _order(sym, day, side="buy", filled=16):
    return SimpleNamespace(client_order_id=f"desk-{day}-{sym}-{side}", filled_qty=str(filled))


_buy = _order


def _quotes(now, qqq, spy):
    bars = {"QQQM": qqq, "SPYM": spy, "QQQ": qqq, "SPY": spy}
    return lambda s: {**dict(zip(("high", "low", "close"), bars[s])), "asof": now - timedelta(seconds=20)}


@pytest.fixture(autouse=True)
def _open(monkeypatch):
    monkeypatch.setattr(halt, "assert_entries_allowed", lambda: None)
    monkeypatch.delenv("DESK_LIVE_UNLOCKED", raising=False)


def _go(t, *, now=NOW, quotes=None, armed=True, caps=CAPS, book=10_000.0, took=3, **kw):
    return paper_run.run(now, trading=t, dr=dr, caps=caps, book_usd=book, armed=armed, list_orders=lambda: t.orders,
                         fetch=quotes or _quotes(now, DIP, FLAT), clock=lambda: now.astimezone(timezone.utc) + timedelta(seconds=took), **kw)


def _sent(t):
    return [(q.symbol, str(q.side).lower().split(".")[-1], int(q.qty)) for q in t.sent]


HELD_QQQ = dict(positions=[_pos("QQQM", 16, 619.0)], orders=[_buy("QQQM", "2026-12-07")])


def test_not_armed_sends_nothing_but_says_what_it_would() -> None:
    t = _Trading()
    r = _go(t, armed=False)
    assert not t.sent and not r.results and r.exit_code == 0
    assert [(i.symbol, i.side, i.qty, i.status) for i in r.intents] == [("QQQM", "buy", 16, "would_send")]
    assert r.record.detail.startswith("DRY RUN ") and r.record.run_key == "submit-2026-12-08"


def test_armed_buy_is_a_closing_order_sized_on_the_book_not_the_account() -> None:
    t = _Trading(equity=82_000.0)
    r = _go(t)
    req = t.sent[0]
    assert _sent(t) == [("QQQM", "buy", 16)] and req.client_order_id == "desk-2026-12-08-QQQM-buy"   # $10,000 / 601.5, not $82,000
    assert str(req.time_in_force).lower().endswith("cls") and r.record.outcome == "ok" and r.record.detail == "PAPER 1 sent"


@pytest.mark.parametrize("equity,blocked", [(81_800.0, True), (81_799.0, True), (81_801.0, False), (83_000.0, False), (None, True), (float("nan"), True)])
def test_daily_loss_limit_is_two_percent_of_the_book(equity, blocked) -> None:
    t = _Trading(equity=equity, last=82_000.0)                      # $200 down is exactly 2.00% of the $10,000 book
    r = _go(t)
    assert (len(t.sent) == 0) is blocked
    if blocked:
        assert r.record.outcome == "findings" and r.exit_code == 2 and "no new buys" in r.record.detail


def test_a_blocked_desk_says_so_even_with_no_buy_signal() -> None:
    r = _go(_Trading(equity=81_000.0), quotes=_quotes(NOW, FLAT, FLAT))
    assert r.record.outcome == "findings" and "daily loss 10.00% hit the 2.00% limit" in r.record.detail and r.loss_stop


@pytest.mark.parametrize("limit", [float("nan"), 0, -1, 500, "x"])
def test_a_nonsense_loss_limit_or_book_stops_buys(limit) -> None:
    t = _Trading()
    assert "outside 0-10%" in _go(t, loss_limit_pct=limit).record.detail and not t.sent
    for book in (float("nan"), 0.0, -5.0, 90_000.0):                # 90,000 is more than the account holds
        assert "paper book" in _go(t, book=book).record.detail and not t.sent


def test_nothing_that_stops_buys_can_stop_a_sale(monkeypatch) -> None:
    def unreadable():
        raise halt.OperatorHaltUnavailable("Operator halt read failed (HTTP 406); entries blocked")

    monkeypatch.setattr(halt, "assert_entries_allowed", unreadable)
    for kw in (dict(equity=70_000.0), dict(equity=None), dict()):
        t = _Trading(last=82_000.0, **{**HELD_QQQ, **kw})
        r = _go(t, quotes=_quotes(NOW, STRONG, DIP), caps=None, caps_error="caps file unreadable", book=float("nan"))
        assert _sent(t) == [("QQQM", "sell", 16)] and r.record.outcome == "findings"   # QQQM strong: sold. SPYM dip: buy refused


@pytest.mark.parametrize("spy", [
    lambda s: (_ for _ in ()).throw(OSError("timed out")),                                              # quote unreachable
    lambda s: {"high": 690.0, "low": 684.0, "close": 687.0, "asof": NOW - timedelta(hours=3)},          # stale
    lambda s: {"high": 690.0, "low": 684.0, "close": 700.0, "asof": NOW - timedelta(seconds=20)},       # close above the high
])
def test_one_symbols_bad_quote_does_not_trap_the_others_sale(spy) -> None:
    t = _Trading(**HELD_QQQ)
    good = _quotes(NOW, STRONG, FLAT)
    r = _go(t, quotes=lambda s: spy(s) if s in ("SPY", "SPYM") else good(s))
    assert _sent(t) == [("QQQM", "sell", 16)] and "SPYM left out" in r.record.detail and r.exit_code == 2


@pytest.mark.parametrize("positions,orders,word", [
    ([_pos("QQQM", 16, 600.0)], [], "holds 16 but the desk's open buy is 0"),                                  # the desk never bought it
    ([_pos("QQQM", 50, 600.0)], [_buy("QQQM", "2026-12-01"), _order("QQQM", "2026-12-03", "sell")], "open buy is 0"),  # desk sold; another bot holds 50
    ([_pos("QQQM", 116, 600.0)], [_buy("QQQM", "2026-12-07")], "holds 116 but the desk's open buy is 16"),
    ([_pos("QQQM", 43, 600.0)], [_buy("QQQM", "2026-12-07", filled=3)], "holds 43"),
    ([_pos("QQQM", 2.5, 600.0)], [_buy("QQQM", "2026-12-07")], "holds 2.5"),
    ([_pos("QQQM", -3, 600.0)], [_buy("QQQM", "2026-12-07")], "holds -3"),                                      # a short left by another bot
    ([], [_buy("QQQM", "2026-12-07")], "holds 0 but the desk's open buy is 16"),                               # someone else closed the desk's shares
])
def test_a_position_that_is_not_exactly_the_desks_is_never_touched(positions, orders, word) -> None:
    t = _Trading(positions=positions, orders=orders)
    r = _go(t, quotes=_quotes(NOW, STRONG, DIP))                    # QQQM would be sold if it were the desk's; SPYM dip is bought
    # shares the run cannot account for stop every buy; a symbol with nothing in the account carries no exposure
    assert _sent(t) == ([] if positions else [("SPYM", "buy", 16)]) and word in r.record.detail and r.record.outcome == "findings"
    assert bool(positions) is ("left out of this run" in r.record.detail)


def test_a_held_symbol_with_a_bad_quote_stops_buys_in_the_other() -> None:
    def quotes(s):
        if s == "QQQM":
            raise OSError("timed out")
        return _quotes(NOW, FLAT, DIP)(s)

    t = _Trading(**HELD_QQQ)                                        # $9,900 of QQQM held; SPYM dips; QQQM cannot be priced
    r = _go(t, quotes=quotes)
    assert not t.sent and "QQQM shares are in the account but left out" in r.record.detail and r.exit_code == 2


@pytest.mark.parametrize("qty", [None, "", "abc", "nan"])
def test_a_blank_or_unreadable_share_count_is_never_read_as_nothing_held(qty) -> None:
    t = _Trading(positions=[SimpleNamespace(symbol="QQQM", qty=qty, market_value="0")])
    r = _go(t, quotes=_quotes(NOW, DIP, DIP))
    assert not t.sent and "QQQM shares are in the account but left out" in r.record.detail and r.exit_code == 2


def test_a_broker_number_that_is_not_a_number_does_not_crash_the_run() -> None:
    t = _Trading(positions=HELD_QQQ["positions"], orders=[*HELD_QQQ["orders"], SimpleNamespace(client_order_id="desk-2026-12-01-SPYM-buy", filled_qty="nan")])
    assert _go(t, quotes=_quotes(NOW, STRONG, FLAT)).record.outcome == "ok" and _sent(t) == [("QQQM", "sell", 16)]


def test_another_bots_position_in_one_symbol_does_not_block_the_desks_sale_in_the_other() -> None:
    t = _Trading(positions=[_pos("QQQM", 16, 619.0), _pos("SPYM", -3, 687.0), _pos("NVDA", 5, 140.0)], orders=[_buy("QQQM", "2026-12-07")])
    r = _go(t, quotes=_quotes(NOW, STRONG, DIP))
    assert _sent(t) == [("QQQM", "sell", 16)] and "SPYM left out" in r.record.detail


def test_no_buy_goes_out_after_a_sale_that_was_not_confirmed() -> None:
    class SellFails(_Trading):
        def submit_order(self, req):
            if str(req.side).lower().endswith("sell"):
                raise OSError("network down")
            return super().submit_order(req)

    t = SellFails(**HELD_QQQ)
    r = _go(t, quotes=_quotes(NOW, STRONG, DIP))
    assert not t.sent and [(x.symbol, x.side, x.status) for x in r.results] == [("QQQM", "sell", "unknown"), ("SPYM", "buy", "refused")]
    assert "a sale was not confirmed" in r.record.detail and r.exit_code == 2


def test_a_second_run_the_same_day_sends_no_second_buy() -> None:
    t = _Trading(orders=[_order("QQQM", "2026-12-08", "buy", filled=0)])          # this morning's run already sent a QQQM buy; not filled yet
    r = _go(t, quotes=_quotes(NOW, FLAT, DIP))                                    # now SPYM dips
    assert not t.sent and "already sent orders today (QQQM buy)" in r.record.detail and r.exit_code == 2


def test_a_second_run_can_still_resend_a_sale() -> None:
    t = _Trading(positions=HELD_QQQ["positions"], orders=[*HELD_QQQ["orders"], _order("QQQM", "2026-12-08", "sell", filled=0)])
    assert _sent(t) == [] and _go(t, quotes=_quotes(NOW, STRONG, FLAT)).results[0].side == "sell" and _sent(t) == [("QQQM", "sell", 16)]


def test_a_broker_rejection_is_named_as_one_not_as_an_outage() -> None:
    class Rejects(_Trading):
        def submit_order(self, req):
            e = OSError("insufficient buying power")
            e.status_code = 403
            raise e

    class Down(_Trading):
        def submit_order(self, req):
            raise OSError("network down")

    r = _go(Rejects())
    assert "QQQM buy refused: broker rejected (403): insufficient buying power" in r.record.detail and r.exit_code == 2
    r = _go(Down())
    assert "QQQM buy unknown" in r.record.detail and "0 sent" in r.record.detail and r.exit_code == 2


@pytest.mark.parametrize("make,word", [
    (lambda: _Trading(number="123456"), "mismatch"),                # a live account behind a paper key
    (lambda: _Trading(number=""), "unreadable"),
])
def test_an_account_that_is_not_provably_paper_sends_nothing(make, word) -> None:
    t = make()
    r = _go(t, quotes=_quotes(NOW, DIP, DIP))
    assert not t.sent and r.record.outcome == "failed" and word in r.record.detail and r.exit_code == 2


def test_stale_prices_holiday_slow_run_and_an_unwritable_log_send_nothing() -> None:
    t = _Trading(positions=[_pos("NVDA", 5, 140.0)])                # not the desk's symbol: ignored, never sold
    stale = lambda s: {"high": 612.0, "low": 600.0, "close": 601.5, "asof": NOW - timedelta(hours=3)}  # noqa: E731
    assert _go(t, quotes=stale).record.outcome == "failed"
    r = _go(t, now=datetime(2026, 12, 25, 15, 45, tzinfo=ET))
    assert r.record.outcome == "skipped" and r.exit_code == 0
    assert "more than 120s" in _go(t, took=200).record.detail

    def full(intents):
        raise OSError("disk full")

    r = _go(t, before_send=full)
    assert r.record.outcome == "failed" and "disk full" in r.record.detail and not t.sent
    planned: list = []
    assert _go(t, before_send=planned.append).record.outcome == "ok" and _sent(t) == [("QQQM", "buy", 16)] and planned[0][0].status == "would_send"


def test_desk_holdings_reads_only_filled_desk_orders() -> None:
    o = [_buy("QQQM", "2026-12-01"), _buy("QQQM", "2026-12-04", filled=12), _buy("SPYM", "2026-12-03", filled=0),
         _order("SPYM", "2026-11-20"), _order("SPYM", "2026-11-24", "sell"), SimpleNamespace(client_order_id="hand-typed", filled_qty="9"),
         _order("QQQM", "2026-12-02", "sell")]
    assert paper_run.desk_holdings(o) == {"QQQM": ("2026-12-04", 12)}


def test_check_daily_loss_at_the_boundary_and_with_bad_input() -> None:
    for cents in range(0, 20_000, 7):                               # every prior value: exactly 2% down must stop, a cent less must not
        p = 10_000 + cents / 100
        with pytest.raises(safety.SafetyHalt):
            safety.check_daily_loss(round(p * 0.98, 2) - 0.01, p)
        safety.check_daily_loss(round(p * 0.98, 2) + 0.02, p)
    safety.check_daily_loss(105.0, 100.0)
    safety.check_daily_loss(81_801.0, 82_000.0, base=10_000.0)
    for e, p, kw in [(0.0, 100.0, {}), (100.0, 0.0, {}), (None, 100.0, {}), ("x", 100.0, {}), (float("inf"), 100.0, {}),
                     (81_800.0, 82_000.0, {"base": 10_000.0}), (99.0, 100.0, {"base": 0.0}), (99.0, 100.0, {"limit_pct": 50})]:
        with pytest.raises(safety.SafetyHalt):
            safety.check_daily_loss(e, p, **kw)


def test_the_order_is_sized_at_the_traded_funds_price_and_its_stale_quote_sits_the_pair_out() -> None:
    day = {"QQQ": DIP, "QQQM": (252.0, 250.5, 251.9), "SPY": FLAT, "SPYM": (81.0, 80.0, 80.1)}

    def quotes(age):
        return lambda s: {**dict(zip(("high", "low", "close"), day[s])), "asof": NOW - (age if s == "QQQM" else timedelta(seconds=20))}

    t = _Trading()
    _go(t, quotes=quotes(timedelta(seconds=20)))
    assert _sent(t) == [("QQQM", "buy", 39)]   # $10,000 book // 251.9, on QQQ's weak day
    t = _Trading()
    r = _go(t, quotes=quotes(timedelta(hours=3)))
    assert not t.sent and "QQQM left out" in r.record.detail


@pytest.mark.parametrize("bad", [{"high": 252.0, "low": 250.5, "close": 1.5}, {"close": 0.0}, {"close": float("nan")},
                                 {"asof": NOW + timedelta(hours=3)}])
def test_a_bad_quote_for_the_traded_fund_alone_sends_nothing_for_it(bad) -> None:
    good = _quotes(NOW, DIP, FLAT)
    t = _Trading()
    r = _go(t, quotes=lambda s: {**good(s), **bad} if s == "QQQM" else good(s))
    assert not t.sent and "QQQM left out" in r.record.detail   # was: buy 6,666 shares at a $1.50 misprint


def test_held_shares_with_an_unreadable_signal_quote_block_buys_elsewhere() -> None:
    good = _quotes(NOW, FLAT, DIP)
    t = _Trading(**HELD_QQQ)
    r = _go(t, quotes=lambda s: (_ for _ in ()).throw(OSError("timed out")) if s == "QQQ" else good(s))
    assert not t.sent and "QQQM left out" in r.record.detail and "no new buys" in r.record.detail
