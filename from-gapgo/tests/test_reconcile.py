"""Reconcile P&L math + idempotency locks — the 6/18 recording-loop fix.

The book is flat at EOD, so net signed cashflow per (symbol, day) == realized
P&L. These lock that math against the real 6/18 CAMT trade (−$883.52) and the
idempotent-skip behavior so reruns don't double-write postmortems.
"""
from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

import core.reconcile as rec


def _ord(symbol: str, side: str, qty: float, price: float,
         *, when: str = "2026-06-18T15:36:00+00:00") -> SimpleNamespace:
    dt = datetime.fromisoformat(when)
    return SimpleNamespace(
        id=f"{symbol}-{side}-{qty}", symbol=symbol, side=side,
        filled_qty=qty, filled_avg_price=price, filled_at=dt, submitted_at=dt,
        status="OrderStatus.FILLED",
    )


def test_realized_long_round_trip() -> None:
    agg = rec._realized_by_symbol_day([_ord("AAA", "buy", 10, 100.0), _ord("AAA", "sell", 10, 105.0)])
    r = agg[("AAA", "2026-06-18")]
    assert r["sell_cash"] - r["buy_cash"] == 50.0  # 10 * (105 - 100)
    assert r["first_side"] == "buy"


def test_realized_camt_loss_matches_broker() -> None:
    # The real 6/18 trade: long 502 @ 192.99 → 191.23 = −$883.52
    agg = rec._realized_by_symbol_day([_ord("CAMT", "buy", 502, 192.99), _ord("CAMT", "sell", 502, 191.23)])
    r = agg[("CAMT", "2026-06-18")]
    assert round(r["sell_cash"] - r["buy_cash"], 2) == -883.52


def test_reconcile_trades_rollup_and_postmortem(monkeypatch) -> None:
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    captured: list[dict] = []
    monkeypatch.setattr(sink, "_supa_get", lambda *a, **k: [])           # nothing recorded yet
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: captured.append(row))

    by_date = rec.reconcile_trades(
        [_ord("CAMT", "buy", 502, 192.99), _ord("CAMT", "sell", 502, 191.23)], "paper")

    assert by_date["2026-06-18"]["trades"] == 1
    assert by_date["2026-06-18"]["losses"] == 1
    assert round(by_date["2026-06-18"]["net_pnl"], 2) == -883.52
    assert len(captured) == 1
    pm = captured[0]
    assert pm["ticker"] == "CAMT" and pm["side"] == "long" and pm["outcome"] == "loss"
    assert pm["shares"] == 502


def test_reconcile_trades_idempotent_skip(monkeypatch) -> None:
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    captured: list[dict] = []
    monkeypatch.setattr(sink, "_supa_get", lambda *a, **k: [{"id": "exists"}])  # already recorded
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: captured.append(row))

    by_date = rec.reconcile_trades(
        [_ord("CAMT", "buy", 502, 192.99), _ord("CAMT", "sell", 502, 191.23)], "paper")

    assert by_date["2026-06-18"]["trades"] == 1  # rollup still counts the day
    assert captured == []                        # but NO duplicate postmortem


def test_short_round_trip_side_detection() -> None:
    # Sell-first (short) then buy-to-cover lower = profit, side 'short'.
    agg = rec._realized_by_symbol_day([_ord("ZZZ", "sell", 5, 100.0), _ord("ZZZ", "buy", 5, 90.0)])
    r = agg[("ZZZ", "2026-06-18")]
    assert r["first_side"] == "sell"
    assert r["sell_cash"] - r["buy_cash"] == 50.0  # 5*100 − 5*90


# ── real fill clock + side-correct labels (the 09:30→16:00 placeholder fix) ──

def test_rth_open_placeholder_detection_tz_robust() -> None:
    # The literal we write, and the UTC-normalized form PostgREST reads back, and
    # the winter (EST) encoding — all three are the placeholder.
    assert rec._is_rth_open_placeholder("2026-06-18T09:30:00-04:00")   # as written (EDT)
    assert rec._is_rth_open_placeholder("2026-06-18T13:30:00+00:00")   # read-back (EDT→UTC)
    assert rec._is_rth_open_placeholder("2026-01-15T14:30:00+00:00")   # winter (EST→UTC)
    # A real fill (non-:30:00 wall clock, sub-second) is NOT a placeholder.
    assert not rec._is_rth_open_placeholder("2026-06-18T14:05:08.127174+00:00")
    assert not rec._is_rth_open_placeholder(None)
    assert not rec._is_rth_open_placeholder("garbage")

def test_realized_captures_first_and_last_fill_ts() -> None:
    agg = rec._realized_by_symbol_day([
        _ord("AAA", "buy", 10, 100.0, when="2026-06-18T14:05:00+00:00"),   # 10:05 ET open
        _ord("AAA", "sell", 10, 105.0, when="2026-06-18T17:20:00+00:00"),  # 13:20 ET close
    ])
    r = agg[("AAA", "2026-06-18")]
    assert r["first_ts"] == "2026-06-18T14:05:00+00:00"
    assert r["last_ts"] == "2026-06-18T17:20:00+00:00"


def _capture_postmortems(monkeypatch) -> list[dict]:
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    captured: list[dict] = []
    monkeypatch.setattr(sink, "_supa_get", lambda *a, **k: [])
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: captured.append(row))
    return captured


def test_postmortem_stamps_real_times_not_placeholder(monkeypatch) -> None:
    captured = _capture_postmortems(monkeypatch)
    rec.reconcile_trades([
        _ord("LNG", "buy", 10, 100.0, when="2026-06-18T14:05:00+00:00"),
        _ord("LNG", "sell", 10, 105.0, when="2026-06-18T17:20:00+00:00"),
    ], "paper")
    pm = captured[0]
    assert pm["entry_time"].startswith("2026-06-18T14:05")   # real open, not 09:30
    assert pm["exit_time"].startswith("2026-06-18T17:20")     # real close, not 16:00
    assert "T09:30:00" not in pm["entry_time"]


def test_postmortem_short_labels_entry_exit_by_side(monkeypatch) -> None:
    # Short: OPEN is the sell (100), CLOSE is the cover buy (90). Entry must read
    # the open price, not the buy-avg (the pre-fix bug swapped them on shorts).
    captured = _capture_postmortems(monkeypatch)
    rec.reconcile_trades([
        _ord("SHT", "sell", 5, 100.0, when="2026-06-18T14:00:00+00:00"),
        _ord("SHT", "buy", 5, 90.0, when="2026-06-18T15:00:00+00:00"),
    ], "paper")
    pm = captured[0]
    assert pm["side"] == "short"
    assert pm["entry_price"] == 100.0   # the short (open), NOT the 90 cover
    assert pm["exit_price"] == 90.0     # the cover (close)
    assert pm["net_pnl"] == 50.0        # unchanged — labels only


def test_reconcile_self_heals_placeholder_row(monkeypatch) -> None:
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    patched: list[tuple] = []
    inserted: list[dict] = []

    def _get(table: str, query: str = ""):
        # Postmortems: pre-fix placeholder. Agent decisions: none.
        if table == "trading_postmortems":
            # PostgREST returns timestamptz UTC-normalized: 09:30 ET → 13:30+00 (EDT).
            return [{"id": 42, "entry_time": "2026-06-18T13:30:00+00:00",
                     "setup_type": "reconciled", "notes": "reconciled from broker fills"}]
        return []

    monkeypatch.setattr(sink, "_supa_get", _get)
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: inserted.append(row))
    monkeypatch.setattr(sw, "_patch", lambda t, m, p, **k: patched.append((t, m, p)))

    rec.reconcile_trades([
        _ord("HEAL", "sell", 5, 100.0, when="2026-06-18T14:00:00+00:00"),
        _ord("HEAL", "buy", 5, 90.0, when="2026-06-18T15:00:00+00:00"),
    ], "paper")

    assert inserted == []                       # existing row → no duplicate insert
    assert len(patched) == 1                    # healed in place
    table, match, payload = patched[0]
    assert table == "trading_postmortems" and match == {"id": 42}
    assert payload["entry_time"].startswith("2026-06-18T14:00")  # real time patched in
    assert payload["side"] == "short" and payload["entry_price"] == 100.0


def test_resolve_setup_type_from_setup_analyst() -> None:
    def _get(table: str, query: str = ""):
        assert table == "trading_agent_decisions"
        assert "setup_analyst" in query
        return [{"data": {"setup": "rsi_reversion", "ticker": "SMCI", "side": "short"}}]

    assert rec.resolve_setup_type("SMCI", "2026-07-08", supa_get=_get) == "rsi_reversion"


def test_resolve_setup_type_fallback_reconciled() -> None:
    assert rec.resolve_setup_type("ZZZ", "2026-07-08", supa_get=lambda *a, **k: []) == "reconciled"
    assert rec.resolve_setup_type("ZZZ", "2026-07-08", supa_get=lambda *a, **k: 1 / 0) == "reconciled"


def test_reconcile_attributes_setup_from_pit(monkeypatch) -> None:
    """New postmortems must carry the detector name, not blank 'reconciled'."""
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    captured: list[dict] = []

    def _get(table: str, query: str = ""):
        if table == "trading_agent_decisions" and "SMCI" in query:
            return [{"data": {"setup": "rsi_reversion", "side": "short"}}]
        return []  # no existing postmortem

    monkeypatch.setattr(sink, "_supa_get", _get)
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: captured.append(row))

    rec.reconcile_trades([
        _ord("SMCI", "sell", 15, 35.45, when="2026-07-08T14:00:00+00:00"),
        _ord("SMCI", "buy", 15, 36.48, when="2026-07-08T15:00:00+00:00"),
    ], "paper")

    assert len(captured) == 1
    assert captured[0]["setup_type"] == "rsi_reversion"
    assert "rsi_reversion" in captured[0]["notes"]


def test_reconcile_self_heals_reconciled_setup_type(monkeypatch) -> None:
    """Existing setup_type='reconciled' rows get attributed once Pit data exists."""
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    patched: list[tuple] = []

    def _get(table: str, query: str = ""):
        if table == "trading_postmortems":
            return [{
                "id": 99,
                "entry_time": "2026-07-08T14:00:00+00:00",  # real clock — not placeholder
                "setup_type": "reconciled",
                "notes": "reconciled from broker fills",
            }]
        if table == "trading_agent_decisions":
            return [{"data": {"setup": "orb"}}]
        return []

    monkeypatch.setattr(sink, "_supa_get", _get)
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: None)
    monkeypatch.setattr(sw, "_patch", lambda t, m, p, **k: patched.append((t, m, p)))

    rec.reconcile_trades([
        _ord("AVGO", "buy", 2, 385.0, when="2026-07-08T14:00:00+00:00"),
        _ord("AVGO", "sell", 2, 386.7, when="2026-07-08T15:00:00+00:00"),
    ], "paper")

    assert len(patched) == 1
    _, match, payload = patched[0]
    assert match == {"id": 99}
    assert payload["setup_type"] == "orb"
    assert "entry_time" not in payload  # times already real — only setup heal


# ── entry-time-anchored attribution (audit 2026-07-09: 5 of 23 live trades were
# credited to the WRONG detector because the lookup took the newest approval of
# the day — rsi_reversion approvals at 12:30 stole every morning ORB fill) ────


def _two_setup_day_get(table: str, query: str = ""):
    """Fake PostgREST: ORB approved 14:00Z, rsi_reversion approved 16:30Z.

    Honors the ts=lte anchor the way PostgREST would: with the anchor only the
    ORB row qualifies; without it, newest-first returns rsi_reversion first.
    """
    if table != "trading_agent_decisions":
        return []
    orb = {
        "ts": "2026-07-09T14:00:09+00:00",
        "data": {"setup": "orb", "stop": 12.71, "target": 15.20,
                 "conviction": "B", "entry": 13.34},
    }
    rsi = {
        "ts": "2026-07-09T16:30:07+00:00",
        "data": {"setup": "rsi_reversion", "stop": 13.05, "target": 14.67,
                 "conviction": "B", "entry": 13.46},
    }
    if "setup_analyst" not in query:
        return []
    if "ts=lte." in query:
        cutoff = query.split("ts=lte.")[1].split("&")[0]
        return [r for r in (rsi, orb) if r["ts"] <= cutoff]
    return [rsi, orb]  # order=ts.desc


def test_resolve_origin_prefers_entry_time_anchor() -> None:
    origin = rec.resolve_trade_origin(
        "MARA", "2026-07-09",
        entry_time="2026-07-09T14:00:13+00:00",
        supa_get=_two_setup_day_get,
    )
    assert origin["setup_type"] == "orb"          # the approval that fired the fill
    assert origin["anchored"] is True
    assert origin["stop_price"] == 12.71
    assert origin["target_price"] == 15.20
    assert origin["conviction"] == "B"


def test_resolve_origin_unanchored_falls_back_newest() -> None:
    # Legacy rows with no usable entry time keep the old newest-approval behavior.
    origin = rec.resolve_trade_origin(
        "MARA", "2026-07-09", entry_time=None, supa_get=_two_setup_day_get,
    )
    assert origin["setup_type"] == "rsi_reversion"
    assert origin["anchored"] is False


def test_resolve_origin_placeholder_entry_time_not_anchored() -> None:
    # The 09:30-ET placeholder must not anchor (it predates every approval).
    origin = rec.resolve_trade_origin(
        "MARA", "2026-07-09",
        entry_time="2026-07-09T13:30:00+00:00",
        supa_get=_two_setup_day_get,
    )
    assert origin["setup_type"] == "rsi_reversion"
    assert origin["anchored"] is False


def test_reconcile_heals_misattributed_row(monkeypatch) -> None:
    """A system-authored row credited to the wrong detector gets re-pointed
    when the entry-time anchor disagrees; operator-authored notes are left alone."""
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    patched: list[tuple] = []

    def _get(table: str, query: str = ""):
        if table == "trading_postmortems":
            return [{
                "id": 7,
                "entry_time": "2026-07-09T14:00:13+00:00",
                "setup_type": "rsi_reversion",  # the old newest-approval mistake
                "notes": "reconciled from broker fills; setup attributed from "
                         "Pit decision (rsi_reversion)",
                "stop_price": 0,
                "conviction": "C",
            }]
        return _two_setup_day_get(table, query)

    monkeypatch.setattr(sink, "_supa_get", _get)
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: None)
    monkeypatch.setattr(sw, "_patch", lambda t, m, p, **k: patched.append((t, m, p)))

    rec.reconcile_trades([
        _ord("MARA", "buy", 27, 13.3407, when="2026-07-09T14:00:13+00:00"),
        _ord("MARA", "sell", 27, 13.27, when="2026-07-09T19:50:05+00:00"),
    ], "paper")

    assert len(patched) == 1
    _, match, payload = patched[0]
    assert match == {"id": 7}
    assert payload["setup_type"] == "orb"
    assert "re-attributed by entry-time match" in payload["notes"]
    # Planned geometry restored from the decision payload (was 0/0/C).
    assert payload["stop_price"] == 12.71
    assert payload["target_price"] == 15.20
    assert payload["conviction"] == "B"


def test_reconcile_leaves_operator_notes_alone(monkeypatch) -> None:
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    patched: list[tuple] = []

    def _get(table: str, query: str = ""):
        if table == "trading_postmortems":
            return [{
                "id": 8,
                "entry_time": "2026-07-09T14:00:13+00:00",
                "setup_type": "rsi_reversion",
                "notes": "operator: sized down on purpose",  # human-authored
                "stop_price": 12.71,                          # geometry already present
                "conviction": "B",
                "premortem_id": "pre-op-1",
                "exit_class": "manual",
                "analysis": "operator kept this analysis",
            }]
        return _two_setup_day_get(table, query)

    monkeypatch.setattr(sink, "_supa_get", _get)
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: None)
    monkeypatch.setattr(sw, "_patch", lambda t, m, p, **k: patched.append((t, m, p)))

    rec.reconcile_trades([
        _ord("MARA", "buy", 27, 13.3407, when="2026-07-09T14:00:13+00:00"),
        _ord("MARA", "sell", 27, 13.27, when="2026-07-09T19:50:05+00:00"),
    ], "paper")

    # Fully booked + operator notes: never rewrite the human note field.
    assert patched == []
    assert all("notes" not in (p or {}) for _, _, p in patched)


def test_reconcile_new_postmortem_carries_geometry(monkeypatch) -> None:
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    captured: list[dict] = []

    def _get(table: str, query: str = ""):
        if table == "trading_postmortems":
            return []
        return _two_setup_day_get(table, query)

    monkeypatch.setattr(sink, "_supa_get", _get)
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: captured.append(row))

    rec.reconcile_trades([
        _ord("MARA", "buy", 27, 13.3407, when="2026-07-09T14:00:13+00:00"),
        _ord("MARA", "sell", 27, 13.27, when="2026-07-09T19:50:05+00:00"),
    ], "paper")

    assert len(captured) == 1
    pm = captured[0]
    assert pm["setup_type"] == "orb"
    assert pm["stop_price"] == 12.71
    assert pm["target_price"] == 15.20
    assert pm["conviction"] == "B"


def test_reconcile_open_carry_alerts_past_day_only(monkeypatch) -> None:
    """A one-sided PAST day is a round trip the per-day netting can never book
    (the NVDA 7/7 ghost) — it must raise an event. Today's one-sided day is just
    an open position and must stay silent."""
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    events: list[tuple] = []

    monkeypatch.setattr(sink, "_supa_get", lambda *a, **k: [])
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: None)
    monkeypatch.setattr(
        sw, "insert_event",
        lambda event, severity="info", payload=None, **k: events.append((event, severity, payload)),
    )
    rec._CARRY_ALERTED.clear()

    from datetime import UTC as _UTC
    from datetime import datetime as _dt
    today_iso = _dt.now(rec.ET).date().isoformat()
    now_utc = _dt.now(_UTC).isoformat()

    rec.reconcile_trades([
        _ord("NVDA", "sell", 2, 197.66, when="2026-07-07T16:35:07+00:00"),  # past, never flat
        _ord("OPEN", "buy", 1, 50.0, when=now_utc),                          # today, open position
    ], "paper")

    assert [e[0] for e in events] == ["reconcile_open_carry"]
    assert events[0][2]["symbol"] == "NVDA"
    assert events[0][2]["trade_date"] == "2026-07-07"
    assert events[0][2]["trade_date"] != today_iso

    # Second run: same carry must not re-alert (once per worker lifetime).
    rec.reconcile_trades([
        _ord("NVDA", "sell", 2, 197.66, when="2026-07-07T16:35:07+00:00"),
    ], "paper")
    assert len(events) == 1


# ── cross-day round trips (audit §2.2: the NVDA 7/7 ghost trade) ─────────────


def _capture_events(monkeypatch) -> list[tuple]:
    import core.supabase_writer as sw
    events: list[tuple] = []
    monkeypatch.setattr(
        sw, "insert_event",
        lambda event, severity="info", payload=None, **k: events.append((event, severity, payload)),
    )
    return events


def test_cross_day_round_trip_books_on_exit_day(monkeypatch) -> None:
    """NVDA-shaped: lone short day-1, lone cover day-2 → ONE postmortem on day-2."""
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    captured: list[dict] = []

    def _get(table: str, query: str = ""):
        # The Pit decision lives on the OPENING day — attribution must query 7/7.
        if table == "trading_agent_decisions" and "trade_date=eq.2026-07-07" in query:
            return [{"data": {"setup": "orb", "stop": 199.5, "target": 193.0, "conviction": "B"}}]
        return []

    monkeypatch.setattr(sink, "_supa_get", _get)
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: captured.append(row))
    events = _capture_events(monkeypatch)
    rec._CARRY_ALERTED.clear()

    by_date = rec.reconcile_trades([
        _ord("NVDA", "sell", 2, 197.66, when="2026-07-07T16:35:07+00:00"),  # 12:35 ET short
        _ord("NVDA", "buy", 2, 195.00, when="2026-07-08T15:12:00+00:00"),   # next-day cover
    ], "paper")

    assert len(captured) == 1
    pm = captured[0]
    assert pm["trade_date"] == "2026-07-08"                  # dated the EXIT day
    assert pm["ticker"] == "NVDA" and pm["side"] == "short"
    assert pm["shares"] == 2
    assert pm["entry_price"] == 197.66 and pm["exit_price"] == 195.0
    assert round(pm["net_pnl"], 2) == 5.32                   # 2 × (197.66 − 195.00)
    assert pm["entry_time"].startswith("2026-07-07T16:35")   # first fill, OPEN day
    assert pm["exit_time"].startswith("2026-07-08T15:12")    # last fill, EXIT day
    assert "cross-day round trip (opened 2026-07-07)" in pm["notes"]
    assert pm["setup_type"] == "orb"                         # origin resolved on the OPEN day
    assert pm["stop_price"] == 199.5 and pm["conviction"] == "B"
    # Rollup lands on the exit date; the open date books nothing.
    assert by_date["2026-07-08"]["trades"] == 1
    assert by_date["2026-07-08"]["wins"] == 1
    assert round(by_date["2026-07-08"]["net_pnl"], 2) == 5.32
    assert "2026-07-07" not in by_date
    # The carry is resolved by the pairing — no reconcile_open_carry alert.
    assert [e for e in events if e[0] == "reconcile_open_carry"] == []


def test_cross_day_round_trip_idempotent_rerun(monkeypatch) -> None:
    """Second reconcile run: existing (exit-date, ticker) row → no duplicate."""
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    inserted: list[dict] = []
    patched: list[tuple] = []

    def _get(table: str, query: str = ""):
        if table == "trading_postmortems" and "trade_date=eq.2026-07-08" in query:
            return [{
                "id": 11,
                "entry_time": "2026-07-07T16:35:07+00:00",  # real clock — not placeholder
                "setup_type": "reconciled",
                "notes": "reconciled from broker fills; cross-day round trip (opened 2026-07-07) (link-orphan)",
                "stop_price": 1.0,  # present so geometry heal is a no-op
                "premortem_id": None,
                "exit_class": "reconciled",
                "analysis": "already stamped",
            }]
        return []

    monkeypatch.setattr(sink, "_supa_get", _get)
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: inserted.append(row))
    monkeypatch.setattr(sw, "_patch", lambda t, m, p, **k: patched.append((t, m, p)))
    rec._CARRY_ALERTED.clear()

    by_date = rec.reconcile_trades([
        _ord("NVDA", "sell", 2, 197.66, when="2026-07-07T16:35:07+00:00"),
        _ord("NVDA", "buy", 2, 195.00, when="2026-07-08T15:12:00+00:00"),
    ], "paper")

    assert inserted == []                        # skip — already booked
    # reconciled setup never fully_booked; heal may no-op if nothing missing
    assert by_date["2026-07-08"]["trades"] == 1  # rollup still counts the day


def test_cross_day_partial_close_books_once_flat(monkeypatch) -> None:
    """Open 10 day-1; trim 4 day-2; final 6 day-3 → ONE postmortem dated day-3."""
    captured = _capture_postmortems(monkeypatch)
    rec._CARRY_ALERTED.clear()

    by_date = rec.reconcile_trades([
        _ord("TSLA", "buy", 10, 100.0, when="2026-07-06T14:05:00+00:00"),
        _ord("TSLA", "sell", 4, 110.0, when="2026-07-07T15:00:00+00:00"),
        _ord("TSLA", "sell", 6, 105.0, when="2026-07-08T16:00:00+00:00"),
    ], "paper")

    assert len(captured) == 1
    pm = captured[0]
    assert pm["trade_date"] == "2026-07-08"
    assert pm["side"] == "long" and pm["shares"] == 10
    assert pm["entry_price"] == 100.0
    assert pm["exit_price"] == 107.0             # blended: (4×110 + 6×105) / 10
    assert pm["net_pnl"] == 70.0                 # 1070 − 1000
    assert pm["entry_time"].startswith("2026-07-06T14:05")
    assert pm["exit_time"].startswith("2026-07-08T16:00")
    assert "cross-day round trip (opened 2026-07-06)" in pm["notes"]
    assert by_date["2026-07-08"]["trades"] == 1 and by_date["2026-07-08"]["wins"] == 1
    assert "2026-07-06" not in by_date and "2026-07-07" not in by_date


def test_cross_day_still_open_books_nothing(monkeypatch) -> None:
    """Never-flat symbol books NO postmortem — the open-carry alert owns it."""
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    captured: list[dict] = []
    monkeypatch.setattr(sink, "_supa_get", lambda *a, **k: [])
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: captured.append(row))
    events = _capture_events(monkeypatch)
    rec._CARRY_ALERTED.clear()

    by_date = rec.reconcile_trades([
        _ord("GHST", "sell", 2, 197.66, when="2026-07-07T16:35:07+00:00"),  # past, never covered
        _ord("GHST", "buy", 1, 196.00, when="2026-07-08T15:00:00+00:00"),   # partial cover only
    ], "paper")

    assert captured == []                        # not flat → nothing booked
    assert dict(by_date) == {}
    carries = [e for e in events if e[0] == "reconcile_open_carry"]
    assert {c[2]["trade_date"] for c in carries} == {"2026-07-07", "2026-07-08"}


# ── MAE/MFE excursion events (no postmortem columns → trading_events rides it) ─


def _bar(high: float, low: float) -> SimpleNamespace:
    return SimpleNamespace(high=high, low=low)


def test_excursion_event_on_insert_short_math(monkeypatch) -> None:
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    events: list[tuple] = []
    fetches: list[tuple] = []

    monkeypatch.setattr(sink, "_supa_get", lambda *a, **k: [])
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: None)
    # conftest strips Supabase creds session-wide; the excursion path gates the
    # bar fetch on _enabled() so a disabled writer never burns an Alpaca call.
    monkeypatch.setattr(sw, "_enabled", lambda: True)
    monkeypatch.setattr(
        sw, "insert_event",
        lambda event, severity="info", payload=None, **k: events.append((event, severity, payload)),
    )

    def _fake_bars(symbol, start, end):
        fetches.append((symbol, start.isoformat(), end.isoformat()))
        return [_bar(101.0, 97.0), _bar(99.0, 88.0)]

    rec.reconcile_trades([
        _ord("SHT", "sell", 5, 100.0, when="2026-06-18T14:00:00+00:00"),
        _ord("SHT", "buy", 5, 90.0, when="2026-06-18T15:00:00+00:00"),
    ], "paper", bar_fetcher=_fake_bars)

    # Fetch window = real fill clock (entry → exit).
    assert fetches == [("SHT", "2026-06-18T14:00:00+00:00", "2026-06-18T15:00:00+00:00")]
    exc = [e for e in events if e[0] == "trade_excursion"]
    assert len(exc) == 1
    _, severity, payload = exc[0]
    assert severity == "info"
    # Short, entry 100: favorable = low 88 → +12%; adverse = high 101 → −1%.
    assert payload["side"] == "short"
    assert payload["mfe_pct"] == 0.12
    assert payload["mae_pct"] == -0.01
    assert payload["mfe_usd"] == 60.0            # 0.12 × $100 × 5 sh
    assert payload["mae_usd"] == -5.0
    assert payload["ticker"] == "SHT" and payload["trade_date"] == "2026-06-18"
    assert payload["entry"] == 100.0 and payload["exit"] == 90.0
    assert payload["shares"] == 5 and payload["setup_type"] == "reconciled"


def test_excursion_event_cross_day_long_math(monkeypatch) -> None:
    """Cross-day insert also emits; long math is the sign-flip of the short case."""
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    events: list[tuple] = []
    fetches: list[tuple] = []

    monkeypatch.setattr(sink, "_supa_get", lambda *a, **k: [])
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: None)
    monkeypatch.setattr(sw, "_enabled", lambda: True)
    monkeypatch.setattr(
        sw, "insert_event",
        lambda event, severity="info", payload=None, **k: events.append((event, severity, payload)),
    )
    rec._CARRY_ALERTED.clear()

    def _fake_bars(symbol, start, end):
        fetches.append((start.isoformat(), end.isoformat()))
        return [_bar(208.0, 196.0), _bar(212.0, 199.0)]

    rec.reconcile_trades([
        _ord("LNGX", "buy", 3, 200.0, when="2026-07-07T14:31:00+00:00"),
        _ord("LNGX", "sell", 3, 210.0, when="2026-07-08T15:45:00+00:00"),
    ], "paper", bar_fetcher=_fake_bars)

    # Window spans the whole cross-day hold.
    assert fetches == [("2026-07-07T14:31:00+00:00", "2026-07-08T15:45:00+00:00")]
    exc = [e for e in events if e[0] == "trade_excursion"]
    assert len(exc) == 1
    payload = exc[0][2]
    # Long, entry 200: MFE = (212−200)/200 = +6%; MAE = (196−200)/200 = −2%.
    assert payload["side"] == "long"
    assert payload["trade_date"] == "2026-07-08"
    assert payload["mfe_pct"] == 0.06
    assert payload["mae_pct"] == -0.02
    assert payload["mfe_usd"] == 36.0            # $12 × 3 sh
    assert payload["mae_usd"] == -12.0           # −$4 × 3 sh


def test_excursion_not_emitted_on_heal(monkeypatch) -> None:
    """Heal/no-op cycles must not re-emit — and must not fetch bars at all."""
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    events: list[tuple] = []
    fetches: list[str] = []

    def _get(table: str, query: str = ""):
        if table == "trading_postmortems":
            return [{"id": 5, "entry_time": "2026-06-18T14:00:00+00:00",
                     "setup_type": "reconciled", "notes": "reconciled from broker fills"}]
        return []

    monkeypatch.setattr(sink, "_supa_get", _get)
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: None)
    monkeypatch.setattr(sw, "_patch", lambda t, m, p, **k: None)
    monkeypatch.setattr(sw, "_enabled", lambda: True)
    monkeypatch.setattr(
        sw, "insert_event",
        lambda event, severity="info", payload=None, **k: events.append((event, severity, payload)),
    )

    def _fake_bars(symbol, start, end):
        fetches.append(symbol)
        return [_bar(101.0, 97.0)]

    rec.reconcile_trades([
        _ord("SHT", "sell", 5, 100.0, when="2026-06-18T14:00:00+00:00"),
        _ord("SHT", "buy", 5, 90.0, when="2026-06-18T15:00:00+00:00"),
    ], "paper", bar_fetcher=_fake_bars)

    assert fetches == []                         # heal path: no bar fetch
    assert [e for e in events if e[0] == "trade_excursion"] == []


def test_excursion_fetcher_failure_is_swallowed(monkeypatch) -> None:
    """A fetcher blow-up must not break reconcile — postmortem still books."""
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    captured: list[dict] = []
    events: list[tuple] = []

    monkeypatch.setattr(sink, "_supa_get", lambda *a, **k: [])
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: captured.append(row))
    monkeypatch.setattr(sw, "_enabled", lambda: True)
    monkeypatch.setattr(
        sw, "insert_event",
        lambda event, severity="info", payload=None, **k: events.append((event, severity, payload)),
    )

    def _boom(symbol, start, end):
        raise RuntimeError("alpaca down")

    by_date = rec.reconcile_trades([
        _ord("FSF", "buy", 10, 100.0, when="2026-06-18T14:05:00+00:00"),
        _ord("FSF", "sell", 10, 105.0, when="2026-06-18T17:20:00+00:00"),
    ], "paper", bar_fetcher=_boom)

    assert len(captured) == 1                    # the postmortem still books
    assert by_date["2026-06-18"]["trades"] == 1
    assert [e for e in events if e[0] == "trade_excursion"] == []


def test_excursion_skipped_when_no_bars(monkeypatch) -> None:
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    captured: list[dict] = []
    events: list[tuple] = []

    monkeypatch.setattr(sink, "_supa_get", lambda *a, **k: [])
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: captured.append(row))
    monkeypatch.setattr(sw, "_enabled", lambda: True)
    monkeypatch.setattr(
        sw, "insert_event",
        lambda event, severity="info", payload=None, **k: events.append((event, severity, payload)),
    )

    by_date = rec.reconcile_trades([
        _ord("NOBAR", "buy", 10, 100.0, when="2026-06-18T14:05:00+00:00"),
        _ord("NOBAR", "sell", 10, 105.0, when="2026-06-18T17:20:00+00:00"),
    ], "paper", bar_fetcher=lambda s, a, b: [])

    assert len(captured) == 1
    assert by_date["2026-06-18"]["trades"] == 1
    assert [e for e in events if e[0] == "trade_excursion"] == []


def test_resolve_origin_anchor_is_url_encoded() -> None:
    """PostgREST receives the query string RAW (worker/supabase_sink._supa_get
    does no encoding and swallows HTTP errors) — a literal '+' in the ts=lte
    cutoff arrives as a SPACE, 400s, and silently defeats the anchor. Caught
    live 2026-07-09: every anchored attempt missed and the newest-approval
    fallback won. This fake rejects any raw '+' the way PostgREST would."""
    def _get(table: str, query: str = ""):
        if table != "trading_agent_decisions":
            return []
        if "ts=lte." in query:
            cutoff = query.split("ts=lte.")[1].split("&")[0]
            if "+" in cutoff:
                return []  # PostgREST would 400; _supa_get fail-softs to []
            assert "%2B" in cutoff  # offset must arrive encoded
            return [{
                "ts": "2026-07-09T14:00:09+00:00",
                "data": {"setup": "orb", "stop": 12.71, "target": 15.20,
                         "conviction": "B"},
            }]
        return [{
            "ts": "2026-07-09T16:30:07+00:00",
            "data": {"setup": "rsi_reversion", "stop": 13.05, "target": 14.67,
                     "conviction": "B"},
        }]

    origin = rec.resolve_trade_origin(
        "MARA", "2026-07-09",
        entry_time="2026-07-09T14:00:13.004277+00:00",
        supa_get=_get,
    )
    assert origin["setup_type"] == "orb"
    assert origin["anchored"] is True


def test_reattribution_overwrites_wrong_geometry(monkeypatch) -> None:
    """A row written off the unanchored fallback (marked "(unanchored)") stays
    re-checkable: once the anchored lookup lands, re-attribution must overwrite
    BOTH the setup and the stale geometry the wrong decision stamped on it.
    (Rows without the marker and with full geometry are fully-booked and
    short-circuit before any attribution query — by design.)"""
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    patched: list[tuple] = []

    def _get(table: str, query: str = ""):
        if table == "trading_postmortems":
            return [{
                "id": 11,
                "entry_time": "2026-07-09T14:00:13+00:00",
                "setup_type": "rsi_reversion",
                "notes": "reconciled from broker fills; setup attributed from "
                         "Pit decision (rsi_reversion) (unanchored)",
                "stop_price": 13.05,   # rsi decision's geometry — wrong trade
                "conviction": "B",
            }]
        return _two_setup_day_get(table, query)

    monkeypatch.setattr(sink, "_supa_get", _get)
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: None)
    monkeypatch.setattr(sw, "_patch", lambda t, m, p, **k: patched.append((t, m, p)))

    rec.reconcile_trades([
        _ord("MARA", "buy", 27, 13.3407, when="2026-07-09T14:00:13+00:00"),
        _ord("MARA", "sell", 27, 13.27, when="2026-07-09T19:50:05+00:00"),
    ], "paper")

    assert len(patched) == 1
    _, match, payload = patched[0]
    assert match == {"id": 11}
    assert payload["setup_type"] == "orb"
    assert payload["stop_price"] == 12.71     # orb geometry, not the stale 13.05
    assert payload["target_price"] == 15.20


# ── hard premortem join + fully_booked requires link (plan v2 W0) ─────────────


def test_resolve_premortem_link_from_order_id() -> None:
    def _get(table: str, query: str = ""):
        if table == "trading_orders" and "broker_order_id=eq.open-1" in query:
            return [{"broker_order_id": "open-1", "premortem_id": "pm-uuid-1", "symbol": "CBZ"}]
        if table == "trading_premortems" and "pm-uuid-1" in query:
            return [{"id": "pm-uuid-1", "entry_price": 54.5, "stop_price": 57.0,
                     "target_price": 46.0, "conviction": "A", "shares": 3}]
        return []

    hit = rec.resolve_premortem_link(
        "CBZ", "2026-07-29", open_order_id="open-1", supa_get=_get,
    )
    assert hit["premortem_id"] == "pm-uuid-1"
    assert hit["method"] == "order_hard"
    assert hit["entry_plan"] == 54.5
    assert hit["stop_price"] == 57.0


def test_resolve_premortem_link_empty_when_no_stamp() -> None:
    assert rec.resolve_premortem_link(
        "ZZZ", "2026-07-29", open_order_id="missing",
        supa_get=lambda *a, **k: [],
    ) == {}


def test_book_postmortem_sets_premortem_id_from_order(monkeypatch) -> None:
    """New insert carries premortem_id when trading_orders was stamped at submit."""
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    captured: list[dict] = []

    def _get(table: str, query: str = ""):
        if table == "trading_postmortems":
            return []
        if table == "trading_orders" and "open-cbz" in query:
            return [{"broker_order_id": "open-cbz", "premortem_id": "pre-cbz", "symbol": "CBZ"}]
        if table == "trading_premortems":
            return [{"id": "pre-cbz", "entry_price": 54.5, "stop_price": 57.0,
                     "target_price": 46.0, "conviction": "B"}]
        if table == "trading_agent_decisions":
            return [{"data": {"setup": "rsi_reversion", "stop": 57.0, "target": 46.0,
                              "conviction": "B"}, "ts": "2026-07-29T14:15:00+00:00"}]
        return []

    monkeypatch.setattr(sink, "_supa_get", _get)
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: captured.append(row))
    monkeypatch.setattr(rec, "_emit_excursion_event", lambda **k: None)

    o_open = _ord("CBZ", "sell", 3, 54.55, when="2026-07-29T14:15:17+00:00")
    o_open.id = "open-cbz"
    o_close = _ord("CBZ", "buy", 3, 54.94, when="2026-07-29T19:50:05+00:00")
    o_close.id = "close-cbz"
    rec.reconcile_trades([o_open, o_close], "paper")

    assert len(captured) == 1
    assert captured[0]["premortem_id"] == "pre-cbz"
    assert captured[0]["entry_plan"] == 54.5
    assert captured[0].get("slippage_pct") is not None


def test_fully_booked_requires_premortem_id(monkeypatch) -> None:
    """Attributed row without link is re-opened for heal (not early-returned)."""
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    patched: list[tuple] = []

    def _get(table: str, query: str = ""):
        if table == "trading_postmortems":
            return [{
                "id": 77,
                "entry_time": "2026-07-29T14:15:17+00:00",
                "setup_type": "rsi_reversion",
                "stop_price": 57.0,
                "notes": "reconciled from broker fills; setup attributed from Pit decision (rsi_reversion)",
                "premortem_id": None,
            }]
        if table == "trading_orders" and "oid-77" in query:
            return [{"broker_order_id": "oid-77", "premortem_id": "pm-77", "symbol": "CBZ"}]
        if table == "trading_premortems":
            return [{"id": "pm-77", "entry_price": 54.5}]
        if table == "trading_agent_decisions":
            return [{"data": {"setup": "rsi_reversion", "stop": 57.0}}]
        return []

    monkeypatch.setattr(sink, "_supa_get", _get)
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: None)
    monkeypatch.setattr(sw, "_patch", lambda t, m, p, **k: patched.append((t, m, p)))

    o1 = _ord("CBZ", "sell", 3, 54.55, when="2026-07-29T14:15:17+00:00")
    o1.id = "oid-77"
    o2 = _ord("CBZ", "buy", 3, 54.94, when="2026-07-29T19:50:05+00:00")
    rec.reconcile_trades([o1, o2], "paper")

    assert patched, "expected heal patch when premortem_id missing"
    payloads = [p for _, _, p in patched]
    assert any(p.get("premortem_id") == "pm-77" for p in payloads)


def test_fully_booked_skips_when_linked(monkeypatch) -> None:
    """Already-linked attributed row is a no-op (no re-patch thrash)."""
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    patched: list = []
    inserted: list = []

    def _get(table: str, query: str = ""):
        if table == "trading_postmortems":
            return [{
                "id": 88,
                "entry_time": "2026-07-29T14:15:17+00:00",
                "setup_type": "rsi_reversion",
                "stop_price": 57.0,
                "notes": "reconciled from broker fills; setup attributed from Pit decision (rsi_reversion)",
                "premortem_id": "already-linked",
                "exit_class": "eod",
                "analysis": "CBZ rsi_reversion short loss $-1.17 | exit=eod",
            }]
        return []

    monkeypatch.setattr(sink, "_supa_get", _get)
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: inserted.append(row))
    monkeypatch.setattr(sw, "_patch", lambda *a, **k: patched.append(a))

    rec.reconcile_trades([
        _ord("CBZ", "sell", 3, 54.55, when="2026-07-29T14:15:17+00:00"),
        _ord("CBZ", "buy", 3, 54.94, when="2026-07-29T19:50:05+00:00"),
    ], "paper")

    assert inserted == []
    assert patched == []


def test_new_postmortem_carries_analysis_exit_class_and_mae(monkeypatch) -> None:
    import core.supabase_writer as sw
    import worker.supabase_sink as sink
    captured: list[dict] = []
    events: list[tuple] = []

    monkeypatch.setattr(sink, "_supa_get", lambda *a, **k: [])
    monkeypatch.setattr(sw, "insert_postmortem", lambda row: captured.append(row))
    monkeypatch.setattr(sw, "_enabled", lambda: True)
    monkeypatch.setattr(
        sw, "insert_event",
        lambda event, severity="info", payload=None, **k: events.append((event, payload)),
    )

    def _fake_bars(symbol, start, end):
        return [_bar(101.0, 97.0), _bar(99.0, 88.0)]

    rec.reconcile_trades([
        _ord("SHT", "sell", 5, 100.0, when="2026-06-18T14:00:00+00:00"),
        _ord("SHT", "buy", 5, 90.0, when="2026-06-18T15:00:00+00:00"),
    ], "paper", bar_fetcher=_fake_bars)

    assert len(captured) == 1
    pm = captured[0]
    assert pm["exit_class"] in ("reconciled", "other", "unknown", "eod", "eod_likely")
    assert "analysis" in pm and "SHT" in pm["analysis"]
    assert pm["mae_pct"] == -0.01
    assert pm["mfe_pct"] == 0.12
    assert any(e[0] == "trade_excursion" for e in events)


def test_build_trade_analysis_format() -> None:
    text = rec.build_trade_analysis(
        ticker="CBZ", setup_type="rsi_reversion", side="short", outcome="loss",
        realized=-1.17, exit_class="eod", entry=54.55, exit_=54.94,
        stop=57.27, target=46.36, mae_pct=-0.01, mfe_pct=0.001,
    )
    assert "CBZ rsi_reversion short loss" in text
    assert "exit=eod" in text
    assert "MFE" in text and "MAE" in text
