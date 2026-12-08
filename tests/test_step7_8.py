from __future__ import annotations

import json
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from desk import atomic, ibs, ledger, notify, runs

ET = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parent.parent


def test_atomic_write_and_no_temp_left(tmp_path) -> None:
    p = tmp_path / "s" / "state.json"
    atomic.write_json_atomic(p, {"a": 1})
    assert json.loads(p.read_text()) == {"a": 1}
    atomic.write_json_atomic(p, {"a": 2})
    assert atomic.read_json(p) == {"a": 2}
    assert [f.name for f in p.parent.iterdir()] == ["state.json"]


def test_atomic_failure_keeps_old_file(tmp_path) -> None:
    p = tmp_path / "state.json"
    atomic.write_json_atomic(p, {"a": 1})
    with pytest.raises(TypeError):
        atomic.write_text_atomic(p, 123)  # type: ignore[arg-type]
    assert atomic.read_json(p) == {"a": 1}
    assert [f.name for f in tmp_path.iterdir()] == ["state.json"]


def test_read_json_missing_default_but_corrupt_raises(tmp_path) -> None:
    assert atomic.read_json(tmp_path / "no.json", default={}) == {}
    (tmp_path / "bad.json").write_text("{oops")
    with pytest.raises(json.JSONDecodeError):
        atomic.read_json(tmp_path / "bad.json")


def test_ledger_counts_only_desk_ids() -> None:
    assert ledger.is_strategy_row({"client_order_id": "desk-2026-12-08-QQQ-buy"})
    assert not ledger.is_strategy_row({"client_order_id": "ibs_swing-2026-12-01-QQQ-buy"})
    assert not ledger.is_strategy_row({"client_order_id": "desk-2026-12-08-QQQ-buy", "notes": "mock seed"})
    assert not ledger.is_strategy_row({"client_order_id": "desk-test-QQQ-buy"})
    assert not ledger.is_strategy_row({})


def test_trade_row_keeps_both_order_ids() -> None:
    t = ibs.ClosedTrade("QQQ", "a", "b", 3, 100.0, 101.0, 1.0, 3.0)
    r = ledger.trade_row(t, entry_cid="desk-x-buy", exit_cid="desk-y-sell")
    assert r["entry_client_order_id"] == "desk-x-buy" and r["pnl_usd"] == 3.0


def test_run_record_rules() -> None:
    now = datetime(2026, 12, 8, 20, 45, tzinfo=timezone.utc)
    r = runs.make_record("submit", date(2026, 12, 8), now, "ok", "x" * 500, now=now)
    assert r.run_key == "submit-2026-12-08" and len(r.detail) == 300
    with pytest.raises(ValueError):
        runs.make_record("submit", date(2026, 12, 8), now, "done")
    with pytest.raises(ValueError):
        runs.make_record("submit", date(2026, 12, 8), now.replace(tzinfo=None), "ok", now=now)


def _close(h=16): return datetime(2026, 12, 8, h, 0, tzinfo=ET)


def test_missed_runs_timing() -> None:
    day = date(2026, 12, 8)
    assert runs.missed_runs(day, _close(), _close().replace(hour=15, minute=40), set()) == []
    assert runs.missed_runs(day, _close(), _close().replace(hour=15, minute=50), set()) == ["submit"]
    assert runs.missed_runs(day, _close(), _close().replace(hour=15, minute=50), {"submit-2026-12-08"}) == []
    late = _close() + timedelta(minutes=50)
    assert runs.missed_runs(day, _close(), late, {"submit-2026-12-08"}) == ["recap"]
    assert runs.missed_runs(day, _close(), late, {"submit-2026-12-08", "recap-2026-12-08"}) == []


def test_half_day_missed_run_uses_the_early_close() -> None:
    day = date(2026, 11, 27)
    close = datetime(2026, 11, 27, 13, 0, tzinfo=ET)
    assert runs.missed_runs(day, close, close.replace(hour=12, minute=50), set()) == ["submit"]


def test_notify_dry_run_never_calls_osascript(monkeypatch) -> None:
    def boom(*a, **k): raise AssertionError("osascript must not run in a dry run")
    monkeypatch.setattr(notify.subprocess, "run", boom)
    r = notify.send_imessage("hello")
    assert r.dry_run and not r.delivered
    r = notify.send_imessage("hello", send=True, to=None) if notify.recipient() is None else None
    if r:
        assert not r.delivered and "recipient" in r.detail


def test_recap_script_is_a_dry_run() -> None:
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "recap.py")], capture_output=True, text=True, timeout=30,
                         env={"PATH": "/usr/bin:/bin", "DESK_IMESSAGE_TO": ""})
    assert out.returncode == 0, out.stderr
    assert "QQQ/SPY dip-buyer, 2026-12-08" in out.stdout and "buy QQQ x3" in out.stdout
    assert "dry run" in out.stderr
