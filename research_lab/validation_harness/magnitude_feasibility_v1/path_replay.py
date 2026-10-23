from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from research_lab.validation_harness.alpha_discovery_v1.cost_horizon_adapter import (
    FEE_RATE,
    SLIPPAGE_BOUND,
    SPREAD_BOUND,
    funding_coverage,
    last_closed_price,
)

from . import LOSS_BARRIER_NET_USDT, PLANNED_NOTIONAL_USDT, TARGET_NET_USDT


def _fill_net(
    raw_entry: float,
    exit_ref: float,
    side: str,
    funding_usdt: float,
    multiplier: float = 1.0,
) -> dict[str, float]:
    drag = multiplier * (SPREAD_BOUND + SLIPPAGE_BOUND)
    fee_rate = multiplier * FEE_RATE
    quantity = PLANNED_NOTIONAL_USDT / raw_entry
    entry_fill = raw_entry * (1.0 + drag if side == "long" else 1.0 - drag)
    exit_fill = exit_ref * (1.0 - drag if side == "long" else 1.0 + drag)
    directional = (
        (exit_fill - entry_fill) * quantity
        if side == "long"
        else (entry_fill - exit_fill) * quantity
    )
    fees = quantity * fee_rate * (entry_fill + exit_fill)
    return {
        "entry_fill": entry_fill,
        "exit_fill": exit_fill,
        "directional_pnl_usdt": directional,
        "fee_total_usdt": fees,
        "funding_usdt": funding_usdt,
        "net_usdt": directional - fees + funding_usdt,
    }


def _funding_cashflows(
    funding: pd.DataFrame,
    one_hour: pd.DataFrame,
    entry_time: int,
    through_time: int,
    raw_entry: float,
    side: str,
) -> list[float]:
    held = funding[
        (funding["timestamp"] > entry_time)
        & (funding["timestamp"] <= through_time)
    ]
    quantity = PLANNED_NOTIONAL_USDT / raw_entry
    position_sign = 1.0 if side == "long" else -1.0
    return [
        -position_sign
        * float(event["funding_rate"])
        * last_closed_price(one_hour, int(event["timestamp"]))
        * quantity
        for _, event in held.iterrows()
    ]


def _barrier_reference_price(
    raw_entry: float,
    side: str,
    target_net: float,
    passage_funding: float,
) -> float:
    drag = SPREAD_BOUND + SLIPPAGE_BOUND
    fee = FEE_RATE
    quantity = PLANNED_NOTIONAL_USDT / raw_entry
    if side == "long":
        entry_fill = raw_entry * (1.0 + drag)
        return (
            (target_net - passage_funding) / quantity
            + entry_fill * (1.0 + fee)
        ) / ((1.0 - drag) * (1.0 - fee))
    entry_fill = raw_entry * (1.0 - drag)
    return (
        entry_fill * (1.0 - fee)
        - (target_net - passage_funding) / quantity
    ) / ((1.0 + drag) * (1.0 + fee))


def _validate_path(path: pd.DataFrame, entry_time: int, bar_ms: int) -> bool:
    if len(path) != 4:
        return False
    opens = path["open_time"].to_numpy(dtype="int64")
    closes = path["close_time"].to_numpy(dtype="int64")
    if int(opens[0]) != entry_time:
        return False
    if not np.all(np.diff(opens) == bar_ms):
        return False
    if np.any(closes <= opens):
        return False
    required = path[["open", "high", "low", "close"]].to_numpy(dtype="float64")
    return bool(np.isfinite(required).all() and (required > 0).all())


def replay_side(
    *,
    symbol: str,
    side: str,
    decision_time: int,
    path: pd.DataFrame,
    funding: pd.DataFrame,
    one_hour: pd.DataFrame,
    bar_ms: int,
) -> tuple[dict[str, Any] | None, str | None]:
    if side not in {"long", "short"}:
        raise ValueError(f"invalid side: {side}")
    entry_time = decision_time + 1
    if not _validate_path(path, entry_time, bar_ms):
        return None, "path_gap_or_invalid"
    exit_time = int(path.iloc[-1]["close_time"])
    coverage = funding_coverage(funding, entry_time, exit_time)
    if not coverage["covered"]:
        return None, str(coverage["reason"])

    raw_entry = float(path.iloc[0]["open"])
    entry_cost_net = _fill_net(raw_entry, raw_entry, side, 0.0)["net_usdt"]
    mfe = entry_cost_net
    mae = entry_cost_net
    outcome = "timeout"
    exit_bar = 4
    exit_ref = float(path.iloc[-1]["close"])
    exit_time_actual = exit_time
    full_funding = 0.0

    for bar_number, (_, bar) in enumerate(path.iterrows(), start=1):
        through = int(bar["close_time"])
        cashflows = _funding_cashflows(
            funding, one_hour, entry_time, through, raw_entry, side
        )
        passage_funding = float(sum(min(value, 0.0) for value in cashflows))
        favorable_ref = float(bar["high"] if side == "long" else bar["low"])
        adverse_ref = float(bar["low"] if side == "long" else bar["high"])
        favorable_net = _fill_net(
            raw_entry, favorable_ref, side, passage_funding
        )["net_usdt"]
        adverse_net = _fill_net(
            raw_entry, adverse_ref, side, passage_funding
        )["net_usdt"]
        target_hit = favorable_net >= TARGET_NET_USDT
        loss_hit = adverse_net <= LOSS_BARRIER_NET_USDT
        if loss_hit:
            mae = min(mae, LOSS_BARRIER_NET_USDT)
            outcome = "loss_first"
            exit_ref = _barrier_reference_price(
                raw_entry, side, LOSS_BARRIER_NET_USDT, passage_funding
            )
            exit_bar = bar_number
            exit_time_actual = through
            break
        if target_hit:
            mfe = max(mfe, TARGET_NET_USDT)
            outcome = "target_first"
            exit_ref = _barrier_reference_price(
                raw_entry, side, TARGET_NET_USDT, passage_funding
            )
            exit_bar = bar_number
            exit_time_actual = through
            break
        if not target_hit and not loss_hit:
            mfe = max(mfe, favorable_net)
            mae = min(mae, adverse_net)
            continue

    actual_cashflows = _funding_cashflows(
        funding, one_hour, entry_time, exit_time_actual, raw_entry, side
    )
    conservative_funding = float(sum(min(value, 0.0) for value in actual_cashflows))
    base = _fill_net(raw_entry, exit_ref, side, conservative_funding)
    stress = _fill_net(raw_entry, exit_ref, side, conservative_funding, 1.5)
    return {
        "symbol": symbol,
        "side": side,
        "decision_time": decision_time,
        "entry_time": entry_time,
        "exit_time": exit_time_actual,
        "exit_bar": exit_bar,
        "raw_entry": raw_entry,
        "exit_ref": exit_ref,
        "outcome": outcome,
        "target_first": outcome == "target_first",
        "loss_first": outcome == "loss_first",
        "timeout": outcome == "timeout",
        "mfe_net_usdt": float(mfe),
        "mae_net_usdt": float(mae),
        "mfe_fraction_notional": float(mfe / PLANNED_NOTIONAL_USDT),
        "mae_fraction_notional": float(mae / PLANNED_NOTIONAL_USDT),
        "cost": base,
        "cost_stress_1_5x": stress,
        "funding_coverage": coverage,
    }, None
