"""Development/Validation/Holdout partition contract for this lab.

The boundary dates and the 60/20/20 chronological day-split formula are
reused verbatim from the already-sealed ``TrendV0DatasetSealV1`` partition
contract (``research_lab/alpha_program_v1/seal_trend_v0_dataset.py::partition_plan``,
sealed result recorded in
``docs/arch/alpha_program_v1/TrendV0DatasetSealResultV1.md``: dataset seal
payload SHA-256 ``c522f9b7ff340cbc0c6601c6af0b4459ef5277aaa07a7163bbabee5f1af0efe1``).
That contract already covers the same core-10 universe and the same 1h
timeframe, so it is authoritative and compatible for this lab: reusing it
avoids inventing a second, unrelated partition boundary for the same data.

This module intentionally does not import that module directly: each
validation_harness submodule stays a self-contained bounded unit (the
existing pattern in this package), so the formula is reproduced here and
pinned by a golden test asserting it reproduces TrendV0's published
328/109/109-day split exactly.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

START = datetime(2025, 2, 1, tzinfo=timezone.utc)
END_EXCLUSIVE = datetime(2026, 8, 1, tzinfo=timezone.utc)

DEVELOPMENT = "DEVELOPMENT"
VALIDATION = "VALIDATION"
HOLDOUT = "HOLDOUT"


def partition_plan(start: datetime = START, end_exclusive: datetime = END_EXCLUSIVE) -> dict[str, Any]:
    total_days = (end_exclusive - start).days
    development_days = round(total_days * 0.60)
    validation_days = round(total_days * 0.20)
    holdout_days = total_days - development_days - validation_days
    development_end = start + timedelta(days=development_days)
    validation_end = development_end + timedelta(days=validation_days)
    return {
        "total_days": total_days,
        "development": {
            "start_inclusive": start.isoformat(),
            "end_exclusive": development_end.isoformat(),
            "days": development_days,
            "state": "OPEN_FOR_DEVELOPMENT_ONLY",
        },
        "validation": {
            "start_inclusive": development_end.isoformat(),
            "end_exclusive": validation_end.isoformat(),
            "days": validation_days,
            "state": "CLOSED_UNTIL_EXPLICIT_LATER_ACTION",
        },
        "holdout": {
            "start_inclusive": validation_end.isoformat(),
            "end_exclusive": end_exclusive.isoformat(),
            "days": holdout_days,
            "state": "UNTOUCHED_CLOSED",
        },
        "reused_from": {
            "schema_version": "TrendV0DatasetSealV1",
            "dataset_seal_payload_sha256": "c522f9b7ff340cbc0c6601c6af0b4459ef5277aaa07a7163bbabee5f1af0efe1",
            "source": "docs/arch/alpha_program_v1/TrendV0DatasetSealResultV1.md",
        },
    }


class PartitionAccessError(RuntimeError):
    """Raised when a caller requests Validation/Holdout data without explicit later action."""


def require_development_window(
    start_inclusive: str,
    end_exclusive: str,
    *,
    allow_validation: bool = False,
    allow_holdout: bool = False,
) -> None:
    """Fail closed unless the requested window is entirely inside Development.

    ``allow_validation``/``allow_holdout`` exist only so a future, explicit,
    separately-reviewed action can widen access; neither is set anywhere in
    this lab today.
    """

    plan = partition_plan()
    dev_start = datetime.fromisoformat(plan["development"]["start_inclusive"])
    dev_end = datetime.fromisoformat(plan["development"]["end_exclusive"])
    requested_start = datetime.fromisoformat(start_inclusive)
    requested_end = datetime.fromisoformat(end_exclusive)
    if requested_start >= dev_start and requested_end <= dev_end:
        return
    if allow_validation or allow_holdout:
        return
    raise PartitionAccessError(
        f"requested window [{start_inclusive}, {end_exclusive}) is not contained in "
        f"Development [{plan['development']['start_inclusive']}, {plan['development']['end_exclusive']}); "
        "Validation/Holdout access requires an explicit later action, not a default argument"
    )
