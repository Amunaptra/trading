"""Pure, demo-engineering-only CPC decision over one precomputed 1h snapshot.

NOT an online feature materializer, live engine, risk plan or trade intent.
Caller owns rank construction (including frozen winsorization/membership), source
evidence, persistence and clock. No files, network, wall clock or state writes.
``decision_time`` is the closed-bar event cutoff; ``as_of_ms`` is the later
receipt cutoff. Source event times must not exceed the former, knowledge times
the latter. This validates supplied evidence, not the truth of raw source data.

Snapshot: snapshot_id, as_of_ms, universe_count, feature_counts (underlying
rank feature names), rows. Rows cover the whole membership-eligible universe;
each has symbol, decision_time, quality='VALID', source_refs, and FEATURES /
CONTINUITY fields below. Each source has ref, event_time_ms, knowledge_time_ms,
quality='VALID'. Counts precede CPC eligibility: missing row features do NOT
reduce the membership universe. Upstream must prove >=50 defined observations
for every consumed rank. Missing rows are unavailable, not zero-valued signals.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from typing import Any

VERSION = "cpc_demo_decision_v1"
FUNDING_QUALITY_VERSION = "CPCFundingQualityV1"
ABS_FUNDING_CROWDED_RATE = 0.001
COOLDOWN_MS = 24 * 3_600_000
RANK_FEATURES = (
    "multi_horizon_momentum", "relative_btc_12", "relative_universe_12",
    "taker_imbalance", "taker_imbalance_change", "quote_volume_log",
    "quote_volume_z48", "trade_count_z48", "oi_change_6h_z30",
)
FEATURES = tuple(f"{name}_rank" for name in RANK_FEATURES) + (
    "oi_change_6h", "funding_rate_current", "atr14", "quote_volume",
    "oi_asof_age_ms", "funding_asof_age_ms", "liquidity_coverage_7d",
    "liquidity_median_daily_quote_30d", "liquidity_rank_30d",
)
CONTINUITY = (
    "regular_25", "btc_regular_13", "btc_exact_bar", "regular_49",
    "regular_5", "oi_regular_6h", "liquidity_history_continuous_30d",
)
BOOLEAN_FEATURES = ("liquidity_eligible",)
SOURCES = ("closed_1h", "btc_1h", "open_interest", "funding")


def _timestamp(value: Any) -> bool:
    return type(value) is int and value >= 0


def _number(value: Any) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def _row_errors(row: Mapping[str, Any], decision_time: int, as_of_ms: int) -> list[str]:
    errors = []
    if not _timestamp(row.get("decision_time")) or row["decision_time"] != decision_time:
        errors.append("decision_time_mismatch")
    if row.get("quality") != "VALID":
        errors.append("quality_unavailable")
    for field in FEATURES:
        value = row.get(field)
        if not _number(value):
            errors.append(f"undefined:{field}")
        elif field.endswith("_rank") and not -1 <= value <= 1:
            errors.append(f"rank_out_of_range:{field}")
        elif field.endswith("_age_ms") and not _timestamp(value):
            errors.append(f"invalid_timestamp:{field}")
    for field in CONTINUITY:
        if type(row.get(field)) is not bool:
            errors.append(f"invalid_continuity:{field}")
    for field in BOOLEAN_FEATURES:
        if type(row.get(field)) is not bool:
            errors.append(f"invalid_boolean:{field}")
    funding_quality = row.get("funding_quality")
    if row.get("funding_quality_version") != FUNDING_QUALITY_VERSION:
        errors.append("funding_quality_version_invalid")
    if funding_quality == "DEFINED":
        if not _number(row.get("funding_z30")):
            errors.append("undefined:funding_z30")
    elif funding_quality == "NO_VARIATION":
        if row.get("funding_z30") is not None:
            errors.append("funding_no_variation_raw_z_must_be_null")
    else:
        errors.append(f"funding_quality_unavailable:{funding_quality}")
    sources = row.get("source_refs")
    for name in SOURCES:
        source = sources.get(name) if isinstance(sources, Mapping) else None
        if not isinstance(source, Mapping):
            errors.append(f"source_missing:{name}")
            continue
        ref = source.get("ref")
        event = source.get("event_time_ms")
        known = source.get("knowledge_time_ms")
        if not isinstance(ref, str) or not ref.strip() or source.get("quality") != "VALID":
            errors.append(f"source_quality:{name}")
        if not _timestamp(event) or not _timestamp(known):
            errors.append(f"source_timestamp:{name}")
        elif event > decision_time or known > as_of_ms or known < event:
            errors.append(f"source_cutoff:{name}")
        elif name in ("closed_1h", "btc_1h") and event != decision_time:
            errors.append(f"source_bar_mismatch:{name}")
        elif name in ("open_interest", "funding"):
            age_field = "oi_asof_age_ms" if name == "open_interest" else "funding_asof_age_ms"
            if row.get(age_field) != decision_time - event:
                errors.append(f"source_age_mismatch:{name}")
    return errors


def _evaluate(row: Mapping[str, Any]) -> tuple[dict[str, float], list[str]]:
    # Same three means and inclusive thresholds as frozen _eligible_panel.
    momentum = sum(row[f"{name}_rank"] for name in RANK_FEATURES[:3]) / 3
    taker = sum(row[f"{name}_rank"] for name in RANK_FEATURES[3:5]) / 2
    participation_mean = sum(row[f"{name}_rank"] for name in RANK_FEATURES[5:8]) / 3
    participation = (participation_mean + 1) / 2
    sign = (momentum > 0) - (momentum < 0)
    signed_taker = sign * taker
    raw_funding_z = row.get("funding_z30")
    funding = raw_funding_z if row["funding_quality"] == "DEFINED" else 0.0
    funding_rate = row["funding_rate_current"]
    crowded = abs(funding) >= 2 and ((funding > 0) - (funding < 0)) == sign
    absolute_crowded = (
        (sign > 0 and funding_rate >= ABS_FUNDING_CROWDED_RATE)
        or (sign < 0 and funding_rate <= -ABS_FUNDING_CROWDED_RATE)
    )
    checks = {
        "source_continuity": all(row[field] for field in CONTINUITY),
        "liquidity_ineligible": row["liquidity_eligible"],
        "quote_volume_nonpositive": row["quote_volume"] > 0,
        "oi_stale": row["oi_asof_age_ms"] <= 30 * 60 * 1000,
        "funding_stale": row["funding_asof_age_ms"] <= 9 * 60 * 60 * 1000,
        "momentum_threshold": sign != 0 and abs(momentum) >= 0.80,
        "taker_threshold": signed_taker >= 0.50,
        "participation_threshold": participation >= 0.75,
        "oi_nonpositive": row["oi_change_6h"] > 0,
        "oi_rank_threshold": row["oi_change_6h_z30_rank"] >= 0.50,
        "funding_crowded": not crowded,
        "absolute_funding_crowded": not absolute_crowded,
    }
    metrics = {"momentum_rank": momentum, "taker_flow_rank": taker,
               "participation_unit_rank": participation, "signed_taker": signed_taker,
               "funding_z30_raw": raw_funding_z,
               "funding_signal_normalized": funding,
               "funding_rate_current": funding_rate,
               "funding_quality": row["funding_quality"],
               "selector_score": min(abs(momentum), signed_taker,
                                     2 * participation - 1, row["oi_change_6h_z30_rank"])}
    return metrics, [reason for reason, passed in checks.items() if not passed]


def decide(snapshot: Mapping[str, Any], *, decision_time: int,
           last_selected: Mapping[str, int]) -> dict[str, Any]:
    """Return CANDIDATE / NO_CANDIDATE / UNAVAILABLE; never mutate inputs.

    ``last_selected`` is externally reconciled accepted-selection state (not
    fills). Top-1 is chosen BEFORE fixed 24h cooldown; no runner-up fallback.
    Diagnostics are returned as structured telemetry for the caller to persist.
    """
    result: dict[str, Any] = {"version": VERSION, "status": "UNAVAILABLE",
                              "candidate": None, "diagnostics": [], "reasons": []}
    if not isinstance(snapshot, Mapping) or not _timestamp(decision_time):
        result["reasons"] = ["invalid_snapshot_or_decision_time"]
        return result
    as_of = snapshot.get("as_of_ms")
    snapshot_id = snapshot.get("snapshot_id")
    if not _timestamp(as_of) or as_of < decision_time:
        result["reasons"] = ["invalid_as_of_ms"]
        return result
    if not isinstance(snapshot_id, str) or not snapshot_id.strip():
        result["reasons"] = ["invalid_snapshot_id"]
        return result
    if not isinstance(last_selected, Mapping) or any(
        not isinstance(symbol, str) or not symbol or not _timestamp(time) or time > decision_time
        for symbol, time in last_selected.items()
    ):
        result["reasons"] = ["invalid_cooldown_state"]
        return result
    rows = snapshot.get("rows")
    if not isinstance(rows, (list, tuple)) or any(not isinstance(row, Mapping) for row in rows):
        result["reasons"] = ["invalid_rows"]
        return result
    symbols = [row.get("symbol") for row in rows]
    if any(not isinstance(symbol, str) or not symbol or symbol != symbol.strip().upper()
           for symbol in symbols):
        result["reasons"] = ["invalid_symbol"]
        return result
    if len(set(symbols)) != len(symbols):
        result["reasons"] = ["duplicate_symbols"]
        return result
    count = snapshot.get("universe_count")
    feature_counts = snapshot.get("feature_counts")
    if type(count) is not int or count != len(symbols) or count < 50:
        result["reasons"] = ["universe_capacity_insufficient_or_inconsistent"]
        return result
    if not isinstance(feature_counts, Mapping) or any(
        type(feature_counts.get(name)) is not int or not 50 <= feature_counts[name] <= count
        for name in RANK_FEATURES
    ):
        result["reasons"] = ["rank_capacity_insufficient_or_inconsistent"]
        return result
    eligible = []
    for row in sorted(rows, key=lambda item: item["symbol"]):
        errors = _row_errors(row, decision_time, as_of)
        diagnostic = {"symbol": row["symbol"], "status": "UNAVAILABLE", "reasons": errors}
        if not errors:
            metrics, rejections = _evaluate(row)
            diagnostic.update(status="INELIGIBLE" if rejections else "ELIGIBLE",
                              reasons=rejections, metrics=metrics)
            if not rejections:
                eligible.append(diagnostic)
        result["diagnostics"].append(diagnostic)
    if not eligible:
        result["status"] = "UNAVAILABLE" if any(
            item["status"] == "UNAVAILABLE" for item in result["diagnostics"]
        ) else "NO_CANDIDATE"
        result["reasons"] = ["no_eligible_symbol"]
        return result
    top = sorted(eligible, key=lambda item: (-item["metrics"]["selector_score"], item["symbol"]))[0]
    symbol = top["symbol"]
    if symbol in last_selected and decision_time < last_selected[symbol] + COOLDOWN_MS:
        top.update(status="COOLDOWN", reasons=["fixed_24h_overlap"])
        result.update(status="NO_CANDIDATE", reasons=["top1_fixed_24h_overlap"])
        return result
    selected_row = next(row for row in rows if row["symbol"] == symbol)
    if selected_row["atr14"] <= 0:
        top.update(status="UNAVAILABLE", reasons=["risk_undefined"])
        result["reasons"] = ["top1_risk_undefined"]
        return result
    payload = json.dumps([VERSION, snapshot_id, decision_time, symbol], separators=(",", ":"))
    top["status"] = "SELECTED"
    result.update(status="CANDIDATE", candidate={
        "candidate_id": hashlib.sha256(payload.encode()).hexdigest(),
        "snapshot_id": snapshot_id, "decision_time": decision_time, "as_of_ms": as_of,
        "symbol": symbol, "side": "long" if top["metrics"]["momentum_rank"] > 0 else "short",
        "selector_score": top["metrics"]["selector_score"],
    })
    return result
