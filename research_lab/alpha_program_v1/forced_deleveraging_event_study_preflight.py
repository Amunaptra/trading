from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .hyperliquid_mirror_measurement import MirrorContractError, _atomic_write
from .hyperliquid_partition_eligibility_audit import candidate_exclusion_interval
from .models import canonical_sha256


SCHEMA_VERSION = "ForcedDeleveragingEventStudyPreflightV1"
LOOKBACK = timedelta(days=30)
OUTCOME_HORIZON = timedelta(hours=24)
MIN_CONTIGUOUS_RUN = LOOKBACK + OUTCOME_HORIZON
ELIGIBILITY_FIELDS = {
    "HyperliquidPartitionEligibilityManifestV1": "canonical_eligible",
    "HyperliquidBatchSourcePartitionManifestV1": "eligible",
}


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise MirrorContractError(f"timestamp_not_timezone_aware:{value}")
    return parsed.astimezone(timezone.utc)


def eligible_hourly_runs(partition_manifest: dict[str, Any]) -> list[dict[str, Any]]:
    schema_version = partition_manifest.get("schema_version")
    eligibility_field = ELIGIBILITY_FIELDS.get(schema_version)
    if eligibility_field is None:
        raise MirrorContractError("partition_manifest_schema_mismatch")
    partitions = partition_manifest.get("partitions")
    if not isinstance(partitions, list) or not partitions:
        raise MirrorContractError("partition_manifest_partitions_missing")
    eligible = sorted(
        _parse_utc(str(row["partition_start_utc"]))
        for row in partitions
        if isinstance(row, dict) and row.get(eligibility_field) is True
    )
    if not eligible:
        return []
    runs: list[list[datetime]] = [[eligible[0]]]
    for value in eligible[1:]:
        if value == runs[-1][-1] + timedelta(hours=1):
            runs[-1].append(value)
        else:
            runs.append([value])
    output: list[dict[str, Any]] = []
    for run in runs:
        start = run[0]
        end = run[-1] + timedelta(hours=1)
        candidate_start = start + LOOKBACK
        candidate_end = end - OUTCOME_HORIZON
        usable = candidate_start < candidate_end
        output.append(
            {
                "start_inclusive": start.isoformat().replace("+00:00", "Z"),
                "end_exclusive": end.isoformat().replace("+00:00", "Z"),
                "hours": int((end - start).total_seconds() // 3600),
                "candidate_start_inclusive": (
                    candidate_start.isoformat().replace("+00:00", "Z")
                    if usable
                    else None
                ),
                "candidate_end_exclusive": (
                    candidate_end.isoformat().replace("+00:00", "Z")
                    if usable
                    else None
                ),
                "has_usable_candidate_interval": usable,
            }
        )
    return output


def _oi_readiness(oi_manifest: dict[str, Any] | None) -> dict[str, Any]:
    if oi_manifest is None:
        return {
            "status": "MISSING_HYPERLIQUID_POINT_IN_TIME_OI",
            "venue": "Hyperliquid",
            "required_max_cadence_minutes": 5,
            "required_max_asof_age_minutes": 5,
        }
    venue = oi_manifest.get("venue")
    cadence = oi_manifest.get("max_cadence_minutes")
    complete = oi_manifest.get("complete") is True
    point_in_time = oi_manifest.get("point_in_time") is True
    pass_gate = (
        venue == "Hyperliquid"
        and isinstance(cadence, (int, float))
        and cadence <= 5
        and complete
        and point_in_time
    )
    return {
        "status": "PASS" if pass_gate else "HYPERLIQUID_OI_CONTRACT_FAILED",
        "venue": venue,
        "max_cadence_minutes": cadence,
        "complete": complete,
        "point_in_time": point_in_time,
        "manifest_payload_sha256": oi_manifest.get("payload_sha256"),
    }


def build_preflight(
    *,
    partition_manifest: dict[str, Any],
    oi_manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    runs = eligible_hourly_runs(partition_manifest)
    fill_coverage_pass = any(
        row["has_usable_candidate_interval"] for row in runs
    )
    oi = _oi_readiness(oi_manifest)
    blockers: list[str] = []
    if not fill_coverage_pass:
        blockers.append("NO_UNINTERRUPTED_VERIFIED_31_DAY_FILL_RUN")
    if oi["status"] != "PASS":
        blockers.append(str(oi["status"]))
    decision = (
        "READY_FOR_EVENT_CONSTRUCTION_BEFORE_OUTCOME_READ"
        if not blockers
        else "BLOCKED_PRE_OUTCOME_DATA_READINESS"
    )
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "experiment_id": "forced_deleveraging_dislocation_event_study_v1",
        "authority": "RESEARCH_ONLY_PREFLIGHT",
        "runtime_authority": "NONE",
        "strategy_authority": "NONE",
        "outcome_access_authorized": False,
        "outcomes_read": False,
        "frozen_windows": {
            "lookback_seconds": int(LOOKBACK.total_seconds()),
            "outcome_horizon_seconds": int(OUTCOME_HORIZON.total_seconds()),
            "minimum_contiguous_run_seconds": int(MIN_CONTIGUOUS_RUN.total_seconds()),
        },
        "expanded_known_gap_candidate_exclusion": candidate_exclusion_interval(
            lookback=LOOKBACK, outcome_horizon=OUTCOME_HORIZON
        ),
        "fill_coverage": {
            "status": "PASS" if fill_coverage_pass else "INSUFFICIENT",
            "partition_manifest_schema_version": partition_manifest.get("schema_version"),
            "eligible_hourly_runs": runs,
            "partition_manifest_payload_sha256": partition_manifest.get(
                "payload_sha256"
            ),
        },
        "point_in_time_oi": oi,
        "decision": decision,
        "blockers": blockers,
        "next_ordered_gates": [
            "ACQUIRE_AND_AUDIT_POINT_IN_TIME_HYPERLIQUID_ASSET_CONTEXT_OI",
            "BUILD_UNIQUE_TID_HYPERLIQUID_PRICE_CONTINUITY_MANIFEST",
            "CONSTRUCT_PRIOR_ONLY_LIQUIDATION_EVENTS_BEFORE_OUTCOME_READ",
        ],
        "invariants": {
            "event_payloads_read": False,
            "price_outcomes_read": False,
            "raw_files_rewritten": False,
            "collector_changed": False,
            "v4_changed": False,
        },
    }
    report["payload_sha256"] = canonical_sha256(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fail-closed preflight for the forced-deleveraging event study"
    )
    parser.add_argument("--partition-manifest", type=Path, required=True)
    parser.add_argument("--oi-manifest", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    try:
        partition_manifest = json.loads(args.partition_manifest.read_text())
        oi_manifest = (
            json.loads(args.oi_manifest.read_text()) if args.oi_manifest else None
        )
        report = build_preflight(
            partition_manifest=partition_manifest, oi_manifest=oi_manifest
        )
    except (OSError, json.JSONDecodeError, MirrorContractError) as exc:
        report = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "authority": "RESEARCH_ONLY_PREFLIGHT",
            "runtime_authority": "NONE",
            "strategy_authority": "NONE",
            "outcome_access_authorized": False,
            "outcomes_read": False,
            "decision": "PREFLIGHT_EVIDENCE_INVALID",
            "error": str(exc),
            "invariants": {"collector_changed": False, "v4_changed": False},
        }
        report["payload_sha256"] = canonical_sha256(report)
    _atomic_write(args.report, json.dumps(report, indent=2, sort_keys=True).encode() + b"\n")
    print(
        json.dumps(
            {
                "report": str(args.report),
                "decision": report["decision"],
                "blockers": report.get("blockers", []),
                "payload_sha256": report["payload_sha256"],
            },
            sort_keys=True,
        )
    )
    return 0 if report["decision"] == "READY_FOR_EVENT_CONSTRUCTION_BEFORE_OUTCOME_READ" else 2


if __name__ == "__main__":
    raise SystemExit(main())
