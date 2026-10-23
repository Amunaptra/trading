from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from . import TIMEFRAMES


def is_on_independence_grid(decision_time_ms: int, timeframe: str) -> bool:
    contract = TIMEFRAMES[timeframe]
    return (int(decision_time_ms) + 1) % contract.holding_ms == 0


def thin_to_independence_grid(
    rows: Iterable[dict[str, Any]],
    timeframe: str,
) -> list[dict[str, Any]]:
    return [
        row
        for row in rows
        if is_on_independence_grid(int(row["decision_time"]), timeframe)
    ]


def raw_candidate_density(
    rows: Iterable[dict[str, Any]],
) -> dict[str, float | int | None]:
    materialized = list(rows)
    days = {
        int(row["decision_time"]) // 86_400_000
        for row in materialized
    }
    return {
        "candidate_count": len(materialized),
        "utc_days": len(days),
        "candidates_per_utc_day": (
            len(materialized) / len(days) if days else None
        ),
    }
