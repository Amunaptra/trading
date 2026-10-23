"""Offline-only primitives for Alpha Discovery V1."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


HARNESS_VERSION = "alpha_discovery_v1_stage0_1.0.0"
NOT_PROMOTION_ELIGIBLE = "NOT_PROMOTION_ELIGIBLE"
DISCOVERY_AS_OF_EXCLUSIVE = "2026-07-27T00:00:00Z"
DISCOVERY_AS_OF_EXCLUSIVE_MS = int(
    datetime.fromisoformat(DISCOVERY_AS_OF_EXCLUSIVE.replace("Z", "+00:00")).timestamp()
    * 1000
)
MIN_MEMBERSHIP_1H_BARS = 2160
MIN_CROSS_SECTION_SYMBOLS = 50


@dataclass(frozen=True)
class TimeframeContract:
    name: str
    bar_ms: int
    holding_bars: int = 4

    @property
    def holding_ms(self) -> int:
        return self.bar_ms * self.holding_bars


TIMEFRAMES = {
    "15m": TimeframeContract("15m", 15 * 60 * 1000),
    "1h": TimeframeContract("1h", 60 * 60 * 1000),
    "4h": TimeframeContract("4h", 4 * 60 * 60 * 1000),
}


def utc_iso(timestamp_ms: int) -> str:
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc).isoformat()
