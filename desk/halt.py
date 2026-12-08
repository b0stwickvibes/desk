"""Persistent, fail-closed operator halt. No cache and no env bypass.

API and worker must share the same Supabase database. A failed read blocks
entries. Exits remain allowed. Clearing the latch is an explicit operator
action (`clear_halt`, exposed at POST /control/operator_halt); close_all never
clears it. This is not a cross-broker kill switch.

Fail-closed must also be LOUD. From 2026-10-09 to 2026-11-17 the backing table
did not exist (its migration was never applied), so every read 404'd and every
entry was refused as a generic "broker rejected" — five weeks of zero trades
that looked like a quiet market. The two failure modes are now distinct,
typed, and inspectable (`halt_status`), so the boot check, the self-audit and
the dashboard can each say which one it is.
"""
from __future__ import annotations

import http.client
import json
import os
import urllib.error
import urllib.request
from typing import Any

_LOCAL_HALTED = False
_TABLE = "desk_config"
_MIGRATION = "schema/desk.sql"


class OperatorHaltError(RuntimeError):
    """Base: new entries are blocked."""


class OperatorHaltActive(OperatorHaltError):
    """The operator latched the halt. Entries stay blocked until it is cleared."""


class OperatorHaltUnavailable(OperatorHaltError):
    """The halt state could not be read, so entries are blocked as a precaution.
    This is an infrastructure fault, not an operator decision."""


def _request(method: str, body: dict | None = None) -> dict:
    base = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if not base or not key:
        raise OperatorHaltUnavailable("Operator halt storage unavailable (database settings missing); entries blocked")
    headers = {"apikey": key, "Authorization": f"Bearer {key}",
               "Content-Type": "application/json", "Prefer": "return=representation",
               "Accept-Profile": "desk", "Content-Profile": "desk"}
    url = f"{base}/rest/v1/{_TABLE}?id=eq.1"
    payload = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=payload, headers=headers, method=method), timeout=5) as res:
            rows = json.loads(res.read())
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise OperatorHaltUnavailable(
                f"Operator halt table {_TABLE} does not exist (apply {_MIGRATION}); entries blocked"
            ) from exc
        raise OperatorHaltUnavailable(f"Operator halt read failed (HTTP {exc.code}); entries blocked") from exc
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError, ValueError) as exc:
        raise OperatorHaltUnavailable(f"Operator halt read failed ({type(exc).__name__}); entries blocked") from exc
    if (not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)
            or not isinstance(rows[0].get("halted"), bool)):
        raise OperatorHaltUnavailable(
            f"Operator halt state unreadable (expected one row in {_TABLE}; apply {_MIGRATION}); entries blocked"
        )
    return rows[0]


def assert_entries_allowed() -> None:
    if _LOCAL_HALTED or _request("GET")["halted"]:
        raise OperatorHaltActive("Operator halt active; new entries blocked")


def halt_status() -> dict[str, Any]:
    """Never raises. {"entries_allowed", "halted", "readable", "reason"}.

    `halted` is None when the state could not be read — unknown, not False."""
    if _LOCAL_HALTED:
        return {"entries_allowed": False, "halted": True, "readable": True,
                "reason": "Operator halt active; new entries blocked"}
    try:
        halted = bool(_request("GET")["halted"])
    except OperatorHaltError as exc:
        return {"entries_allowed": False, "halted": None, "readable": False, "reason": str(exc)}
    return {"entries_allowed": not halted, "halted": halted, "readable": True,
            "reason": "Operator halt active; new entries blocked" if halted else ""}


def latch_halt() -> None:
    global _LOCAL_HALTED
    _LOCAL_HALTED = True
    row = _request("PATCH", {"halted": True})
    if row["halted"] is not True or _request("GET")["halted"] is not True:
        raise OperatorHaltUnavailable("Operator halt persistence not confirmed")


def clear_halt() -> None:
    """Explicit operator resume. Confirms the cleared state by reading it back."""
    global _LOCAL_HALTED
    row = _request("PATCH", {"halted": False})
    if row["halted"] is not False:
        raise OperatorHaltUnavailable("Operator halt clear not confirmed; entries stay blocked")
    # The write is confirmed by its own echo: drop this process's flag now, so a
    # failed read-back cannot leave THIS process "halted" while every other
    # process (which reads the shared row) trades. The read-back below still
    # decides what the caller is told.
    _LOCAL_HALTED = False
    if _request("GET")["halted"] is not False:
        raise OperatorHaltUnavailable("Operator halt clear not confirmed on read-back")
