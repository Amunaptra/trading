"""Causal LONG-only event/campaign adapter for sealed B4 RSR mechanics.

The B3 transform and campaign mechanics are reused directly.  B4 changes
only eligibility: positive shocks/SHORT campaigns do not exist in B4.
No partition loader or confirmatory runner is provided here.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from .engine_b3 import compute_rsr_event_frame, replay_campaign

B4_VARIANT = "RSR_LONG_CONFIRMATORY"


def compute_b4_event_frame(feature_frame: pd.DataFrame) -> pd.DataFrame:
    events = compute_rsr_event_frame(feature_frame).copy()
    events["b4.long_confirmatory_eligible"] = (
        events["rsr.primary_eligible"].astype(bool) & events["rsr.side"].eq(1)
    )
    return events


def replay_symbol(symbol: str, feature_frame: pd.DataFrame) -> dict[str, Any]:
    # compute_rsr_event_frame validates and applies the same deterministic sort.
    events = compute_b4_event_frame(feature_frame)
    frame = feature_frame.sort_values(["close_time", "open_time"]).reset_index(drop=True).copy()
    eligible = events["b4.long_confirmatory_eligible"].astype(bool)
    campaigns: list[dict[str, Any]] = []
    target_reached_before_entry = 0
    ignored_overlap = 0
    decision_index = 0

    while decision_index < len(frame) - 1:
        if not bool(eligible.iloc[decision_index]):
            decision_index += 1
            continue
        target_price = float(frame.iloc[decision_index - 1]["close"])
        campaign = replay_campaign(
            frame,
            decision_index=decision_index,
            side=1,
            decision_atr=float(frame.iloc[decision_index]["vol.atr.1h.14"]),
            target_price=target_price,
        )
        if campaign is None:
            target_reached_before_entry += 1
            decision_index += 1
            continue
        campaign["symbol"] = symbol
        campaign["variant"] = B4_VARIANT
        campaign["hypothesis_origin"] = "POST_HOC_FROM_B3_DEVELOPMENT_SIDE_DECOMPOSITION"
        campaigns.append(campaign)
        exit_index = int(campaign["exit_index"])
        if exit_index > decision_index:
            ignored_overlap += int(eligible.iloc[decision_index + 1 : exit_index + 1].sum())
        decision_index = max(decision_index + 1, exit_index)

    return {
        "symbol": symbol,
        "variant": B4_VARIANT,
        "campaigns": campaigns,
        "event_count": int(eligible.sum()),
        "canonical_shock_overlap_event_count": int(
            (eligible & frame["shock.state"].astype(bool)).sum()
        ),
        "target_reached_before_entry": target_reached_before_entry,
        "ignored_overlap": ignored_overlap,
        "no_next_open": int(bool(eligible.iloc[-1])) if len(eligible) else 0,
    }
