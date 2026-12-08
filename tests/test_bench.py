from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from desk import ibs
from desk.bench import daily, protocol, run
from desk.bench import stats as bstats

PROTO = Path(__file__).resolve().parent.parent / "desk" / "bench" / "protocols" / "IBS-DAILY-v1.json"


def _bars(n=400, seed=1):
    """Synthetic: a drifting market with a built-in dip-then-rebound, so the rule has something to find."""
    import random
    r = random.Random(seed)
    px, d, out = 100.0, date(2014, 1, 2), []
    while len(out) < n:
        if d.weekday() < 5:
            lo = px * (1 - r.uniform(0.002, 0.012))
            hi = px * (1 + r.uniform(0.002, 0.012))
            c = r.uniform(lo, hi)
            out.append(daily.Bar(d, hi, lo, c))
            px = c * (1 + (0.004 if (c - lo) / (hi - lo) < 0.2 else 0.0005))
        d += timedelta(days=1)
    return out


def test_simulate_follows_the_published_rule() -> None:
    d0 = date(2026, 1, 5)
    bars = [daily.Bar(d0, 101, 99, 100), daily.Bar(d0 + timedelta(1), 100, 98, 98.2),       # IBS 0.1 -> buy
            daily.Bar(d0 + timedelta(2), 99, 97, 97.5), daily.Bar(d0 + timedelta(3), 101, 99, 100.9)]  # IBS .95 -> sell
    t = daily.simulate("QQQ", bars, cost_bps=5)
    assert len(t) == 1 and t[0].entry == d0 + timedelta(1) and t[0].exit == d0 + timedelta(3) and t[0].held == 2
    assert t[0].gross == pytest.approx(100.9 / 98.2 - 1) and t[0].net == pytest.approx(t[0].gross - 0.001)


def test_time_stop_and_no_entry_on_last_bar() -> None:
    d0 = date(2026, 1, 5)
    bars = [daily.Bar(d0 + timedelta(i), 100, 98, 98.1) for i in range(14)]  # always IBS .05, never above .8
    t = daily.simulate("QQQ", bars, cost_bps=0)
    assert t and t[0].held == ibs.MAX_HOLD_DAYS
    assert daily.simulate("QQQ", bars[:1], cost_bps=0) == []


def test_bar_csv_rejects_impossible_rows(tmp_path) -> None:
    f = tmp_path / "b.csv"
    f.write_text("date,high,low,close\n2026-01-05,100,99,101\n")
    with pytest.raises(ValueError, match="impossible"):
        daily.load_bars_csv(f)
    f.write_text("date,high,low,close\n2026-01-06,100,99,99.5\n2026-01-05,101,99,100\n")
    assert [b.day for b in daily.load_bars_csv(f)] == [date(2026, 1, 5), date(2026, 1, 6)]


def test_stats_basics() -> None:
    assert bstats.max_drawdown([1, -2, -1, 3]) == -3
    assert bstats.profit_factor([1, -1]) == 1.0 and bstats.profit_factor([]) is None
    ok, adj = bstats.benjamini_hochberg([0.001, 0.5], 0.1)
    assert ok == [True, False]
    assert bstats.cluster_bootstrap([1.0], ["a"], n_resamples=10, seed=1) == (None, None, 1.0)


def test_gate_fails_unmeasured_never_passes_by_default() -> None:
    c = daily.cell([], None, n_resamples=50, seed=1)
    daily.apply_gate({"QQQ": c}, {"min_trades": 30, "passes_bh_at_fdr": 0.1, "all_required": True})
    assert c["passed"] is False and not any(c["checks"].values())


def _score(tmp_path, segment="exploratory", proto=PROTO):
    bars = {"QQQ": _bars(seed=1), "SPY": _bars(seed=2)}
    return run.score(proto, bars, segment, locks_file=tmp_path / "locks.json", receipts_dir=tmp_path / "receipts", n_resamples=200)


def test_score_writes_a_receipt_with_hashes_and_counts_cells(tmp_path) -> None:
    res, path = _score(tmp_path)
    r = json.loads(path.read_text())
    assert r["protocol_sha256"] and r["bars_sha256"] and r["bench_code_sha256"]
    assert res["cells_tested"] == 2 and set(res["cells"]) == {"QQQ", "SPY"}
    assert res["cells"]["QQQ"]["n"] > 0
    _, path2 = _score(tmp_path)  # exploratory is re-runnable, receipts never overwritten
    assert path2 != path


def test_holdout_opens_exactly_once(tmp_path) -> None:
    _score(tmp_path, "holdout")
    with pytest.raises(protocol.HoldoutSpent):
        _score(tmp_path, "holdout")


def test_changed_protocol_is_refused_after_lock(tmp_path) -> None:
    _score(tmp_path)
    doc = json.loads(PROTO.read_text())
    doc["costs"]["primary_bps_per_side"] = 1
    p2 = tmp_path / "IBS-DAILY-v1.json"
    p2.write_text(json.dumps(doc))
    with pytest.raises(protocol.ProtocolChanged):
        _score(tmp_path, proto=p2)


def test_protocol_cannot_claim_a_rule_the_code_does_not_run(tmp_path) -> None:
    doc = json.loads(PROTO.read_text())
    doc["id"] = "IBS-LIE-v1"
    doc["rule"]["entry_ibs_lt"] = 0.3
    p2 = tmp_path / "lie.json"
    p2.write_text(json.dumps(doc))
    with pytest.raises(protocol.ProtocolError, match="entry_ibs_lt"):
        _score(tmp_path, proto=p2)


def test_a_random_walk_does_not_pass(tmp_path) -> None:
    import random
    r = random.Random(7)
    px, d, out = 100.0, date(2014, 1, 2), []
    while len(out) < 1500:
        if d.weekday() < 5:
            lo, hi = px * (1 - r.uniform(0.002, 0.01)), px * (1 + r.uniform(0.002, 0.01))
            c = r.uniform(lo, hi)
            out.append(daily.Bar(d, hi, lo, c))
            px = c
        d += timedelta(days=1)
    res, _ = run.score(PROTO, {"QQQ": out}, "exploratory", locks_file=tmp_path / "l.json", receipts_dir=tmp_path / "r", n_resamples=300)
    assert res["cells"]["QQQ"]["passed"] is False and "stop, do not tune" in res["verdict"]


def test_open_position_at_the_end_is_marked_not_dropped() -> None:
    d0 = date(2026, 1, 5)
    bars = [daily.Bar(d0, 101, 99, 100), daily.Bar(d0 + timedelta(1), 100, 98, 98.2), daily.Bar(d0 + timedelta(2), 99, 97, 97.0)]
    t = daily.simulate("QQQ", bars, cost_bps=0)
    assert t and t[-1].open_at_end and t[-1].exit == bars[-1].day and t[-1].gross < 0  # the underwater trade counts


def test_protocol_validation(tmp_path) -> None:
    base = json.loads(PROTO.read_text())
    for mut, msg in ((lambda d: d.update(id="../../x"), "id must match"),
                     (lambda d: d["data"]["exploratory"].update(end=None), "exploratory must have an end"),
                     (lambda d: d["data"]["exploratory"].update(end="2024-06-30"), "no overlap")):
        d = json.loads(json.dumps(base))
        mut(d)
        f = tmp_path / "p.json"
        f.write_text(json.dumps(d))
        with pytest.raises(protocol.ProtocolError, match=msg):
            protocol.load_protocol(f)


def test_bad_rule_does_not_burn_the_lock(tmp_path) -> None:
    doc = json.loads(PROTO.read_text())
    doc["id"] = "IBS-LIE-v2"
    doc["rule"]["max_hold_sessions"] = 5
    f = tmp_path / "x.json"
    f.write_text(json.dumps(doc))
    with pytest.raises(protocol.ProtocolError):
        _score(tmp_path, proto=f)
    assert not (tmp_path / "locks.json").exists()


def test_failure_after_holdout_claim_leaves_an_error_receipt(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(run.daily, "simulate", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        _score(tmp_path, "holdout")
    rec = [json.loads(p.read_text()) for p in (tmp_path / "receipts").glob("*__2*.json")]
    assert rec and "boom" in rec[0]["error"]
    with pytest.raises(protocol.HoldoutSpent):
        _score(tmp_path, "holdout")


def test_gate_rejects_unknown_keys_and_all_required_false() -> None:
    c = daily.cell([], None, n_resamples=10, seed=1)
    for gate in ({"min_trades": 1, "passes_bh_at_fdr": .1, "all_required": False},
                 {"min_trades": 1, "passes_bh_at_fdr": .1, "all_required": True, "min_days": 5}):
        with pytest.raises(ValueError):
            daily.apply_gate({"A": c}, gate)


def test_receipt_hash_covers_the_rule_code(tmp_path) -> None:
    res, path = _score(tmp_path)
    assert "official close" in res["caveat"]
    h = protocol.source_hash(Path(run.__file__).parent, (run._ROOT / "ibs.py",))
    assert json.loads(path.read_text())["bench_code_sha256"] != protocol.source_hash(Path(run.__file__).parent)
    assert h
