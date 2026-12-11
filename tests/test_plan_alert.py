from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def test_plan_buys_on_weak_close_and_sells_whole_position() -> None:
    plan = _load("scripts/plan.py", "desk_plan")
    d = {x.symbol: x for x in plan.plan(plan.SAMPLE)}
    assert d["QQQ"].action == "buy" and d["QQQ"].qty > 0 and d["SPY"].action == "hold"
    sell = {**plan.SAMPLE, "bars": {**plan.SAMPLE["bars"], "SPY": {"high": 690.0, "low": 684.0, "close": 689.5}}}
    assert {x.symbol: x for x in plan.plan(sell)}["SPY"].qty == 40


def test_plan_imports_no_broker_or_order_code() -> None:
    src = (ROOT / "scripts/plan.py").read_text()
    assert "alpaca" not in src and "orders" not in src.replace("orders the executor", "")


def test_alert_text_only_on_nonzero() -> None:
    a = _load("ops/alert_on_exit.py", "desk_alert")
    assert a.alert_text(0, "ok") is None
    assert "missed" in a.alert_text(1, "MISSED: submit").lower() and "cannot tell" in a.alert_text(2, "x")


import json
import subprocess

import pytest


def _bad(**kw):
    plan = _load("scripts/plan.py", "desk_plan2")
    d = json.loads(json.dumps(plan.SAMPLE))
    d.update(kw)
    return plan, d


@pytest.mark.parametrize("patch", [
    {"bars": {"QQQ": {"high": 612.0, "low": 600.0, "close": 1.5}}},
    {"positions": [{"symbol": "SPY", "qty": 40, "entry_day": "2026-12-01"}, {"symbol": "SPY", "qty": 10, "entry_day": "2026-12-07"}]},
    {"positions": [{"symbol": "SPY", "qty": float("nan"), "entry_day": "2026-12-01"}]},
    {"positions": [{"symbol": "QQQ ", "qty": 5, "entry_day": "2026-12-01"}]},
    {"positions": [{"symbol": "QQQ", "qty": 100, "entry_day": "2026-12-01"}]},   # held, no QQQ bar in this patch? bars default has it
    {"positions": [{"symbol": "SPY", "qty": 0.5, "entry_day": "2026-12-01"}]},
    {"positions": [{"symbol": "SPY", "qty": 5, "entry_day": "2030-01-01"}]},
    {"day": "2026-12-12"}, {"day": "2026-12-25"}, {"equity": -1},
])
def test_plan_fails_closed(patch) -> None:
    plan, d = _bad(**patch)
    if patch.get("positions") == [{"symbol": "QQQ", "qty": 100, "entry_day": "2026-12-01"}]:
        d["bars"].pop("QQQ")
    with pytest.raises(plan.PlanError):
        plan.plan(d)


def test_plan_exit_code_2_on_bad_input(tmp_path) -> None:
    f = tmp_path / "d.json"
    f.write_text(json.dumps({"day": "2026-12-12", "equity": 1, "bars": {}}))
    r = subprocess.run(["/Users/devin/claude-os/projects/gap-go-v2/.venv/bin/python", str(ROOT / "scripts/plan.py"), "--input", str(f)], capture_output=True, text=True)
    assert r.returncode == 2 and "NO PLAN" in r.stdout


def test_alert_labels_and_tail() -> None:
    a = _load("ops/alert_on_exit.py", "desk_alert2")
    assert "cannot tell" in a.alert_text(1, "Traceback ... ValueError")
    assert a.alert_text(1, "MISSED: submit").startswith("Desk missed")
    assert "ValueError: boom" in a.alert_text(2, "x" * 500 + "ValueError: boom")


def test_flat_row_ignored_and_non_object_input_exit_2(tmp_path) -> None:
    plan, d = _bad(positions=[{"symbol": "SPY", "qty": 0, "entry_day": "2026-12-01"}])
    assert {x.symbol: x for x in plan.plan(d)}["SPY"].action in ("none", "buy")
    f = tmp_path / "x.json"
    f.write_text("[]")
    r = subprocess.run(["/Users/devin/claude-os/projects/gap-go-v2/.venv/bin/python", str(ROOT / "scripts/plan.py"), "--input", str(f)], capture_output=True, text=True)
    assert r.returncode == 2
