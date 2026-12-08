"""Export logged signals from the events table to a local JSONL file. Read-only.

Run it where ``SUPABASE_URL`` and ``SUPABASE_SERVICE_ROLE_KEY`` are in the
environment (for example under ``railway run --service worker``). The key is
sent in headers only and is never printed. The export is written once, sorted
by row id, and its sha256 is what every receipt cites.

    python -m research.bench.export_signals --event shadow_match
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from research.bench.paths import signals_path

PAGE = 1000


def _get_page(base: str, key: str, event: str, after_id: int) -> list[dict]:
    query = urllib.parse.urlencode(
        {
            "select": "id,ts,payload",
            "event": f"eq.{event}",
            "id": f"gt.{after_id}",
            "order": "id.asc",
            "limit": str(PAGE),
        }
    )
    req = urllib.request.Request(
        f"{base.rstrip('/')}/rest/v1/trading_events?{query}",
        headers={"apikey": key, "Authorization": f"Bearer {key}", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 - fixed https host from env
        if resp.status != 200:
            raise RuntimeError(f"events read failed: HTTP {resp.status}")
        return json.loads(resp.read().decode("utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def export(event: str, out: Path) -> dict:
    base = os.environ.get("SUPABASE_URL", "").strip()
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not base or not key:
        raise SystemExit("SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY are not set in this environment")
    rows: list[dict] = []
    after = 0
    while True:
        try:
            page = _get_page(base, key, event, after)
        except urllib.error.HTTPError as exc:
            # Never echo the request (it carries the key in headers); status only.
            raise SystemExit(f"events read failed: HTTP {exc.code}") from None
        if not page:
            break
        rows.extend(page)
        after = int(page[-1]["id"])
        if len(page) < PAGE:
            break
    if not rows:
        raise SystemExit(f"no '{event}' rows returned: refusing to write an empty export")
    tmp = out.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
    tmp.replace(out)
    meta = {
        "event": event,
        "rows": len(rows),
        "first_id": rows[0]["id"],
        "last_id": rows[-1]["id"],
        "first_ts": rows[0]["ts"],
        "last_ts": rows[-1]["ts"],
        "sha256": sha256_file(out),
        "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "file": out.name,
    }
    out.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--event", default="shadow_match")
    args = parser.parse_args(argv)
    meta = export(args.event, signals_path(args.event))
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
