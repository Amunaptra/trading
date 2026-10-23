"""Bounded zero-authority structure shortlist for the CPC successor."""

from __future__ import annotations

from collections import Counter
from collections import defaultdict, deque
import hashlib
import math
from collections.abc import Mapping, Sequence
from typing import Any


ORCHESTRATOR_VERSION = "CPCSuccessorStructureOrchestratorV1.1.0"


def _reject_reason(row: Mapping[str, Any], thresholds: Mapping[str, Any]) -> str | None:
    reasons = rejection_reasons(row, thresholds)
    return reasons[0] if reasons else None


def rejection_reasons(row: Mapping[str, Any], thresholds: Mapping[str, Any]) -> list[str]:
    """Keep the original first-failure order, but expose every measurable gate.

    Data/authority failures remain terminal. This never changes eligibility.
    """
    if row.get("runtime_authority") != "NONE" or row.get("execution_authority") != "NONE":
        return ["authority_not_none"]
    if row.get("status") != "EVIDENCE_READY":
        return ["structure_not_ready"]
    side = row.get("side")
    direction = row.get("regime", {}).get("direction")
    reasons = []
    if (side, direction) not in {("long", "UP"), ("short", "DOWN")}:
        reasons.append("regime_direction_not_aligned")
    try:
        numbers = [row['regime']['confidence'], row['movement']['pre_entry_extension_r'],
                   row['movement']['remaining_target_space_r'], row['liquidity_context']['quote_volume_24h']]
        if any(isinstance(value, bool) or not math.isfinite(float(value)) for value in numbers):
            return reasons + ['required_measurement_invalid']
        if float(row["regime"]["confidence"]) < float(thresholds["min_regime_confidence"]):
            reasons.append("regime_confidence_below_bound")
        movement = row["movement"]
        if float(movement["pre_entry_extension_r"]) > float(thresholds["max_entry_extension_r"]):
            reasons.append("movement_overextended")
        if float(movement["remaining_target_space_r"]) < float(thresholds["min_remaining_target_space_r"]):
            reasons.append("insufficient_structural_room")
        if float(row["liquidity_context"]["quote_volume_24h"]) < float(thresholds["min_quote_volume_24h"]):
            reasons.append("causal_quote_volume_below_bound")
    except (KeyError, TypeError, ValueError):
        return reasons + ["required_measurement_missing"]
    return reasons


def _correlation(pairs: list[tuple[float, float]]) -> float | None:
    if len(pairs) < 3:
        return None
    xs, ys = zip(*pairs)
    mx, my = sum(xs)/len(xs), sum(ys)/len(ys)
    xx = sum((x-mx)**2 for x in xs)
    yy = sum((y-my)**2 for y in ys)
    if not xx or not yy:
        return None
    return sum((x-mx)*(y-my) for x, y in pairs) / math.sqrt(xx*yy)


def selection_diagnostics(rows, thresholds):
    """Population measurements, not outcome evidence or a trading score."""
    all_counts = Counter()
    population = []
    for row in rows:
        if not isinstance(row, Mapping):
            all_counts.update(['row_not_object'])
            continue
        reasons = rejection_reasons(row, thresholds)
        all_counts.update(reasons)
        if any(reason in reasons for reason in (
            "authority_not_none", "structure_not_ready", "regime_direction_not_aligned",
            "required_measurement_invalid", "required_measurement_missing",
        )):
            continue
        population.append(row)
    by_side = {}
    for side in ("long", "short"):
        subset = [r for r in population if r['side'] == side]
        by_side[side] = {
            'n': len(subset),
            'confidence_vs_extension': _correlation([
                (float(r['regime']['confidence']), float(r['movement']['pre_entry_extension_r']))
                for r in subset]),
            'confidence_vs_room': _correlation([
                (float(r['regime']['confidence']), float(r['movement']['remaining_target_space_r']))
                for r in subset]),
            'confidence_pass_and_geometry_fail': sum(
                float(r['regime']['confidence']) >= thresholds['min_regime_confidence'] and
                (float(r['movement']['pre_entry_extension_r']) > thresholds['max_entry_extension_r'] or
                 float(r['movement']['remaining_target_space_r']) < thresholds['min_remaining_target_space_r'])
                for r in subset),
        }
    return {'all_gate_failure_counts': dict(sorted(all_counts.items())),
            'population': 'EVIDENCE_READY_DIRECTION_ALIGNED_FINITE_BY_SIDE',
            'by_side': by_side, 'economic_validation': False}


def measurement_watchlist(rows, shortlist, thresholds, max_rows):
    """Fill the EXISTING measurement budget with explicitly rejected controls.

    Strict eligible rows retain priority. Controls rotate deterministically by
    decision/identity within first-rejection/side strata, never by future returns,
    confidence, extension, room or an optimized score. No new eligibility gate.
    """
    selected = [dict(r, measurement_cohort='STRICT_ELIGIBLE',
                     selection_rejection_reasons=[]) for r in shortlist]
    identities = {(r['symbol'], r['side']) for r in selected}
    groups = defaultdict(list)
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        reasons = rejection_reasons(row, thresholds)
        if not reasons or (row['symbol'], row['side']) in identities:
            continue
        if any(reason in reasons for reason in (
            'authority_not_none', 'structure_not_ready', 'regime_direction_not_aligned',
            'required_measurement_invalid', 'required_measurement_missing',
            'causal_quote_volume_below_bound',
        )):
            continue
        identity = (row['symbol'], row['side'])
        if identity in identities:
            continue
        identities.add(identity)
        groups[(reasons[0], row['side'])].append(dict(
            row, measurement_cohort='REJECTED_CONTROL', selection_rejection_reasons=reasons))
    queues = []
    for key in sorted(groups):
        ordered = sorted(groups[key], key=lambda r: hashlib.sha256(
            f"{r.get('decision_time')}:{r['symbol']}:{r['side']}".encode()).hexdigest())
        queues.append(deque(ordered))
    while len(selected) < max_rows and any(queues):
        for queue in queues:
            if queue and len(selected) < max_rows:
                selected.append(queue.popleft())
    return selected


def build_bounded_shortlist(
    rows: Sequence[Mapping[str, Any]], *, thresholds: Mapping[str, Any], max_shortlist: int
) -> dict[str, Any]:
    """Select a deterministic resource-bounded measurement cohort.

    This is not a weighted alpha score and cannot create an intent or order.
    """
    if type(max_shortlist) is not int or max_shortlist < 1:
        raise ValueError("invalid_max_shortlist")
    accepted: list[dict[str, Any]] = []
    rejected: Counter[str] = Counter()
    for raw in rows:
        if not isinstance(raw, Mapping):
            rejected["row_not_object"] += 1
            continue
        reason = _reject_reason(raw, thresholds)
        if reason:
            rejected[reason] += 1
            continue
        accepted.append(dict(raw))
    accepted.sort(key=lambda row: (
        -float(row["regime"]["confidence"]),
        -float(row["movement"]["remaining_target_space_r"]),
        float(row["movement"]["pre_entry_extension_r"]),
        -float(row["liquidity_context"]["quote_volume_24h"]),
        str(row["symbol"]),
        str(row["side"]),
    ))
    shortlist = accepted[:max_shortlist]
    return {
        "schema_version": "CPCSuccessorStructureShortlistV1",
        "orchestrator_version": ORCHESTRATOR_VERSION,
        "evaluated_side_rows": len(rows),
        "structurally_eligible_rows": len(accepted),
        "shortlist_count": len(shortlist),
        "shortlist_truncated": len(accepted) > max_shortlist,
        "rejection_counts": dict(sorted(rejected.items())),
        "shortlist": shortlist,
        "selection_method": "LEXICOGRAPHIC_MEASUREMENT_PRIORITY_NO_WEIGHTED_SCORE",
        "next_measurements": ["CLOSED_5M_TIMING", "BBO_DEPTH_COMMISSION", "MARK_PRICE_FORWARD_PATH"],
        "selection_diagnostics": selection_diagnostics(rows, thresholds),
        "measurement_watchlist": measurement_watchlist(rows, shortlist, thresholds, max_shortlist),
        "measurement_selection_method": "STRICT_FIRST_REJECTION_SIDE_STRATIFIED_HASH_CONTROLS_V1",
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "eligible_for_execution": False,
    }
