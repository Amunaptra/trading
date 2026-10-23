from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

from research_lab.validation_harness.alpha_discovery_v1.feature_panel import (
    build_cross_section_panel,
    build_symbol_features,
)
from research_lab.validation_harness.common.regime import asof_regime
from research_lab.validation_harness.common.strategy import (
    Candidate,
    UniverseCandidateBatch,
    UniverseInputs,
)


ONE_HOUR_MS = 3_600_000
COOLDOWN_MS = 24 * ONE_HOUR_MS


def _ms(value: str) -> int:
    return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)


FOLDS = {
    "A": (_ms("2026-06-09T00:00:00Z"), _ms("2026-06-20T00:00:00Z")),
    "B": (_ms("2026-06-24T00:00:00Z"), _ms("2026-07-08T00:00:00Z")),
    "C": (_ms("2026-07-12T00:00:00Z"), _ms("2026-07-25T00:00:00Z")),
}


def split_for_time(decision_time: int) -> str | None:
    for name, (start, end) in FOLDS.items():
        if start <= decision_time < end:
            return name
    return None


def _opportunity_id(
    symbol: str,
    side: str,
    decision_time: int,
    namespace: str = "primary",
) -> str:
    payload = (
        "coordinated_participation_continuation_v1|"
        f"{namespace}|{symbol}|{side}|{decision_time}"
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def _source_continuity(frame: pd.DataFrame) -> pd.Series:
    return (
        frame["regular_25"].eq(True)
        & frame["btc_regular_13"].eq(True)
        & frame["btc_exact_bar"].eq(True)
        & frame["regular_49"].eq(True)
        & frame["regular_5"].eq(True)
        & frame["oi_regular_6h"].eq(True)
        & frame["quote_volume"].gt(0.0)
        & frame["oi_asof_age_ms"].le(30 * 60 * 1000)
        & frame["funding_asof_age_ms"].le(9 * 60 * 60 * 1000)
    )


def _eligible_panel(panel: pd.DataFrame) -> pd.DataFrame:
    frame = panel.copy()
    frame["momentum_rank"] = frame[
        [
            "multi_horizon_momentum_rank",
            "relative_btc_12_rank",
            "relative_universe_12_rank",
        ]
    ].mean(axis=1, skipna=False)
    frame["taker_flow_rank"] = frame[
        ["taker_imbalance_rank", "taker_imbalance_change_rank"]
    ].mean(axis=1, skipna=False)
    frame["participation_rank_mean"] = frame[
        ["quote_volume_log_rank", "quote_volume_z48_rank", "trade_count_z48_rank"]
    ].mean(axis=1, skipna=False)
    frame["participation_unit_rank"] = (frame["participation_rank_mean"] + 1.0) / 2.0
    frame["side_sign"] = np.sign(frame["momentum_rank"])
    frame["signed_taker"] = frame["side_sign"] * frame["taker_flow_rank"]
    frame["funding_crowded"] = (
        frame["funding_z30"].abs().ge(2.0)
        & np.sign(frame["funding_z30"]).eq(frame["side_sign"])
    )
    required = [
        "momentum_rank",
        "taker_flow_rank",
        "participation_unit_rank",
        "oi_change_6h",
        "oi_change_6h_z30_rank",
        "funding_z30",
        "atr14",
    ]
    defined = frame[required].notna().all(axis=1)
    continuity = _source_continuity(frame)
    eligible = frame[
        defined
        & continuity
        & frame["side_sign"].ne(0.0)
        & frame["momentum_rank"].abs().ge(0.80)
        & frame["signed_taker"].ge(0.50)
        & frame["participation_unit_rank"].ge(0.75)
        & frame["oi_change_6h"].gt(0.0)
        & frame["oi_change_6h_z30_rank"].ge(0.50)
        & ~frame["funding_crowded"]
    ].copy()
    eligible["selector_score"] = pd.concat(
        [
            eligible["momentum_rank"].abs(),
            eligible["signed_taker"],
            2.0 * eligible["participation_unit_rank"] - 1.0,
            eligible["oi_change_6h_z30_rank"],
        ],
        axis=1,
    ).min(axis=1)
    return eligible


def _top1_then_cooldown(eligible: pd.DataFrame) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    ordered = eligible.sort_values(
        ["decision_time", "selector_score", "symbol"],
        ascending=[True, False, True],
        kind="mergesort",
    )
    top1 = ordered.drop_duplicates("decision_time", keep="first")
    kept: list[int] = []
    exclusions: list[dict[str, Any]] = []
    last_by_symbol: dict[str, int] = {}
    for index, row in top1.sort_values(["decision_time", "symbol"]).iterrows():
        symbol = str(row["symbol"])
        decision_time = int(row["decision_time"])
        previous = last_by_symbol.get(symbol)
        if previous is not None and decision_time < previous + COOLDOWN_MS:
            exclusions.append({
                "symbol": symbol,
                "decision_time": decision_time,
                "reason": "fixed_24h_overlap",
            })
            continue
        kept.append(index)
        last_by_symbol[symbol] = decision_time
    return top1.loc[kept].sort_values(["decision_time", "symbol"]), exclusions


def _per_symbol_cooldown(frame: pd.DataFrame) -> pd.DataFrame:
    kept: list[int] = []
    last_by_symbol: dict[str, int] = {}
    for index, row in frame.sort_values(["decision_time", "symbol"]).iterrows():
        symbol = str(row["symbol"])
        decision_time = int(row["decision_time"])
        previous = last_by_symbol.get(symbol)
        if previous is not None and decision_time < previous + COOLDOWN_MS:
            continue
        kept.append(index)
        last_by_symbol[symbol] = decision_time
    return frame.loc[kept].sort_values(["decision_time", "symbol"])


def _rows_to_candidates(
    rows: pd.DataFrame,
    inputs: UniverseInputs,
    *,
    namespace: str,
) -> tuple[list[Candidate], list[dict[str, Any]]]:
    candidates: list[Candidate] = []
    exclusions: list[dict[str, Any]] = []
    for _, row in rows.iterrows():
        symbol = str(row["symbol"])
        decision_time = int(row["decision_time"])
        split = split_for_time(decision_time)
        if split is None:
            continue
        side_sign = float(row["side_sign"])
        side = "long" if side_sign > 0 else "short"
        one_hour = inputs.symbols[symbol].bars_by_tf["1h"]
        open_times = one_hour["open_time"].to_numpy(dtype="int64")
        entry_index = int(np.searchsorted(open_times, decision_time, side="right"))
        if entry_index >= len(one_hour):
            exclusions.append({
                "symbol": symbol,
                "decision_time": decision_time,
                "split": split,
                "reason": "entry_unobservable",
                "cohort": namespace,
            })
            continue
        entry_time = int(one_hour.iloc[entry_index]["open_time"])
        entry_price = float(one_hour.iloc[entry_index]["open"])
        risk_r = 1.25 * float(row["atr14"])
        if not np.isfinite(risk_r) or risk_r <= 0.0:
            exclusions.append({
                "symbol": symbol,
                "decision_time": decision_time,
                "split": split,
                "reason": "risk_undefined",
                "cohort": namespace,
            })
            continue
        stop_price = entry_price - risk_r if side == "long" else entry_price + risk_r
        candidates.append(Candidate(
            symbol=symbol,
            side=side,
            decision_time=decision_time,
            entry_time=entry_time,
            entry_index=entry_index,
            entry_price=entry_price,
            stop_price=stop_price,
            risk_r=risk_r,
            split=split,
            market_regime=asof_regime(inputs.regimes, decision_time),
            opportunity_id=_opportunity_id(symbol, side, decision_time, namespace),
            meta={
                "cohort": namespace,
                "selector_score": float(row.get("selector_score", abs(row["momentum_rank"]))),
                "momentum_rank": float(row["momentum_rank"]),
                "taker_flow_rank": (
                    float(row["taker_flow_rank"])
                    if pd.notna(row.get("taker_flow_rank"))
                    else None
                ),
                "participation_unit_rank": (
                    float(row["participation_unit_rank"])
                    if pd.notna(row.get("participation_unit_rank"))
                    else None
                ),
                "oi_change_6h": (
                    float(row["oi_change_6h"])
                    if pd.notna(row.get("oi_change_6h"))
                    else None
                ),
                "oi_change_6h_z30_rank": (
                    float(row["oi_change_6h_z30_rank"])
                    if pd.notna(row.get("oi_change_6h_z30_rank"))
                    else None
                ),
                "funding_z30": (
                    float(row["funding_z30"])
                    if pd.notna(row.get("funding_z30"))
                    else None
                ),
            },
        ))
    return candidates, exclusions


class CoordinatedParticipationContinuationStrategy:
    strategy_id = "coordinated_participation_continuation_v1"
    seal_id = "coordinated_participation_continuation_v1_v1"
    required_timeframes = ("1h",)

    def generate_universe_candidates(self, inputs: UniverseInputs) -> UniverseCandidateBatch:
        btc_1h = inputs.btc_bars_by_tf["1h"]
        symbol_frames: dict[str, pd.DataFrame] = {}
        for symbol, source in inputs.symbols.items():
            symbol_frames[symbol] = build_symbol_features(
                symbol,
                "1h",
                source.bars_by_tf["1h"],
                btc_1h,
                source.open_interest,
                source.funding,
                source.membership_start_ms,
            )
        panel, _, capacity_exclusions = build_cross_section_panel(symbol_frames)
        eligible = _eligible_panel(panel)
        selected, cooldown_exclusions = _top1_then_cooldown(eligible)

        capacity_events: list[dict[str, Any]] = []
        for _, row in selected.iterrows():
            symbol = str(row["symbol"])
            side = "long" if float(row["side_sign"]) > 0 else "short"
            decision_time = int(row["decision_time"])
            capacity_events.append({
                "symbol": symbol,
                "side": side,
                "decision_time": decision_time,
                "split": split_for_time(decision_time),
                "market_regime": asof_regime(inputs.regimes, decision_time),
                "selector_score": float(row["selector_score"]),
            })
        candidates, conversion_exclusions = _rows_to_candidates(
            selected,
            inputs,
            namespace="primary",
        )

        baseline_pool = panel.copy()
        baseline_pool["momentum_rank"] = baseline_pool[
            [
                "multi_horizon_momentum_rank",
                "relative_btc_12_rank",
                "relative_universe_12_rank",
            ]
        ].mean(axis=1, skipna=False)
        baseline_pool["side_sign"] = np.sign(baseline_pool["momentum_rank"])
        baseline_pool = baseline_pool[
            baseline_pool[["momentum_rank", "atr14"]].notna().all(axis=1)
            & _source_continuity(baseline_pool)
            & baseline_pool["side_sign"].ne(0.0)
            & baseline_pool["momentum_rank"].abs().ge(0.80)
            & baseline_pool["decision_time"].map(split_for_time).notna()
        ].copy()
        baseline_pool["selector_score"] = baseline_pool["momentum_rank"].abs()
        baseline_pool = _per_symbol_cooldown(baseline_pool)
        all_momentum, baseline_exclusions = _rows_to_candidates(
            baseline_pool,
            inputs,
            namespace="all_momentum_threshold",
        )
        primary_side_counts = {
            side: sum(candidate.side == side for candidate in candidates)
            for side in ("long", "short")
        }
        random_candidates: list[Candidate] = []
        for side in ("long", "short"):
            side_pool = [candidate for candidate in all_momentum if candidate.side == side]
            side_pool.sort(
                key=lambda candidate: hashlib.sha256(
                    candidate.opportunity_id.encode("utf-8")
                ).hexdigest()
            )
            random_candidates.extend(side_pool[: primary_side_counts[side]])
        diagnostics = {
            "panel_rows": int(len(panel)),
            "eligible_rows": int(len(eligible)),
            "top1_before_cooldown": int(len(selected) + len(cooldown_exclusions)),
            "independent_total": int(len(capacity_events)),
            "validation_candidates": int(len(candidates)),
            "all_momentum_baseline_candidates": int(len(all_momentum)),
            "random_baseline_candidates": int(len(random_candidates)),
        }
        return UniverseCandidateBatch(
            candidates=tuple(candidates),
            capacity_events=tuple(capacity_events),
            exclusions=tuple([
                *capacity_exclusions,
                *cooldown_exclusions,
                *conversion_exclusions,
                *baseline_exclusions,
            ]),
            baseline_candidates={
                "all_momentum_threshold_candidates": tuple(all_momentum),
                "random_selector_same_count_and_side_balance": tuple(random_candidates),
            },
            diagnostics=diagnostics,
        )
