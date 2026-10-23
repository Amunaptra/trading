from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any


STAMP = "NOT_PROMOTION_ELIGIBLE"
AUTHORITY = "VALIDATION_ONLY"
PRELIMINARY_SHA256 = (
    "f2b7358e279478faf986c3556a84f05bb362f4d4886261e1afe5b8ca09451d52"
)
PRELIMINARY_SIGNATURE = (
    "65e1f779a23ee1aa58b800d6417f41dd61477b600d749edbe4807c63856ebec1"
)
POST_RUN_REVIEW_SHA256 = (
    "9053c417808081f4b9f6e57ed60e4d7e64728f74ffdd504fa268cc5c7f35a0ce"
)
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


def verify_signed(
    value: dict[str, Any], *, expected_schema: str
) -> None:
    signature = value.get("signature")
    unsigned = {key: item for key, item in value.items() if key != "signature"}
    if (
        value.get("schema_version") != expected_schema
        or value.get("stamp") != STAMP
        or value.get("authority") != AUTHORITY
        or not isinstance(signature, dict)
        or signature.get("value") != canonical_sha256(unsigned)
    ):
        raise RuntimeError(f"signature/status drift: {expected_schema}")


def atomic_json(path: Path, value: dict[str, Any]) -> None:
    payload = json.dumps(value, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    if path.exists() or temporary.exists():
        raise RuntimeError(f"closure output exists: {path}")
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
    package = (
        root
        / "research_lab/validation_harness/magnitude_feasibility_v1/"
        "correction_v2_3"
    )
    preliminary_path = (
        package / "correction_package_preliminary_signed_report.json"
    )
    review_path = package / "post_run_independent_review.json"
    implementation_path = (
        root
        / "docs/arch/magnitude_feasibility_v1/"
        "ProductionPublicCorrectionImplementationSealV2_3.json"
    )
    expected = {
        preliminary_path: PRELIMINARY_SHA256,
        review_path: POST_RUN_REVIEW_SHA256,
        implementation_path: IMPLEMENTATION_SEAL_SHA256,
    }
    for path, digest in expected.items():
        if not path.is_file() or sha256_file(path) != digest:
            raise RuntimeError(f"closure input hash drift: {path}")

    preliminary = json.loads(
        preliminary_path.read_text(encoding="utf-8")
    )
    review = json.loads(review_path.read_text(encoding="utf-8"))
    verify_signed(
        preliminary,
        expected_schema="ProductionPublicCorrectionPreliminarySignedReportV2_3",
    )
    verify_signed(
        review,
        expected_schema="ProductionPublicCorrectionPostRunIndependentReviewV2_3",
    )
    if (
        preliminary.get("status")
        != "PRELIMINARY_AWAITING_POST_RUN_REVIEW"
        or preliminary.get("authoritative_correction_verdict") is not False
        or preliminary.get("signature", {}).get("value")
        != PRELIMINARY_SIGNATURE
        or preliminary.get("correction_validation")
        != "PASS_INDEPENDENT_RECALC"
        or review.get("verdict") != "PASS_POST_RUN"
        or review.get("finding_counts")
        != {"blocker": 0, "high": 0, "medium": 0, "low": 0}
    ):
        raise RuntimeError("closure gate status drift")

    seal: dict[str, Any] = {
        "schema_version": "ProductionPublicCorrectionClosureSealV2_3",
        "status": "CLOSED",
        "authority": AUTHORITY,
        "stamp": STAMP,
        "authoritative_correction_verdict": "PASS_CORRECTED_RUN1_REDERIVED",
        "corrected_economic_verdict": preliminary[
            "corrected_economic_verdict"
        ],
        "bindings": {
            "correction_package_preliminary_signed_report_file_sha256": (
                PRELIMINARY_SHA256
            ),
            "correction_package_preliminary_signed_report_canonical_signature": (
                PRELIMINARY_SIGNATURE
            ),
            "post_run_independent_review_file_sha256": (
                POST_RUN_REVIEW_SHA256
            ),
            "implementation_seal_sha256": IMPLEMENTATION_SEAL_SHA256,
        },
        "invariants": preliminary["invariants"],
        "interpretation": {
            "correction_chain_validated": True,
            "economic_result": "INSUFFICIENT_CAPACITY",
            "promotion_authority": "NONE",
            "run2_authority": "NONE",
            "v4_shadow_capital_authority": "NONE",
        },
        "next_step": (
            "separate operator architecture decision from corrected run1 evidence"
        ),
    }
    seal["signature"] = {
        "algorithm": "sha256_canonical_json_excluding_signature",
        "signer": "OpenAI Codex",
        "value": canonical_sha256(seal),
    }
    output = package / "closure_seal.json"
    atomic_json(output, seal)
    return output, sha256_file(output)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    path, digest = build(args.root)
    print(json.dumps({"path": str(path), "sha256": digest}, indent=2))


if __name__ == "__main__":
    main()
