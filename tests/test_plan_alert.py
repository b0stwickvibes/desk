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
    assert "missed" in a.alert_text(1, "submit").lower() and "cannot tell" in a.alert_text(2, "x")
