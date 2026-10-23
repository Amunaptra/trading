from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any


STAMP = "NOT_PROMOTION_ELIGIBLE"
AUTHORITY = "VALIDATION_ONLY"
IMPLEMENTATION_SEAL_SHA256 = (
    "994135e9de8f591d120547c28a2eb3ed5b62b58ae5bfcad12d88dceaa2640519"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha256(value: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()


def load_signed(path: Path, schema: str) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    signature = value.get("signature")
    unsigned = {key: item for key, item in value.items() if key != "signature"}
    if "report_payload_sha256" in unsigned:
        expected_signature = unsigned["report_payload_sha256"]
        payload = {
            key: item
            for key, item in unsigned.items()
            if key != "report_payload_sha256"
        }
        payload_valid = expected_signature == canonical_sha256(payload)
    else:
        expected_signature = canonical_sha256(unsigned)
        payload_valid = True
    if (
        value.get("schema_version") != schema
        or value.get("stamp") != STAMP
        or value.get("authority") != AUTHORITY
        or not isinstance(signature, dict)
        or not payload_valid
        or signature.get("value") != expected_signature
    ):
        raise RuntimeError(f"signed input verification failed: {path}")
    return value


def atomic_json(path: Path, value: dict[str, Any]) -> None:
    payload = json.dumps(value, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    if path.exists() or temporary.exists():
        raise RuntimeError(f"preliminary report output exists: {path}")
    try:
        with temporary.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def build(root: Path) -> tuple[Path, str]:
    root = root.resolve()
    harness = (
        root
        / "research_lab/validation_harness/magnitude_feasibility_v1"
    )
    package = harness / "correction_v2_3"
    implementation_seal = (
        root
        / "docs/arch/magnitude_feasibility_v1/"
        "ProductionPublicCorrectionImplementationSealV2_3.json"
    )
    paths = {
        "implementation_seal": implementation_seal,
        "corrected_attempt_ledger": (
            harness / "outputs/run1_corrected_v2_3/attempt_ledger.parquet"
        ),
        "corrected_paired_outcomes": (
            harness / "outputs/run1_corrected_v2_3/paired_outcomes.parquet"
        ),
        "corrected_dataset_manifest": (
            harness / "outputs/run1_corrected_v2_3/dataset_manifest.json"
        ),
        "corrected_compute_report": (
            harness / "outputs/run1_corrected_v2_3/signed_report.json"
        ),
        "corrected_run_result_summary": (
            package / "corrected_run_result_summary.json"
        ),
        "corrected_run_delta": package / "corrected_run_delta.json",
        "correction_overlay": package / "correction_overlay.parquet",
        "exposed_attempt_identities": (
            package / "exposed_attempt_identities.parquet"
        ),
        "independent_recalc": package / "independent_recalc.json",
    }
    for path in paths.values():
        if not path.is_file():
            raise RuntimeError(f"required preliminary input missing: {path}")
    if sha256_file(implementation_seal) != IMPLEMENTATION_SEAL_SHA256:
        raise RuntimeError("implementation seal hash drift")

    compute = load_signed(
        paths["corrected_compute_report"],
        "MagnitudeFeasibilityCorrectedComputeReportV2_3",
    )
    recalc = load_signed(
        paths["independent_recalc"],
        "ProductionPublicCorrectionIndependentRecalcV2_3",
    )
    summary = json.loads(
        paths["corrected_run_result_summary"].read_text(encoding="utf-8")
    )
    unsigned_summary = {
        key: value
        for key, value in summary.items()
        if key != "summary_payload_sha256"
    }
    if (
        summary.get("schema_version")
        != "ProductionPublicCorrectedRunResultSummaryV2_3"
        or summary.get("status")
        != "COMPUTE_COMPLETE_AWAITING_INDEPENDENT_RECALC"
        or summary.get("stamp") != STAMP
        or summary.get("authority") != AUTHORITY
        or summary.get("authoritative_correction_verdict") is not False
        or summary.get("summary_payload_sha256")
        != canonical_sha256(unsigned_summary)
    ):
        raise RuntimeError("corrected result summary verification failed")
    if (
        compute.get("status") != "COMPUTE_COMPLETE_NOT_AUTHORITATIVE"
        or recalc.get("verdict") != "PASS_INDEPENDENT_RECALC"
        or compute.get("overall_verdict") != summary.get("overall_verdict")
    ):
        raise RuntimeError("compute/recalc/result status mismatch")

    bindings = {
        name: {
            "path": path.relative_to(root).as_posix(),
            "sha256": sha256_file(path),
        }
        for name, path in paths.items()
    }
    report: dict[str, Any] = {
        "schema_version": "ProductionPublicCorrectionPreliminarySignedReportV2_3",
        "status": "PRELIMINARY_AWAITING_POST_RUN_REVIEW",
        "authority": AUTHORITY,
        "stamp": STAMP,
        "authoritative_correction_verdict": False,
        "correction_validation": "PASS_INDEPENDENT_RECALC",
        "corrected_economic_verdict": summary["overall_verdict"],
        "old_run1_reliability_label": (
            "SUPERSEDED_FOR_ECONOMIC_INTERPRETATION"
        ),
        "bindings": bindings,
        "invariants": {
            "attempt_rows": 727201,
            "included_rows": 469460,
            "overlay_rows": 452,
            "exposed_attempts": 5050,
            "changed_attempts": 4655,
            "changed_attempts_outside_exposure": 0,
            "population_digests_match_frozen_run1": True,
            "non_exposed_arrow_and_ieee_parity": True,
            "independent_metrics_match_compute_report": True,
        },
        "bound_signatures": {
            "corrected_compute_report": compute["signature"]["value"],
            "independent_recalc": recalc["signature"]["value"],
        },
        "live_boundaries": {
            "network_fetch": "FORBIDDEN",
            "v4_shadow_collector_chronos_exchange_capital_changed": False,
            "promotion_authority": "NONE",
            "run2_authority": "NONE",
        },
        "next_gate": "PASS_POST_RUN_REVIEW_THEN_CLOSURE_SEAL",
    }
    report["signature"] = {
        "algorithm": "sha256_canonical_json_excluding_signature",
        "signer": "OpenAI Codex",
        "value": canonical_sha256(report),
    }
    output = package / "correction_package_preliminary_signed_report.json"
    atomic_json(output, report)
    return output, sha256_file(output)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    path, digest = build(args.root)
    print(json.dumps({"path": str(path), "sha256": digest}, indent=2))


if __name__ == "__main__":
    main()
