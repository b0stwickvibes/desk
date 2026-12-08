"""FastMCP server for gap-go-v2 — operator bridge (research + ops + live reads).

Thin HTTP client over the live Railway `api` service (FastAPI BFF), plus local
research/registry helpers. Reflects real worker/session state. Never places
orders itself — control tools hit server gates (live unlock + confirm).

Config (env):
    GAPGO_API_URL   base url of the api service (default: prod Railway url)
    GAPGO_API_USER  HTTP Basic Auth user (PYTHON_DASHBOARD_USER)
    GAPGO_API_PASS  HTTP Basic Auth pass (PYTHON_DASHBOARD_PASS)
    GAPGO_API_TIMEOUT  per-request timeout seconds (default 30)

Research tools are local/read-only. Live-money execution stays double-gated
server-side (GAPGO_LIVE_UNLOCKED + confirm).

Write tools also ask the human to type a confirmation (MCP elicitation) before
the request leaves this process:
    set_execution_mode('live')  type LIVE        no elicitation support -> refused
    snipe(confirm=True)         type the ticker  no elicitation support -> refused
    close_all                   type CLOSE       no elicitation support, or no
                                                 answer in 120 s -> proceeds
close_all is the kill switch, so a client that cannot ask must not be able to
block it; a human who is asked and declines still stops it.
"""
from __future__ import annotations

import asyncio
import json
import os
from typing import Any

import httpx

try:
    from fastmcp import Context, FastMCP
except ImportError as exc:  # noqa: BLE001
    raise ImportError("fastmcp not installed. Run: .venv/bin/pip install -r mcp/requirements.txt") from exc


DEFAULT_API_URL = "https://api-production-3bd1.up.railway.app"

mcp = FastMCP("gap-go-v2")


def _base_url() -> str:
    return os.environ.get("GAPGO_API_URL", DEFAULT_API_URL).rstrip("/")


def _auth() -> httpx.BasicAuth | None:
    user = os.environ.get("GAPGO_API_USER", "").strip()
    password = os.environ.get("GAPGO_API_PASS", "").strip()
    if user and password:
        return httpx.BasicAuth(user, password)
    return None


def _timeout() -> float:
    try:
        return float(os.environ.get("GAPGO_API_TIMEOUT", "30"))
    except ValueError:
        return 30.0


async def _request(method: str, path: str, *, params: dict[str, Any] | None = None,
                   body: dict[str, Any] | None = None) -> str:
    """Call the api service and return a pretty JSON string (or an error envelope)."""
    url = f"{_base_url()}{path}"
    try:
        async with httpx.AsyncClient(timeout=_timeout(), auth=_auth()) as client:
            resp = await client.request(method, url, params=params, json=body)
    except httpx.HTTPError as exc:
        return json.dumps({"error": "request_failed", "detail": str(exc), "url": url})

    if resp.status_code == 401:
        return json.dumps({
            "error": "unauthorized",
            "detail": "Basic Auth rejected — check GAPGO_API_USER / GAPGO_API_PASS.",
        })
    if resp.status_code >= 400:
        return json.dumps({
            "error": f"http_{resp.status_code}",
            "detail": resp.text[:2000],
            "url": url,
        })

    try:
        return json.dumps(resp.json(), indent=2, default=str)
    except ValueError:
        return resp.text


# ── Read: live state ────────────────────────────────────────────────────────

@mcp.tool()
async def snapshot() -> str:
    """Full dashboard snapshot: mode, account, positions, today's session at a glance."""
    return await _request("GET", "/api/snapshot")


@mcp.tool()
async def live_gate() -> str:
    """Live-trading gate status — whether real-money execution is currently unlocked."""
    return await _request("GET", "/api/v1/gate/live")


@mcp.tool()
async def indices() -> str:
    """SPY/DIA/QQQ (Alpaca IEX) plus VIX (yfinance). The index strip."""
    return await _request("GET", "/api/v1/indices")


@mcp.tool()
async def open_strategy() -> str:
    """State of the 20-minute open-divergence strategy (idle/watching/armed/triggered/...)."""
    return await _request("GET", "/api/v1/strategy/open")


# ── Read: sessions, trades, agents ───────────────────────────────────────────

@mcp.tool()
async def sessions() -> str:
    """List trading sessions (most recent first)."""
    return await _request("GET", "/api/v1/sessions")


@mcp.tool()
async def day(date: str) -> str:
    """Full detail for one trading day. Args: date as YYYY-MM-DD."""
    return await _request("GET", f"/api/v1/day/{date}")


@mcp.tool()
async def trades(limit: int = 50) -> str:
    """Recent trades. Args: limit (default 50)."""
    return await _request("GET", "/api/v1/trades", params={"limit": limit})


@mcp.tool()
async def debrief() -> str:
    """End-of-session debrief — P&L, win rate, notable trades."""
    return await _request("GET", "/api/v1/debrief")


@mcp.tool()
async def agent_decisions(session_id: str | None = None, limit: int = 50) -> str:
    """Pit transcript — the 11 agents' decisions/vetoes/halts.

    Args:
        session_id: optional session to filter to.
        limit: max rows (default 50).
    """
    params: dict[str, Any] = {"limit": limit}
    if session_id:
        params["session_id"] = session_id
    return await _request("GET", "/api/v1/agent_decisions", params=params)


@mcp.tool()
async def portfolio_metrics() -> str:
    """Portfolio-level metrics: exposure, drawdown, daily P&L, equity."""
    return await _request("GET", "/api/v1/portfolio_metrics")


# ── Read: market / research ──────────────────────────────────────────────────

@mcp.tool()
async def hot_trades() -> str:
    """Current hot-trade candidates surfaced by the scan/agents."""
    return await _request("GET", "/api/v1/hot_trades")


@mcp.tool()
async def research(ticker: str) -> str:
    """Deep research card for one ticker (quote, fundamentals, catalyst, score)."""
    return await _request("GET", f"/api/v1/research/{ticker.strip().upper()}")


@mcp.tool()
async def quotes(symbols: str) -> str:
    """Live IEX quotes. Args: symbols as comma-separated tickers, e.g. 'AAPL,TSLA'."""
    return await _request("GET", "/api/v1/quotes", params={"symbols": symbols})


@mcp.tool()
async def search(q: str) -> str:
    """Ticker search by prefix/name over liquid symbols, with a live quote."""
    return await _request("GET", "/api/v1/search", params={"q": q})


@mcp.tool()
async def news(limit: int = 25) -> str:
    """Market news enriched with tickers/impact/sentiment. Args: limit (default 25)."""
    return await _request("GET", "/api/v1/news", params={"limit": limit})


# ── Research / lifecycle (local, no orders) ──────────────────────────────────

@mcp.tool()
async def list_detectors_lifecycle() -> str:
    """List detector lifecycle stages from research/registry.json (not routing)."""
    try:
        from core import lifecycle as lc  # noqa: PLC0415

        reg = lc.load_registry()
        dets = reg.get("detectors") or {}
        out = [
            {"name": name, **lc.lifecycle_payload(name)}
            for name in sorted(dets.keys())
        ]
        return json.dumps({"detectors": out, "as_of": reg.get("as_of")}, indent=2)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": "lifecycle_failed", "detail": str(exc)})


@mcp.tool()
async def get_detector_performance(name: str) -> str:
    """One detector: validation + recent scorecard + lifecycle (local build)."""
    try:
        from core import strategy_view  # noqa: PLC0415

        rows = strategy_view.build_strategy_rows()
        row = next((r for r in rows if r.get("name") == name), None)
        if row is None:
            return json.dumps({"error": "unknown_detector", "name": name})
        # Drop huge live_params noise optional — keep for operators
        return json.dumps(row, indent=2, default=str)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": "performance_failed", "detail": str(exc)})


@mcp.tool()
async def search_hypotheses(q: str = "") -> str:
    """List research/hypotheses markdown files; optional substring filter q."""
    try:
        from pathlib import Path  # noqa: PLC0415

        root = Path(__file__).resolve().parents[1] / "research" / "hypotheses"
        items = []
        needle = (q or "").strip().lower()
        for p in sorted(root.glob("*.md")):
            text = p.read_text(encoding="utf-8", errors="replace")[:400]
            if needle and needle not in p.name.lower() and needle not in text.lower():
                continue
            items.append({"file": p.name, "preview": text[:200].replace("\n", " ")})
        return json.dumps({"hypotheses": items, "count": len(items)}, indent=2)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": "hypotheses_failed", "detail": str(exc)})


@mcp.tool()
async def critic_check(detector: str) -> str:
    """Run promotion critic checklist (registry + validation metrics). Advisory only."""
    try:
        from core import lifecycle as lc  # noqa: PLC0415
        from core.critic import critic_checklist  # noqa: PLC0415
        from core.strategy_view import load_validation  # noqa: PLC0415

        name = detector.strip()
        rec = lc.detector_record(name)
        val = load_validation() or {}
        results = val.get("results") or {}
        key = rec.get("validation_key") or name
        metrics = results.get(key) if isinstance(results, dict) else {}
        if not isinstance(metrics, dict):
            metrics = {}
        m = {
            "trades": metrics.get("trades") or metrics.get("signals"),
            "win_rate": metrics.get("win_rate"),
            "profit_factor": metrics.get("profit_factor"),
            "expectancy_usd": metrics.get("expectancy_usd"),
            "best_window": metrics.get("best_window") or rec.get("window"),
        }
        out = critic_checklist(rec, m)
        out["detector"] = name
        return json.dumps(out, indent=2, default=str)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": "critic_failed", "detail": str(exc)})


@mcp.tool()
async def list_strategies() -> str:
    """Strategy control rows from the API (routing + scorecard + lifecycle)."""
    return await _request("GET", "/api/v1/strategies")


# ── Control: gated writes ────────────────────────────────────────────────────

_WRITE = {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False}


def _refused(reason: str, detail: str) -> str:
    return json.dumps({"error": reason, "detail": detail, "sent": False})


CONFIRM_TIMEOUT_S = 120.0


def _can_ask(ctx: Context) -> bool:
    """True when the connected client declared the elicitation capability."""
    try:
        return ctx.session.client_params.capabilities.elicitation is not None
    except Exception:  # noqa: BLE001 — no session / no initialize params: cannot ask
        return False


async def _confirm(ctx: Context, message: str, expect: str, *, fail_open: bool) -> str | None:
    """Ask the human to type `expect`. None = go ahead; a string = refusal to return as-is.

    fail_open covers exactly two cases: the client cannot be asked, or nobody
    answered within CONFIRM_TIMEOUT_S. A human who declines, cancels or mistypes,
    and any error while asking, always refuses.
    """
    expect = expect.strip().upper()
    if not expect:
        return _refused("confirmation_invalid", "Nothing to confirm against; nothing was sent.")
    if not _can_ask(ctx):
        if fail_open:
            return None
        return _refused(
            "confirmation_unavailable",
            "This client cannot ask for confirmation; nothing was sent.",
        )
    try:
        result = await asyncio.wait_for(
            ctx.elicit(message, response_type=str), timeout=CONFIRM_TIMEOUT_S
        )
    except asyncio.TimeoutError:
        if fail_open:
            return None
        return _refused("confirmation_timeout", "No answer; nothing was sent.")
    except Exception as exc:  # noqa: BLE001 — malformed answer or transport error
        return _refused("confirmation_failed", f"{type(exc).__name__}; nothing was sent.")
    if result.action != "accept":
        return _refused("not_confirmed", f"Confirmation {result.action}; nothing was sent.")
    if str(result.data or "").strip().upper() != expect:
        return _refused("confirmation_mismatch", f"Expected {expect!r}; nothing was sent.")
    return None


@mcp.tool(annotations=_WRITE)
async def set_execution_mode(mode: str, ctx: Context) -> str:
    """Toggle execution mode. Args: mode = 'paper' or 'live'.

    Switching to 'live' is rejected server-side unless GAPGO_LIVE_UNLOCKED=1 on the worker.
    """
    if mode.strip().lower() != "paper":
        refusal = await _confirm(
            ctx, f"Switch gap-go execution mode to {mode!r}? Type LIVE to confirm.", "LIVE",
            fail_open=False,
        )
        if refusal:
            return refusal
    return await _request("POST", "/api/v1/execution_mode", body={"mode": mode})


@mcp.tool(annotations=_WRITE)
async def close_all(ctx: Context) -> str:
    """KILL SWITCH — force-close every open position immediately. Use with care."""
    refusal = await _confirm(
        ctx, "Force-close EVERY open gap-go position now? Type CLOSE to confirm.", "CLOSE",
        fail_open=True,
    )
    if refusal:
        return refusal
    return await _request("POST", "/api/v1/close_all")


@mcp.tool(annotations=_WRITE)
async def snipe(
    ctx: Context,
    ticker: str,
    entry: float,
    stop: float,
    target: float,
    qty: int | None = None,
    confirm: bool = False,
    scale_frac: float | None = None,
    trail_pct: float | None = None,
    runner_trailing: bool | None = None,
) -> str:
    """Submit a scaled bracket order for one ticker.

    SAFETY: in live mode this is rejected unless confirm=true AND GAPGO_LIVE_UNLOCKED=1.
    Paper mode always executes. Banks scale_frac at near-target, runner trails by trail_pct.

    Args:
        ticker: symbol to trade.
        entry/stop/target: price levels.
        qty: share count (optional — server sizes from risk if omitted).
        confirm: required true to execute in live mode.
        scale_frac: fraction to bank at near-target (e.g. 0.5).
        trail_pct: runner trailing-stop percent (e.g. 0.30).
        runner_trailing: true=trailing runner, false=fixed-target bracket.
    """
    body: dict[str, Any] = {
        "ticker": ticker,
        "entry": entry,
        "stop": stop,
        "target": target,
        "confirm": confirm,
    }
    if qty is not None:
        body["qty"] = qty
    if scale_frac is not None:
        body["scale_frac"] = scale_frac
    if trail_pct is not None:
        body["trail_pct"] = trail_pct
    if runner_trailing is not None:
        body["runner_trailing"] = runner_trailing
    if confirm:
        # The human confirms the exact body that is sent: same ticker string that
        # is shown and typed, every field present, nothing summarised.
        body["ticker"] = ticker.strip().upper()
        shown = ", ".join(f"{k}={v!r}" for k, v in body.items() if k != "confirm")
        refusal = await _confirm(
            ctx,
            f"Submit this LIVE-eligible bracket order? {shown}. "
            "Omitted fields are sized by the server. Type the ticker to confirm.",
            body["ticker"],
            fail_open=False,
        )
        if refusal:
            return refusal
    return await _request("POST", "/api/v1/control/snipe", body=body)


if __name__ == "__main__":
    mcp.run()
