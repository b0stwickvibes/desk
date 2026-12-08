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
    head = "Desk missed a scheduled run" if code == 1 else "Desk cannot tell if its runs happened"
    return f"{head}. {output.strip()[:300]}"


def main(argv: list[str]) -> int:
    send = "--send" in argv
    rest = [a for a in argv if a not in ("--send", "--")]
    r = subprocess.run([sys.executable, str(HERE / "missed_run_check.py"), *rest], capture_output=True, text=True, timeout=60, check=False)
    text = alert_text(r.returncode, r.stdout + r.stderr)
    if text:
        print(text)
        print(notify.send_imessage(text, send=send).detail)
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
