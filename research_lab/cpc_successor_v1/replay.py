"""Bounded, no-network replay for the CPC successor decision contract."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from .decision import evaluate_setup


REPLAY_SCHEMA = "CPCSuccessorBoundedReplayV1"


def _bucket() -> dict[str, Any]:
    return {
        "observations": 0,
        "ready_for_bounded_replay": 0,
        "wait_retrace": 0,
        "rejected": 0,
        "unavailable": 0,
    }


def evaluate_snapshots(
    snapshots: Iterable[Mapping[str, Any]], policy: Mapping[str, Any]
) -> dict[str, Any]:
    """Classify already-frozen snapshots; never fetch or infer missing data."""
    ordered = sorted(
        snapshots,
        key=lambda row: (int(row.get("decision_time") or 0), str(row.get("symbol") or "")),
    )
    decisions: list[dict[str, Any]] = []
    counts = _bucket()
    by_side: dict[str, dict[str, Any]] = defaultdict(_bucket)
    by_timing: dict[str, dict[str, Any]] = defaultdict(_bucket)
    reason_counts: dict[str, int] = defaultdict(int)

    status_key = {
        "READY_FOR_BOUNDED_REPLAY": "ready_for_bounded_replay",
        "WAIT_RETRACE": "wait_retrace",
        "REJECTED": "rejected",
        "UNAVAILABLE": "unavailable",
    }
    for snapshot in ordered:
        decision = evaluate_setup(snapshot, policy)
        decisions.append(decision)
        key = status_key[decision["status"]]
        side = str(decision.get("side") or "UNAVAILABLE").upper()
        timing = str(decision.get("timing_state") or "UNAVAILABLE").upper()
        for bucket in (counts, by_side[side], by_timing[timing]):
            bucket["observations"] += 1
            bucket[key] += 1
        for reason in decision.get("reason_codes") or ():
            reason_counts[str(reason)] += 1

    body = {
        "schema_version": REPLAY_SCHEMA,
        "policy_id": policy.get("policy_id"),
        "mode": "BOUNDED_REPLAY_ONLY",
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "input_order": "decision_time_then_symbol",
        "counts": counts,
        "by_side": dict(sorted(by_side.items())),
        "by_timing_state": dict(sorted(by_timing.items())),
        "reason_counts": dict(sorted(reason_counts.items())),
        "decisions": decisions,
    }
    return body


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError(f"line_{line_number}_not_object")
            rows.append(value)
    return rows
