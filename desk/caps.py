"""Hard caps in a file the desk reads and never writes. Missing or malformed file = refuse (fail closed)."""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from pathlib import Path


class CapsViolation(Exception):
    pass


@dataclass(frozen=True)
class Caps:
    max_order_usd: float
    max_position_usd: float


def caps_path() -> Path:
    # Never a cwd-relative default: a stray caps.json elsewhere must not be read.
    return Path(os.environ.get("DESK_CAPS_FILE") or Path(__file__).resolve().parent.parent / "caps.json")


def load_caps(path: Path | None = None) -> Caps:
    p = path or caps_path()
    try:
        raw = json.loads(p.read_text())
        caps = Caps(float(raw["max_order_usd"]), float(raw["max_position_usd"]))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise CapsViolation(f"caps file unreadable ({p}): {type(exc).__name__}; orders refused") from exc
    if not all(math.isfinite(v) and v > 0 for v in (caps.max_order_usd, caps.max_position_usd)):
        raise CapsViolation("caps must be positive; orders refused")
    return caps


def check_order(caps: Caps, order_usd: float, current_position_usd: float = 0.0) -> None:
    if not (math.isfinite(order_usd) and math.isfinite(current_position_usd)) or order_usd <= 0 or current_position_usd < 0:
        raise CapsViolation("order and position values must be finite and non-negative")
    if order_usd > caps.max_order_usd:
        raise CapsViolation(f"order ${order_usd:,.0f} exceeds per-order cap ${caps.max_order_usd:,.0f}")
    if current_position_usd + order_usd > caps.max_position_usd:
        raise CapsViolation(
            f"position would reach ${current_position_usd + order_usd:,.0f}, cap ${caps.max_position_usd:,.0f}")
