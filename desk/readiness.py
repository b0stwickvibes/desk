"""Progress to real money, graded from data. Pure. Thresholds live in desk/ibs.py (PASS_*), one place."""
from __future__ import annotations

import math
from typing import Any

from desk import ibs

GREEN, YELLOW, RED, GREY = "green", "yellow", "red", "grey"  # grey = not measured yet


def _g(gid: str, title: str, status: str, detail: str) -> dict[str, str]:
    return {"id": gid, "title": title, "status": status, "detail": detail}


PARITY_LIMIT_USD = 1.0


def _num(x: Any) -> float | None:
    """A finite real number or None. bool is not a number here."""
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        return None
    return float(x)


def grade(bar: dict[str, Any], *, runtime: dict[str, Any], edge: dict[str, Any] | None = None) -> dict[str, Any]:
    """bar = ibs.pass_bar(...). runtime = {halt_readable: bool|None, paper_only: bool|None, parity_gap_usd: float|None,
    missed_runs_20d: int|None}. edge = ibs.edge_check(trades) (optional). Unmeasured is grey, never green;
    only real bools / finite numbers count as evidence."""
    n = int(_num(bar.get("n")) or 0)
    checks = bar.get("checks") or {}
    gates = []

    need = ibs.PASS_MIN_TRADES
    edge_ok = all(checks.get(k) is True for k in ("win_rate", "avg_trade", "profit_factor"))
    if n == 0:
        gates.append(_g("G1", "Edge", GREY, f"no closed trades yet ({need} needed)"))
    elif (edge or {}).get("verdict") == "inconsistent":
        gates.append(_g("G1", "Edge", RED, f"{n} trades; live win rate is inconsistent with the backtest"))
    elif n >= need and edge_ok:
        gates.append(_g("G1", "Edge", GREEN, f"{n} trades, win {bar.get('win_rate')}, PF {bar.get('profit_factor')}"))
    elif n < need and (bar.get("profit_factor") or 0) >= 1.0:
        gates.append(_g("G1", "Edge", YELLOW, f"{n} of {need} trades, PF {bar.get('profit_factor')}: still building"))
    else:
        gates.append(_g("G1", "Edge", RED, f"{n} trades, win {bar.get('win_rate')}, PF {bar.get('profit_factor')}: below the bar"))

    dd, slip = checks.get("drawdown"), checks.get("slippage")
    if dd is None and slip is None:
        gates.append(_g("G2", "Execution and risk", GREY, "no drawdown or fill data yet"))
    elif dd is False or slip is False:
        gates.append(_g("G2", "Execution and risk", RED, f"drawdown {bar.get('max_drawdown_pct')}%, fill gap {bar.get('avg_slippage_pct')}%"))
    elif dd is True and slip is True:
        gates.append(_g("G2", "Execution and risk", GREEN, f"drawdown {bar.get('max_drawdown_pct')}%, fill gap {bar.get('avg_slippage_pct')}%"))
    else:
        gates.append(_g("G2", "Execution and risk", YELLOW, "one of drawdown / fill gap still unmeasured"))

    missed = _num(runtime.get("missed_runs_20d"))
    sig = checks.get("missed_signals")
    if missed is None or sig is None:
        gates.append(_g("G3", "Runs on time", GREY, "run history or missed-signal count not measured"))
    else:
        gates.append(_g("G3", "Runs on time", GREEN if (missed == 0 and sig is True) else RED,
                        f"{int(missed)} missed run(s) in 20 sessions; missed signals ok={sig}"))

    h, p = runtime.get("halt_readable"), runtime.get("paper_only")
    if not isinstance(h, bool) or not isinstance(p, bool):
        gates.append(_g("G4", "Safety wiring", GREY, "halt switch or paper-only status not checked yet"))
    else:
        gates.append(_g("G4", "Safety wiring", GREEN if (h is True and p is True) else RED, f"halt readable={h}, paper only={p}"))

    gap = _num(runtime.get("parity_gap_usd"))
    if gap is None:
        gates.append(_g("G5", "Screen matches broker", GREY, "not measured"))
    else:
        gates.append(_g("G5", "Screen matches broker", GREEN if abs(gap) < PARITY_LIMIT_USD else RED, f"gap ${gap:,.2f}"))

    ready = bar.get("passed") is True and all(g["status"] == GREEN for g in gates)
    return {"gates": gates, "go_live_ready": ready,
            "summary": " · ".join(f"{g['id']}:{g['status']}" for g in gates),
            "progress": f"{n} of {need} trades"}
