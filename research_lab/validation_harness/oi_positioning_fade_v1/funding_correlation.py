from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import NOT_PROMOTION_ELIGIBLE


MATCH_WINDOW_MS = 24 * 3_600_000


def _utc_day(timestamp_ms: int) -> str:
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc).date().isoformat()


def _realized_r(row: dict[str, Any]) -> float:
    entry = float(row["entry_ref_price"])
    exit_price = float(row["exit_ref_price"])
    risk = float(row["risk_r_price"])
    if str(row["side"]) == "long":
        return (exit_price - entry) / risk
    return (entry - exit_price) / risk


def _finite_or_none(value: float) -> float | None:
    return float(value) if np.isfinite(value) else None


def build_funding_correlation_report(
    oi_rows: list[dict[str, Any]],
    funding_costed_results: Path,
) -> dict[str, Any]:
    funding_rows = [
        json.loads(line)
        for line in funding_costed_results.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    oi = [
        row
        for row in oi_rows
        if row.get("split") in {"validation", "capacity_audit_only"}
    ]
    funding = [
        row
        for row in funding_rows
        if row.get("split") in {"validation", "capacity_audit_only"}
    ]
    oi_keys = {
        (str(row["symbol"]), _utc_day(int(row["decision_time"])))
        for row in oi
    }
    funding_keys = {
        (str(row["symbol"]), _utc_day(int(row["decision_time"])))
        for row in funding
    }
    intersection = oi_keys & funding_keys
    union = oi_keys | funding_keys

    by_symbol: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in funding:
        by_symbol[str(row["symbol"])].append(row)
    for rows in by_symbol.values():
        rows.sort(
            key=lambda row: (
                int(row["decision_time"]),
                str(row.get("opportunity_id", "")),
            )
        )

    matches: list[dict[str, Any]] = []
    for oi_row in sorted(
        oi,
        key=lambda row: (
            str(row["symbol"]),
            int(row["decision_time"]),
            str(row["opportunity_id"]),
        ),
    ):
        decision_time = int(oi_row["decision_time"])
        candidates = [
            row
            for row in by_symbol.get(str(oi_row["symbol"]), [])
            if abs(int(row["decision_time"]) - decision_time) <= MATCH_WINDOW_MS
        ]
        if not candidates:
            continue
        matched = min(
            candidates,
            key=lambda row: (
                abs(int(row["decision_time"]) - decision_time),
                int(row["decision_time"]),
                str(row.get("opportunity_id", "")),
            ),
        )
        matches.append(
            {
                "oi_opportunity_id": oi_row["opportunity_id"],
                "funding_opportunity_id": matched.get("opportunity_id"),
                "symbol": oi_row["symbol"],
                "oi_decision_time": decision_time,
                "funding_decision_time": int(matched["decision_time"]),
                "delta_hours": abs(int(matched["decision_time"]) - decision_time)
                / 3_600_000,
                "side_same": oi_row["side"] == matched["side"],
                "oi_realized_r": _realized_r(oi_row),
                "funding_realized_r": _realized_r(matched),
            }
        )

    if len(matches) >= 3:
        oi_r = pd.Series([row["oi_realized_r"] for row in matches], dtype="float64")
        funding_r = pd.Series(
            [row["funding_realized_r"] for row in matches], dtype="float64"
        )
        pearson = _finite_or_none(float(oi_r.corr(funding_r)))
        spearman = _finite_or_none(
            float(
                oi_r.rank(method="average").corr(
                    funding_r.rank(method="average")
                )
            )
        )
        binary = _finite_or_none(
            float(
                (oi_r > 0)
                .astype("int64")
                .corr((funding_r > 0).astype("int64"))
            )
        )
    else:
        pearson = spearman = binary = None

    return {
        "schema_version": "OIFundingExtremeCorrelationV1",
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "scope": "validation+capacity_audit_only",
        "definition": {
            "event": "symbol+UTC-day Jaccard",
            "matching": (
                "nearest same-symbol funding event within +/-24h; deterministic "
                "tie-break by earlier decision_time then opportunity_id; reuse allowed"
            ),
            "outcome": "matched realized_R Pearson, Spearman and binary-win correlation",
        },
        "funding_comparator": str(funding_costed_results),
        "oi_rows": len(oi),
        "funding_rows": len(funding),
        "oi_symbol_day_keys": len(oi_keys),
        "funding_symbol_day_keys": len(funding_keys),
        "symbol_day_intersection": len(intersection),
        "symbol_day_jaccard": len(intersection) / len(union) if union else None,
        "oi_symbol_day_overlap_rate": (
            len(intersection) / len(oi_keys) if oi_keys else None
        ),
        "matched_n": len(matches),
        "nearest_24h_match_rate": len(matches) / len(oi) if oi else None,
        "side_agreement_rate": (
            sum(bool(row["side_same"]) for row in matches) / len(matches)
            if matches
            else None
        ),
        "median_delta_hours": (
            float(np.median([row["delta_hours"] for row in matches]))
            if matches
            else None
        ),
        "outcome_pearson_R": pearson,
        "outcome_spearman_R": spearman,
        "binary_win_correlation": binary,
        "verdict_rule": (
            "descriptive independence control only; no promotion authority"
        ),
        "matches": matches,
    }
