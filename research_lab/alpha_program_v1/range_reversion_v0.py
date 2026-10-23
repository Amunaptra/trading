from __future__ import annotations

from dataclasses import dataclass


HYPOTHESIS_ID = "HYP-RANGE-REVERSION-0002-V0"
EXPERT_ID = "range_reversion_v0"
EXPERT_VERSION = "0.1.0"


@dataclass(frozen=True)
class RangeTrial:
    trial_id: str
    distance_atr: float
    rsi_extreme: float
    boundary_buffer_atr: float


def trials() -> list[RangeTrial]:
    return [
        RangeTrial(f"D{distance:.1f}_R{int(rsi)}_B{buffer:.2f}", distance, rsi, buffer)
        for distance in (1.5, 2.0)
        for rsi in (25.0, 30.0)
        for buffer in (0.25, 0.50)
    ]


PRIMARY_TRIAL_ID = "D2.0_R30_B0.25"

