from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .acquire_official_funding import _atomic_write
from .models import canonical_sha256


SCHEMA_VERSION = "LiquidationSourceAccessAuditV1"
OFFICIAL_BUCKET = "hl-mainnet-node-data"
OFFICIAL_REGION = "us-east-1"
RESERVOIR_BUCKET = "hydromancer-reservoir"
RESERVOIR_REGION = "ap-northeast-1"
DEFAULT_SAMPLE_DATE = "2025-10-10"
DEFAULT_EGRESS_USD_PER_GIB = 0.09
MAX_OBJECTS_PER_SOURCE = 1000


@dataclass(frozen=True)
class SourceSpec:
    source_id: str
    bucket: str
    region: str
    prefix: str


def source_specs(sample_date: str) -> list[SourceSpec]:
    parsed = date.fromisoformat(sample_date)
    compact = parsed.strftime("%Y%m%d")
    return [
        SourceSpec(
            source_id="hyperliquid_official_node_fills_by_block",
            bucket=OFFICIAL_BUCKET,
            region=OFFICIAL_REGION,
            prefix=f"node_fills_by_block/hourly/{compact}/",
        ),
        SourceSpec(
            source_id="hydromancer_reservoir_liquidations",
            bucket=RESERVOIR_BUCKET,
            region=RESERVOIR_REGION,
            prefix=(
                "by_dex/hyperliquid/fills/perp/liquidations/"
                f"date={parsed.isoformat()}/"
            ),
        ),
    ]


def sanitize_aws_error(exc: BaseException) -> dict[str, str]:
    code = exc.__class__.__name__
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        error = response.get("Error")
        if isinstance(error, dict) and error.get("Code"):
            code = str(error["Code"])
    normalized = code.casefold()
    if normalized in {
        "nocredentialserror",
        "partialcredentialserror",
        "profilenotfound",
        "invalidaccesskeyid",
        "signaturedoesnotmatch",
        "expiredtoken",
        "accessdenied",
        "accessdeniedexception",
    }:
        classification = "AWS_AUTH_OR_PERMISSION_BLOCK"
    else:
        classification = "AWS_SOURCE_PROBE_ERROR"
    return {"error_code": code, "classification": classification}


def summarize_objects(
    spec: SourceSpec,
    objects: list[dict[str, Any]],
    *,
    egress_usd_per_gib: float,
) -> dict[str, Any]:
    ordered = sorted(objects, key=lambda row: str(row.get("Key", "")))
    total_bytes = sum(int(row.get("Size") or 0) for row in ordered)
    gib = total_bytes / (1024**3)
    return {
        **asdict(spec),
        "status": "PASS_INVENTORY_NONEMPTY" if ordered else "SOURCE_OBJECT_MISSING",
        "object_count": len(ordered),
        "total_bytes": total_bytes,
        "total_gib": round(gib, 6),
        "estimated_egress_usd": round(gib * egress_usd_per_gib, 6),
        "estimate_excludes": ["S3 request charges", "taxes", "provider-specific charges"],
        "first_key": str(ordered[0].get("Key")) if ordered else None,
        "last_key": str(ordered[-1].get("Key")) if ordered else None,
        "etag_sample": [str(row.get("ETag", "")).strip('"') for row in ordered[:3]],
        "downloaded_bytes": 0,
    }


def list_requester_pays_objects(client: Any, spec: SourceSpec) -> list[dict[str, Any]]:
    objects: list[dict[str, Any]] = []
    token: str | None = None
    while True:
        request: dict[str, Any] = {
            "Bucket": spec.bucket,
            "Prefix": spec.prefix,
            "RequestPayer": "requester",
            "MaxKeys": 1000,
        }
        if token:
            request["ContinuationToken"] = token
        response = client.list_objects_v2(**request)
        objects.extend(response.get("Contents") or [])
        if len(objects) > MAX_OBJECTS_PER_SOURCE:
            raise RuntimeError("source_inventory_exceeds_frozen_object_limit")
        if not response.get("IsTruncated"):
            break
        token = response.get("NextContinuationToken")
        if not token:
            raise RuntimeError("truncated_inventory_missing_continuation_token")
    return objects


def evaluate_inventory(sources: list[dict[str, Any]]) -> dict[str, Any]:
    if any(source.get("status") == "ACCESS_BLOCK" for source in sources):
        return {
            "classification": "MEASUREMENT_BUILD_REQUIRED_AWS_ACCESS_BLOCK",
            "bounded_sample_authorized": False,
            "canonical_source_verdict": "NOT_EVALUATED",
        }
    if any(source.get("status") != "PASS_INVENTORY_NONEMPTY" for source in sources):
        return {
            "classification": "MEASUREMENT_BUILD_REQUIRED_SOURCE_OBJECT_MISSING",
            "bounded_sample_authorized": False,
            "canonical_source_verdict": "NOT_EVALUATED",
        }
    return {
        "classification": "READY_FOR_BOUNDED_SAMPLE_REVIEW_ONLY",
        "bounded_sample_authorized": False,
        "canonical_source_verdict": "NOT_EVALUATED",
    }


def run_audit(
    *,
    sample_date: str,
    profile: str,
    egress_usd_per_gib: float,
    client_factory: Callable[[str, str], Any],
) -> dict[str, Any]:
    sources: list[dict[str, Any]] = []
    for spec in source_specs(sample_date):
        try:
            client = client_factory(profile, spec.region)
            objects = list_requester_pays_objects(client, spec)
            sources.append(
                summarize_objects(spec, objects, egress_usd_per_gib=egress_usd_per_gib)
            )
        except BaseException as exc:  # botocore classes are optional at import time
            sources.append(
                {
                    **asdict(spec),
                    "status": "ACCESS_BLOCK",
                    **sanitize_aws_error(exc),
                    "object_count": None,
                    "total_bytes": None,
                    "downloaded_bytes": 0,
                }
            )
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "experiment_id": "LIQ-SOURCE-FEASIBILITY-20260823-V1",
        "test_type": "REQUESTER_PAYS_INVENTORY_ONLY",
        "runtime_authority": "NONE",
        "profile_name": profile,
        "sample_date": sample_date,
        "egress_usd_per_gib_assumption": egress_usd_per_gib,
        "sources": sources,
        "decision": evaluate_inventory(sources),
        "invariants": {
            "outcomes_read": False,
            "objects_downloaded": 0,
            "collector_changed": False,
            "v4_changed": False,
            "credentials_logged": False,
            "full_download_authorized": False,
        },
    }
    report["manifest_payload_sha256"] = canonical_sha256(report)
    return report


def boto3_client_factory(profile: str, region: str) -> Any:
    import boto3

    session = boto3.Session(profile_name=profile)
    return session.client("s3", region_name=region)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inventory-only requester-pays audit for liquidation source candidates"
    )
    parser.add_argument("--sample-date", default=DEFAULT_SAMPLE_DATE)
    parser.add_argument("--profile", default="liquidation-research")
    parser.add_argument("--egress-usd-per-gib", type=float, default=DEFAULT_EGRESS_USD_PER_GIB)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.egress_usd_per_gib < 0:
        parser.error("--egress-usd-per-gib must be non-negative")
    report = run_audit(
        sample_date=args.sample_date,
        profile=args.profile,
        egress_usd_per_gib=args.egress_usd_per_gib,
        client_factory=boto3_client_factory,
    )
    _atomic_write(args.report, json.dumps(report, indent=2, sort_keys=True).encode() + b"\n")
    print(
        json.dumps(
            {
                "report": str(args.report),
                "classification": report["decision"]["classification"],
                "objects_downloaded": report["invariants"]["objects_downloaded"],
                "manifest_payload_sha256": report["manifest_payload_sha256"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
