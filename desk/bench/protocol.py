"""Protocols, locks and receipts.

A protocol is one JSON file that states a hypothesis and exactly how it will be
scored. Its hash is locked the first time it is registered or run. After that
the runner refuses the file if a single character of meaning changed: a new
idea, or a changed rule, is a new protocol with a new id.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from desk import atomic

REQUIRED_KEYS = (
    "id",
    "mechanism",
    "signal_source",
    "universe",
    "data",
    "entry",
    "exit",
    "costs",
    "benchmarks",
    "primary_metric",
    "gate",
)
_ID_OK = re.compile(r"^[A-Za-z0-9._-]+$")
SEGMENTS = ("exploratory", "holdout")


class ProtocolError(Exception):
    """The protocol file is unusable (missing fields, bad segment)."""


class ProtocolChanged(ProtocolError):
    """The protocol no longer matches the hash locked at its first run."""


class HoldoutSpent(ProtocolError):
    """This protocol's holdout has already been opened once."""


@dataclass(frozen=True)
class Protocol:
    id: str
    doc: dict[str, Any]
    sha256: str
    path: Path


def canonical_hash(doc: dict[str, Any]) -> str:
    """Hash of the protocol's meaning: key order and whitespace do not count."""
    blob = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def load_protocol(path: Path) -> Protocol:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProtocolError(f"{path.name} is not valid JSON: {exc}") from exc
    if not isinstance(doc, dict):
        raise ProtocolError(f"{path.name} must be a JSON object")
    missing = [k for k in REQUIRED_KEYS if k not in doc]
    if missing:
        raise ProtocolError(f"{path.name} is missing required fields: {', '.join(missing)}")
    data = doc["data"]
    if not isinstance(data, dict) or any(seg not in data for seg in SEGMENTS):
        raise ProtocolError(f"{path.name} must say which data is exploratory and which is holdout")
    if not _ID_OK.match(str(doc["id"])) or ".." in str(doc["id"]):
        raise ProtocolError(f"{path.name}: id must match [A-Za-z0-9._-]+ (no path parts)")
    ex, ho = data["exploratory"], data["holdout"]
    if not ex.get("end") or not ho.get("start") or str(ex["end"]) >= str(ho["start"]):
        raise ProtocolError(f"{path.name}: exploratory must have an end date before the holdout start (no overlap)")
    return Protocol(id=str(doc["id"]), doc=doc, sha256=canonical_hash(doc), path=path)


def _read_locks(locks_file: Path) -> dict[str, dict[str, str]]:
    if not locks_file.exists():
        return {}
    return json.loads(locks_file.read_text(encoding="utf-8"))


def register(protocol: Protocol, locks_file: Path, *, now: datetime | None = None) -> dict[str, str]:
    """Lock the protocol's hash. Same hash again is a no-op; a different one is refused."""
    locks = _read_locks(locks_file)
    held = locks.get(protocol.id)
    if held is not None:
        if held["sha256"] != protocol.sha256:
            raise ProtocolChanged(
                f"protocol '{protocol.id}' was locked as {held['sha256'][:12]} on {held['registered_at']} "
                f"and the file now hashes to {protocol.sha256[:12]}. Rules cannot change after the first "
                "run: copy it to a new id (for example -v2) and register that."
            )
        return held
    entry = {
        "sha256": protocol.sha256,
        "registered_at": (now or datetime.now(UTC)).isoformat(timespec="seconds"),
        "file": protocol.path.name,
    }
    locks[protocol.id] = entry
    atomic.write_json_atomic(locks_file, locks)
    return entry


def prior_receipts(protocol_id: str, receipts_dir: Path) -> list[dict[str, Any]]:
    out = []
    if not receipts_dir.exists():
        return out
    for path in sorted(receipts_dir.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("protocol_id") == protocol_id:
            out.append(doc)
    return out


def _holdout_claim_path(protocol_id: str, receipts_dir: Path) -> Path:
    return receipts_dir / f"{protocol_id}__holdout-opened.json"


def holdout_spent(protocol_id: str, receipts_dir: Path) -> bool:
    """True once the holdout has been opened: a claim file or any holdout receipt."""
    if _holdout_claim_path(protocol_id, receipts_dir).exists():
        return True
    return any(r.get("segment") == "holdout" for r in prior_receipts(protocol_id, receipts_dir))


def check_segment(protocol: Protocol, segment: str, receipts_dir: Path) -> None:
    if segment not in SEGMENTS:
        raise ProtocolError(f"segment must be one of {SEGMENTS}, got '{segment}'")
    if segment == "holdout" and holdout_spent(protocol.id, receipts_dir):
        raise HoldoutSpent(
            f"the holdout for '{protocol.id}' was already opened. A holdout is looked at once; "
            "a second look is a new protocol on new data."
        )


def claim_holdout(protocol: Protocol, receipts_dir: Path, *, now: datetime | None = None) -> Path:
    """Mark the holdout as opened BEFORE it is scored. Exclusive create: only one run can win.

    The claim stands even if the run then fails, so a crash cannot buy a second look.
    """
    if holdout_spent(protocol.id, receipts_dir):
        raise HoldoutSpent(f"the holdout for '{protocol.id}' was already opened.")
    receipts_dir.mkdir(parents=True, exist_ok=True)
    path = _holdout_claim_path(protocol.id, receipts_dir)
    claim = {
        "protocol_id": protocol.id,
        "protocol_sha256": protocol.sha256,
        "segment": "holdout",
        "claim": True,
        "opened_at": (now or datetime.now(UTC)).isoformat(timespec="seconds"),
    }
    try:
        with path.open("x", encoding="utf-8") as fh:
            fh.write(json.dumps(claim, indent=2, sort_keys=True) + "\n")
    except FileExistsError:
        raise HoldoutSpent(f"the holdout for '{protocol.id}' was already opened.") from None
    return path


def segment_bounds(protocol: Protocol, segment: str) -> tuple[str, str | None]:
    seg = protocol.doc["data"][segment]
    return str(seg["start"]), (str(seg["end"]) if seg.get("end") else None)


def write_receipt(receipt: dict[str, Any], receipts_dir: Path, *, now: datetime | None = None) -> Path:
    """One file per run, never overwritten."""
    receipts_dir.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%SZ")
    path = receipts_dir / f"{receipt['protocol_id']}__{stamp}.json"
    n = 1
    while path.exists():
        n += 1
        path = receipts_dir / f"{receipt['protocol_id']}__{stamp}-{n}.json"
    atomic.write_json_atomic(path, receipt)
    return path


def source_hash(bench_dir: Path, extra: tuple[Path, ...] = ()) -> str:
    """Hash of the bench's own code plus any extra files (the rule code it scores), so a receipt names
    exactly the code that produced it."""
    digest = hashlib.sha256()
    for path in sorted(bench_dir.glob("*.py")) + sorted(extra):
        digest.update(path.name.encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()
