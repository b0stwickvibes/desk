"""Wraps ops/missed_run_check.py: on exit 1 (missed) or 2 (unknown) builds the alert text. DRY RUN unless --send;
sending is held until Devin says go (needs DESK_IMESSAGE_TO, runs on God). Exit code is passed through.

  python ops/alert_on_exit.py [--send] [-- missed_run_check args]
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from desk import notify  # noqa: E402

HERE = Path(__file__).resolve().parent


def alert_text(code: int, output: str) -> str | None:
    if code == 0:
        return None
    head = "Desk missed a scheduled run" if code == 1 and "MISSED" in output else "Desk cannot tell if its runs happened"
    o = output.strip()
    return f"{head}. {o if len(o) <= 300 else o[:120] + ' ... ' + o[-170:]}"


def main(argv: list[str]) -> int:
    send = "--send" in argv
    rest = [a for a in argv if a not in ("--send", "--")]
    try:
        r = subprocess.run([sys.executable, str(HERE / "missed_run_check.py"), *rest], capture_output=True, text=True, timeout=60, check=False)
        code, out = r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        code, out = 2, "the missed-run check hung past 60 s"
    text = alert_text(code, out)
    if text:
        print(text)
        sent = notify.send_imessage(text, send=send)
        print(sent.detail)
        if send and not sent.delivered:
            print("ALERT NOT DELIVERED")
            return max(code, 3)
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
