"""Alerts. Dry-run by default: nothing is sent unless send=True AND a recipient is configured.
The sender is macOS Messages via osascript, so it only works on the Mac that is signed in to iMessage (God)."""
from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass


@dataclass
class Sent:
    delivered: bool
    dry_run: bool
    detail: str


def recipient() -> str | None:
    return (os.environ.get("DESK_IMESSAGE_TO") or "").strip() or None


_SCRIPT = ["-e", "on run a",
           "-e", 'tell application "Messages" to send (item 1 of a) to participant (item 2 of a) '
                 'of (1st account whose service type = iMessage)',
           "-e", "end run"]


_TO = re.compile(r"^(\+?\d{10,15}|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})$")


def send_imessage(text: str, *, send: bool = False, to: str | None = None) -> Sent:
    """Never raises. send=False (default) returns what would have been sent."""
    to = to or recipient()
    if not send:
        return Sent(False, True, f"dry run, would send to {to or '(no recipient set)'}: {len(text)} chars")
    if not to:
        return Sent(False, False, "no recipient: set DESK_IMESSAGE_TO")
    if not _TO.match(to):
        return Sent(False, False, "recipient must be a phone number or an email address")
    try:
        r = subprocess.run(["osascript", *_SCRIPT, "--", text, to], check=False, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return Sent(False, False, f"send failed: {type(exc).__name__}")
    return Sent(r.returncode == 0, False, "sent" if r.returncode == 0 else f"osascript rc={r.returncode}")
