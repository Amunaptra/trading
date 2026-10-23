"""Offline-only magnitude feasibility audit."""

from __future__ import annotations

from datetime import datetime, timezone


HARNESS_VERSION = "magnitude_feasibility_v1_1.0.0"
STAMP = "NOT_PROMOTION_ELIGIBLE"
DATA_START_MS = int(datetime(2026, 2, 11, tzinfo=timezone.utc).timestamp() * 1000)
AS_OF_EXCLUSIVE_MS = int(
    datetime(2026, 7, 27, tzinfo=timezone.utc).timestamp() * 1000
)
PLANNED_NOTIONAL_USDT = 200.0
TARGET_NET_USDT = 1.0
LOSS_BARRIER_NET_USDT = -1.0

