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
    assert ledger.is_strategy_row({"client_order_id": "desk-2026-12-08-QQQM-buy"})
    assert not ledger.is_strategy_row({"client_order_id": "ibs_swing-2026-12-01-QQQM-buy"})
    assert not ledger.is_strategy_row({"client_order_id": "desk-2026-12-08-QQQM-buy", "notes": "mock seed"})
    assert not ledger.is_strategy_row({"client_order_id": "desk-test-QQQM-buy"})
    assert not ledger.is_strategy_row({"client_order_id": "desk-foo"})
    assert not ledger.is_strategy_row({"client_order_id": "desk-2026-12-08-TSLA-buy"})
    assert not ledger.is_strategy_row({})


def test_trade_row_keeps_both_order_ids() -> None:
    t = ibs.ClosedTrade("QQQM", "a", "b", 3, 100.0, 101.0, 1.0, 3.0)
    r = ledger.trade_row(t, entry_cid="desk-2026-12-08-QQQM-buy", exit_cid="desk-2026-12-11-QQQM-sell")
    assert r["entry_client_order_id"] == "desk-2026-12-08-QQQM-buy" and r["pnl_usd"] == 3.0
    with pytest.raises(ValueError):
        ledger.trade_row(t, entry_cid="desk-x-buy", exit_cid="desk-y-sell")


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
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "recap.py"), "--sample"], capture_output=True, text=True, timeout=30,
                         env={"PATH": "/usr/bin:/bin", "DESK_IMESSAGE_TO": ""})
    assert out.returncode == 0, out.stderr
    assert "QQQM/SPYM dip-buyer, 2026-12-08" in out.stdout and "buy QQQM x3" in out.stdout
    assert "dry run" in out.stderr


def test_recap_refuses_sample_send_and_no_mode(monkeypatch) -> None:
    env = {"PATH": "/usr/bin:/bin", "DESK_IMESSAGE_TO": "+15555550100"}
    py, sc = sys.executable, str(ROOT / "scripts" / "recap.py")
    assert subprocess.run([py, sc, "--sample", "--send"], capture_output=True, env=env, timeout=30).returncode == 2
    assert subprocess.run([py, sc], capture_output=True, env=env, timeout=30).returncode == 2


def test_recap_ignores_non_desk_trades(tmp_path) -> None:
    t = {"symbol": "QQQM", "entry_at": "a", "exit_at": "b", "qty": 1, "entry_price": 100.0, "exit_price": 110.0,
         "pnl_pct": 10.0, "pnl_usd": 10.0}
    day = {"day": "2026-12-08", "mode": "execute", "decisions": [], "positions": [], "equity": None,
           "closed_today": [dict(t, entry_client_order_id="hand-typed", exit_client_order_id="hand-typed")]}
    f = tmp_path / "d.json"
    f.write_text(json.dumps(day))
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "recap.py"), "--input", str(f)], capture_output=True, text=True, timeout=30,
                         env={"PATH": "/usr/bin:/bin"})
    assert out.returncode == 0 and "no trade closed today" in out.stdout


def test_notify_rejects_odd_recipient_and_uses_option_terminator(monkeypatch) -> None:
    seen = []
    monkeypatch.setattr(notify.subprocess, "run", lambda cmd, **k: seen.append(cmd) or type("R", (), {"returncode": 0})())
    assert not notify.send_imessage("hi", send=True, to="-e evil").delivered and not seen
    assert notify.send_imessage("-hi", send=True, to="a@b.co").delivered
    assert seen[0][-3:] == ["--", "-hi", "a@b.co"]


def test_static_calendar() -> None:
    from desk import static_calendar as sc
    assert sc.close_time(date(2026, 12, 12)) is None            # Saturday
    assert sc.close_time(date(2026, 12, 25)) is None            # holiday
    assert sc.close_time(date(2026, 11, 27)).hour == 13         # half day
    assert sc.close_time(date(2026, 12, 8)).hour == 16
    assert sc.close_time(date(2027, 3, 1)).hour == 16
    assert sc.close_time(date(2027, 1, 1)) is None and sc.close_time(date(2027, 6, 18)) is None    # New Year, Juneteenth observed
    assert sc.close_time(date(2027, 7, 5)) is None and sc.close_time(date(2027, 12, 24)) is None   # July 4 and Christmas observed
    assert sc.close_time(date(2027, 12, 31)).hour == 16 and sc.close_time(date(2027, 11, 26)).hour == 13
    with pytest.raises(sc.CalendarUnknown):
        sc.close_time(date(2028, 1, 3))


def test_missed_run_check_weekend_and_unknown_year() -> None:
    py, sc = sys.executable, str(ROOT / "ops" / "missed_run_check.py")
    env = {"PATH": "/usr/bin:/bin"}
    r = subprocess.run([py, sc, "--day", "2026-12-12"], capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 0 and "no session" in r.stdout
    r = subprocess.run([py, sc, "--day", "2027-03-01"], capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 2
    r = subprocess.run([py, sc, "--day", "2026-12-08"], capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 2 and "UNKNOWN" in r.stdout  # no database settings: unknown, never 'ok'


def test_plan_script_knows_2027_holidays_without_being_told() -> None:
    """scripts/plan.py adds the calendar's own holidays; the 10-day time stop must not count Martin Luther King day 2027."""
    from desk import ibs
    from desk import static_calendar as sc
    both = sc.HOLIDAYS_2026 | sc.HOLIDAYS_2027
    assert ibs.trading_days_held(date(2027, 1, 11), date(2027, 1, 25), both) == 9
    src = (Path(__file__).resolve().parents[1] / "scripts/plan.py").read_text()
    assert "static_calendar.HOLIDAYS_2026 | static_calendar.HOLIDAYS_2027" in src
