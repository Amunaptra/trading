from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .dataset_panel import canonical_sha256, sha256_file


COST_MODEL_V1_SHA256 = (
    "27c971b8dafff3580082eab0a89c1cf5f4bd84f888c266c58167b36e09d81359"
)
FEE_RATE = 0.0005
SPREAD_BOUND = 0.0003
SLIPPAGE_BOUND = 0.0005
STRESS_MULTIPLIER = 1.5
NORMALIZED_PLANNED_NOTIONAL_USDT = 1.0
CADENCE_HISTORY_EVENTS = 20
MIN_CADENCE_EVENTS = 5


def verify_frozen_cost_contract(root: Path) -> dict[str, Any]:
    path = root / "docs/arch/contracts/CostModelV1.yaml"
    actual = sha256_file(path)
    if actual != COST_MODEL_V1_SHA256:
        raise RuntimeError(
            f"CostModelV1 hash drift: expected={COST_MODEL_V1_SHA256} actual={actual}"
        )
    return {
        "contract": "CostModelV1",
        "sha256": actual,
        "status": "PASS",
    }


def adapter_contract() -> dict[str, Any]:
    payload = {
        "schema_version": "CostModelHorizonAdapterV1",
        "base_contract_sha256": COST_MODEL_V1_SHA256,
        "fee_rate_per_side": FEE_RATE,
        "spread_bound_per_fill": SPREAD_BOUND,
        "slippage_bound_per_fill": SLIPPAGE_BOUND,
        "stress_multiplier": STRESS_MULTIPLIER,
        "funding_interval": "(entry_time,exit_time]",
        "coverage_rule": "rule_A_exclude_FIXED_HORIZON",
        "cadence": "per-symbol PIT 4h/8h",
        "mark_proxy": "last closed 1h close as-of funding event",
    }
    payload["contract_payload_sha256"] = canonical_sha256(payload)
    return payload


def infer_point_in_time_cadence(
    funding: pd.DataFrame,
    entry_time_ms: int,
) -> int | None:
    prior = funding.loc[
        funding["timestamp"] < entry_time_ms,
        "timestamp",
    ].to_numpy(dtype="int64")
    if len(prior) < MIN_CADENCE_EVENTS:
        return None
    prior = prior[-CADENCE_HISTORY_EVENTS:]
    intervals = [
        int(round((right - left) / 3_600_000))
        for left, right in zip(prior[:-1], prior[1:])
    ]
    valid = [interval for interval in intervals if interval in (4, 8)]
    if not valid:
        return None
    counts = Counter(valid)
    best_count = max(counts.values())
    tied = {cadence for cadence, count in counts.items() if count == best_count}
    for cadence in reversed(valid):
        if cadence in tied:
            return cadence
    return None


def expected_funding_timestamps(
    entry_time_ms: int,
    exit_time_ms: int,
    cadence_hours: int,
) -> list[int]:
    if exit_time_ms <= entry_time_ms:
        raise ValueError("exit_time must be strictly after entry_time")
    step = cadence_hours * 3_600_000
    first = ((entry_time_ms // step) + 1) * step
    if first > exit_time_ms:
        return []
    return list(range(first, exit_time_ms + 1, step))


def funding_coverage(
    funding: pd.DataFrame,
    entry_time_ms: int,
    exit_time_ms: int,
) -> dict[str, Any]:
    cadence = infer_point_in_time_cadence(funding, entry_time_ms)
    if cadence is None:
        return {
            "covered": False,
            "reason": "funding_cadence_unknown",
            "cadence_hours": None,
            "expected_timestamps": [],
            "missing_timestamps": [],
        }
    expected = expected_funding_timestamps(entry_time_ms, exit_time_ms, cadence)
    tolerance_ms = int((cadence / 8.0) * 3_600_000)
    observed = funding["timestamp"].to_numpy(dtype="int64")
    missing = [
        timestamp
        for timestamp in expected
        if not bool(np.any(np.abs(observed - timestamp) <= tolerance_ms))
    ]
    return {
        "covered": not missing,
        "reason": None if not missing else "funding_uncovered",
        "cadence_hours": cadence,
        "tolerance_ms": tolerance_ms,
        "expected_timestamps": expected,
        "missing_timestamps": missing,
    }


def last_closed_price(one_hour: pd.DataFrame, event_time_ms: int) -> float:
    close_times = one_hour["close_time"].to_numpy(dtype="int64")
    index = int(np.searchsorted(close_times, event_time_ms, side="right") - 1)
    if index < 0:
        raise ValueError(f"no closed 1h price at event {event_time_ms}")
    return float(one_hour.iloc[index]["close"])


def _adverse_entry(raw_price: float, side: str, multiplier: float) -> float:
    drag = multiplier * (SPREAD_BOUND + SLIPPAGE_BOUND)
    return raw_price * (1.0 + drag if side == "long" else 1.0 - drag)


def _adverse_exit(reference_price: float, side: str, multiplier: float) -> float:
    drag = multiplier * (SPREAD_BOUND + SLIPPAGE_BOUND)
    return reference_price * (1.0 - drag if side == "long" else 1.0 + drag)


def _costed_result(
    replay: dict[str, Any],
    funding: pd.DataFrame,
    one_hour: pd.DataFrame,
    multiplier: float,
) -> dict[str, float]:
    side = str(replay["side"])
    if side not in {"long", "short"}:
        raise ValueError(f"invalid side: {side}")
    raw_entry = float(replay["entry_ref_price"])
    quantity = NORMALIZED_PLANNED_NOTIONAL_USDT / raw_entry
    entry_fill = _adverse_entry(raw_entry, side, multiplier)
    exit_fill = _adverse_exit(float(replay["exit_ref_price"]), side, multiplier)
    fee_rate = FEE_RATE * multiplier
    fee_entry = entry_fill * quantity * fee_rate
    fee_exit = exit_fill * quantity * fee_rate
    if side == "long":
        gross = (exit_fill - entry_fill) * quantity
        position_sign = 1.0
    else:
        gross = (entry_fill - exit_fill) * quantity
        position_sign = -1.0
    held = funding[
        (funding["timestamp"] > int(replay["entry_time"]))
        & (funding["timestamp"] <= int(replay["exit_time"]))
    ]
    funding_cashflow = 0.0
    for _, event in held.iterrows():
        mark = last_closed_price(one_hour, int(event["timestamp"]))
        notional = mark * quantity
        funding_cashflow += (
            -position_sign * float(event["funding_rate"]) * notional
        )
    net = gross - fee_entry - fee_exit + funding_cashflow
    return {
        "normalized_planned_notional_usdt": NORMALIZED_PLANNED_NOTIONAL_USDT,
        "quantity_normalized": quantity,
        "entry_fill": entry_fill,
        "exit_fill": exit_fill,
        "directional_pnl_usdt": gross,
        "fee_entry_usdt": fee_entry,
        "fee_exit_usdt": fee_exit,
        "fee_total_usdt": fee_entry + fee_exit,
        "funding_usdt": funding_cashflow,
        "net_usdt": net,
    }


def apply_cost_model(
    replay: dict[str, Any],
    funding: pd.DataFrame,
    one_hour: pd.DataFrame,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    entry_time = int(replay["entry_time"])
    exit_time = int(replay["exit_time"])
    coverage = funding_coverage(funding, entry_time, exit_time)
    if not coverage["covered"]:
        return None, {
            "opportunity_id": replay["opportunity_id"],
            "symbol": replay["symbol"],
            "side": replay["side"],
            "timeframe": replay["timeframe"],
            "decision_time": replay["decision_time"],
            "entry_time": entry_time,
            "exit_time": exit_time,
            "reason": coverage["reason"],
            "cadence_hours": coverage["cadence_hours"],
            "expected_timestamps": coverage["expected_timestamps"],
            "missing_timestamps": coverage["missing_timestamps"],
        }
    return {
        **replay,
        "funding_coverage": coverage,
        "cost_model": "CostModelHorizonAdapterV1",
        "cost_model_contract": adapter_contract(),
        "cost": _costed_result(replay, funding, one_hour, 1.0),
        "cost_stress_1_5x": _costed_result(
            replay,
            funding,
            one_hour,
            STRESS_MULTIPLIER,
        ),
    }, None
