"""Pre-outcome economics gate for the frozen perp/spot basis candidate.

This module reads only synchronized forward BBO observations.  It does not
calculate trade outcomes, mutate the capture, or grant runtime authority.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import tempfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .models import canonical_sha256
from .verify_basis_forward_capture import verify_capture_root


SCHEMA_VERSION = "BasisForwardPrebuildGateV1"
CANDIDATE_ID = "HYP-PERP-BASIS-CONVERGENCE-0005-V0"
FEE_FLOOR_BPS_PER_SIDE = 5.0
EXECUTION_SIDES = 4  # spot entry/exit plus perpetual entry/exit
ENTRY_MULTIPLIER = 2.0
MINIMUM_NONOVERLAPPING_DISLOCATIONS = 200


def nearest_rank(values: Iterable[float], percentile: float) -> float | None:
    ordered = sorted(values)
    if not ordered:
        return None
    if not 0 < percentile <= 1:
        raise ValueError("percentile must be in (0, 1]")
    return ordered[math.ceil(percentile * len(ordered)) - 1]


def executable_positive_premium_bps(observation: dict[str, Any]) -> float:
    """Return immediately executable short-perp/long-spot entry premium."""

    perpetual_bid = float(observation["venues"]["perpetual"]["bbo"]["bid_price"])
    spot_ask = float(observation["venues"]["spot"]["bbo"]["ask_price"])
    if perpetual_bid <= 0 or spot_ask <= 0:
        raise ValueError("non-positive executable BBO")
    return (perpetual_bid / spot_ask - 1.0) * 10_000.0


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".partial", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def evaluate(root: Path) -> dict[str, Any]:
    verification = verify_capture_root(root)
    if not verification.get("verified"):
        raise RuntimeError("basis forward capture verification failed")

    full_roundtrip_fee_floor_bps = FEE_FLOOR_BPS_PER_SIDE * EXECUTION_SIDES
    required_entry_premium_bps = ENTRY_MULTIPLIER * full_roundtrip_fee_floor_bps
    by_symbol: dict[str, list[float]] = defaultdict(list)
    eligible_observations = 0
    ineligible_observations = 0

    for path in sorted(root.glob("date=*/basis_5m.jsonl")):
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                record = json.loads(line)
                if record.get("candidate_id") != CANDIDATE_ID:
                    raise RuntimeError("candidate id drift in forward capture")
                for observation in record.get("observations", []):
                    if not observation.get("eligible"):
                        ineligible_observations += 1
                        continue
                    premium = executable_positive_premium_bps(observation)
                    by_symbol[str(observation["symbol"])].append(premium)
                    eligible_observations += 1

    all_values = [value for values in by_symbol.values() for value in values]
    if not all_values:
        raise RuntimeError("no eligible basis observations")
    qualifying = sum(value > required_entry_premium_bps for value in all_values)
    symbol_summary = {
        symbol: {
            "eligible_observations": len(values),
            "premium_bps_p95": nearest_rank(values, 0.95),
            "premium_bps_p99": nearest_rank(values, 0.99),
            "premium_bps_max": max(values),
            "qualifying_observations": sum(value > required_entry_premium_bps for value in values),
        }
        for symbol, values in sorted(by_symbol.items())
    }
    decision = (
        "REJECT_PREBUILD_ECONOMICS_NO_ENTRY_ELIGIBLE"
        if qualifying == 0
        else "ENTRY_CAPACITY_PRESENT_REQUIRES_NONOVERLAP_AND_OUTCOME_SEAL"
    )
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "candidate_id": CANDIDATE_ID,
        "authority": "RESEARCH_ONLY_PREOUTCOME_GATE",
        "runtime_authority": "NONE",
        "strategy_authority": "NONE",
        "decision": decision,
        "capture_verification": verification,
        "cost_floor": {
            "fee_bps_per_side": FEE_FLOOR_BPS_PER_SIDE,
            "execution_sides": EXECUTION_SIDES,
            "full_roundtrip_fee_floor_bps": full_roundtrip_fee_floor_bps,
            "entry_multiplier": ENTRY_MULTIPLIER,
            "required_entry_premium_bps_strictly_greater_than": required_entry_premium_bps,
            "source_ref": "docs/arch/alpha_program_v1/ResearchProtocolV1.md fee floor and frozen candidate multiplier",
            "spread_slippage_depth_impact_included": False,
            "interpretation": "Most permissive deterministic floor; omitted frictions can only raise the hurdle.",
        },
        "sample_gate": {
            "minimum_nonoverlapping_dislocations": MINIMUM_NONOVERLAPPING_DISLOCATIONS,
            "qualifying_raw_observations": qualifying,
            "pass": qualifying >= MINIMUM_NONOVERLAPPING_DISLOCATIONS,
        },
        "observations": {
            "eligible": eligible_observations,
            "ineligible": ineligible_observations,
            "premium_bps_min": min(all_values),
            "premium_bps_p50": nearest_rank(all_values, 0.50),
            "premium_bps_p95": nearest_rank(all_values, 0.95),
            "premium_bps_p99": nearest_rank(all_values, 0.99),
            "premium_bps_max": max(all_values),
            "by_symbol": symbol_summary,
        },
        "outcomes_read": False,
        "validation_read": False,
        "holdout_read": False,
        "invariants": {
            "capture_files_rewritten": False,
            "collector_changed": False,
            "v4_changed": False,
            "exchange_changed": False,
            "capital_changed": False,
        },
    }
    report["payload_sha256"] = canonical_sha256(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate frozen basis candidate before outcome access")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = evaluate(args.root)
    _atomic_json(args.report, report)
    print(json.dumps({"decision": report["decision"], "report": str(args.report), "payload_sha256": report["payload_sha256"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
