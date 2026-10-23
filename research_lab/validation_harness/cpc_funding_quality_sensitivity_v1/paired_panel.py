"""Paired CPC V1 vs NO_VARIATION panel selection.

Both arms consume the same materialized panel. The baseline calls the frozen
V1 selector unchanged. The treatment mutates only a private copy and only the
``funding_z30`` decision input for rows explicitly classified NO_VARIATION.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

from .funding_quality import classify_funding_quality


EligibleSelector = Callable[[pd.DataFrame], pd.DataFrame]
Top1Selector = Callable[[pd.DataFrame], tuple[pd.DataFrame, list[dict[str, Any]]]]


def _v1_selectors() -> tuple[EligibleSelector, Top1Selector]:
    # Lazy import keeps the pure classifier usable where the historical
    # PyArrow dependency is intentionally absent. A real replay must provide
    # that dependency and imports the actual frozen V1 functions here.
    from research_lab.validation_harness.generic_runner.strategies.coordinated_participation_plugin import (
        _eligible_panel,
        _top1_then_cooldown,
    )

    return _eligible_panel, _top1_then_cooldown


def build_funding_quality_observations(funding: pd.DataFrame) -> pd.DataFrame:
    """Classify each de-duplicated settlement using only preceding rows."""

    columns = [
        "timestamp",
        "funding_quality",
        "funding_decision_signal",
        "funding_absolute_rate",
    ]
    if funding.empty:
        return pd.DataFrame(columns=columns)
    required = {"timestamp", "funding_rate"}
    if not required.issubset(funding.columns):
        raise ValueError(f"funding frame missing columns: {sorted(required - set(funding.columns))}")

    frame = (
        funding.sort_values("timestamp")
        .drop_duplicates("timestamp", keep="last")
        .reset_index(drop=True)
    )
    rows: list[dict[str, Any]] = []
    values = frame["funding_rate"].tolist()
    for index, row in frame.iterrows():
        start = max(0, index - 30)
        result = classify_funding_quality(values[index], values[start:index])
        telemetry = result["absolute_funding_telemetry"]
        rows.append({
            "timestamp": int(row["timestamp"]),
            "funding_quality": result["quality"],
            "funding_decision_signal": result["decision_funding_signal"],
            "funding_absolute_rate": (
                telemetry["absolute_rate"] if telemetry is not None else None
            ),
        })
    return pd.DataFrame(rows, columns=columns)


def annotate_symbol_frame_with_funding_quality(
    symbol_frame: pd.DataFrame,
    funding: pd.DataFrame,
) -> pd.DataFrame:
    """Attach quality by the exact funding timestamp already chosen by V1."""

    result = symbol_frame.copy(deep=True)
    quality = build_funding_quality_observations(funding)
    if quality.empty:
        result["funding_quality"] = "MISSING"
        result["funding_decision_signal"] = np.nan
        result["funding_absolute_rate"] = np.nan
        return result

    indexed = quality.set_index("timestamp")
    timestamp = result["funding_asof_timestamp"]
    result["funding_quality"] = timestamp.map(indexed["funding_quality"]).fillna("MISSING")
    result["funding_decision_signal"] = timestamp.map(indexed["funding_decision_signal"])
    result["funding_absolute_rate"] = timestamp.map(indexed["funding_absolute_rate"])

    ok = result["funding_quality"].eq("OK")
    # Preserve exact V1 arithmetic for every ordinary row. The classifier is
    # responsible only for quality; it must not perturb the baseline value.
    result.loc[ok, "funding_decision_signal"] = result.loc[ok, "funding_z30"]
    return result


def _identity(row: pd.Series) -> dict[str, Any]:
    side = "long" if float(row["side_sign"]) > 0.0 else "short"
    return {
        "decision_time": int(row["decision_time"]),
        "symbol": str(row["symbol"]),
        "side": side,
        "selector_score": float(row["selector_score"]),
        "funding_quality": str(row.get("funding_quality", "UNSPECIFIED")),
        "raw_funding_z30": (
            float(row["funding_z30"]) if pd.notna(row.get("funding_z30")) else None
        ),
        "decision_funding_signal": (
            float(row["funding_decision_signal"])
            if pd.notna(row.get("funding_decision_signal"))
            else None
        ),
        "absolute_funding_rate": (
            float(row["funding_absolute_rate"])
            if pd.notna(row.get("funding_absolute_rate"))
            else None
        ),
    }


def build_lineage_report(
    baseline_selected: pd.DataFrame,
    treatment_selected: pd.DataFrame,
) -> dict[str, Any]:
    """Compare final post-cooldown selections at each decision time."""

    baseline = {int(row["decision_time"]): _identity(row) for _, row in baseline_selected.iterrows()}
    treatment = {int(row["decision_time"]): _identity(row) for _, row in treatment_selected.iterrows()}
    events: list[dict[str, Any]] = []
    for decision_time in sorted(set(baseline) | set(treatment)):
        left = baseline.get(decision_time)
        right = treatment.get(decision_time)
        if left is None:
            classification = "ADDED"
        elif right is None:
            classification = "REMOVED"
        elif (left["symbol"], left["side"]) == (right["symbol"], right["side"]):
            classification = "UNCHANGED"
        else:
            classification = "DISPLACED"
        events.append({
            "decision_time": decision_time,
            "classification": classification,
            "baseline": left,
            "treatment": right,
        })
    counts = Counter(event["classification"] for event in events)
    return {
        "schema_version": "CPCFundingQualityPairedLineageV1",
        "counts": {
            name: int(counts[name])
            for name in ("UNCHANGED", "ADDED", "DISPLACED", "REMOVED")
        },
        "events": events,
    }


def select_paired_panel(
    panel: pd.DataFrame,
    *,
    eligible_selector: EligibleSelector | None = None,
    top1_selector: Top1Selector | None = None,
) -> dict[str, Any]:
    """Run exact V1 baseline and the isolated treatment on one panel."""

    if eligible_selector is None or top1_selector is None:
        v1_eligible, v1_top1 = _v1_selectors()
        eligible_selector = eligible_selector or v1_eligible
        top1_selector = top1_selector or v1_top1

    required = {
        "decision_time",
        "symbol",
        "funding_z30",
        "funding_quality",
        "funding_decision_signal",
    }
    missing = required - set(panel.columns)
    if missing:
        raise ValueError(f"paired panel missing columns: {sorted(missing)}")

    original = panel.copy(deep=True)
    baseline_eligible = eligible_selector(original.copy(deep=True))
    baseline_selected, baseline_exclusions = top1_selector(baseline_eligible)

    treatment_panel = original.copy(deep=True)
    no_variation = treatment_panel["funding_quality"].eq("NO_VARIATION")
    invalid_neutral = no_variation & treatment_panel["funding_decision_signal"].ne(0.0)
    if bool(invalid_neutral.any()):
        raise ValueError("NO_VARIATION rows must carry decision_funding_signal=0.0")
    treatment_panel.loc[no_variation, "funding_z30"] = treatment_panel.loc[
        no_variation, "funding_decision_signal"
    ]
    treatment_eligible = eligible_selector(treatment_panel)
    treatment_selected, treatment_exclusions = top1_selector(treatment_eligible)

    if not panel.equals(original):
        raise RuntimeError("paired selector mutated its input panel")
    return {
        "baseline_eligible": baseline_eligible,
        "baseline_selected": baseline_selected,
        "baseline_exclusions": baseline_exclusions,
        "treatment_eligible": treatment_eligible,
        "treatment_selected": treatment_selected,
        "treatment_exclusions": treatment_exclusions,
        "lineage": build_lineage_report(baseline_selected, treatment_selected),
    }

