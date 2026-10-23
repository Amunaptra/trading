from __future__ import annotations

import importlib.metadata
import json
import os
import platform
from pathlib import Path
from typing import Any

from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
    sha256_file,
)

from .production_public_common_v2 import (
    STAMP,
    ResumeValidationError,
    canonical_sha256,
)
from .production_public_common_v2_2 import (
    AUDIT_ROOT_REL,
    CARD_REL,
    CONTRACT_REL,
    DAY_PLAN_REL,
    IMPLEMENTATION_SEAL_REL,
    OPERATOR_SEAL_REL,
    PATH_MANIFEST_REL,
    PATH_PARQUET_REL,
    PLAN_REL,
    RUN1_ATTEMPT_REL,
    RUN1_PAIRED_REL,
    load_v2_2_contract,
)


CLAUDE_REVIEW_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicFinalityAuditClaudeReviewV2_2.json"
)
PINNED = (
    PLAN_REL,
    CONTRACT_REL,
    CARD_REL,
    OPERATOR_SEAL_REL,
    PATH_MANIFEST_REL,
    PATH_PARQUET_REL,
    DAY_PLAN_REL,
    RUN1_ATTEMPT_REL,
    RUN1_PAIRED_REL,
    Path(
        "docs/arch/magnitude_feasibility_v1/"
        "InputSnapshotManifestV1.json"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "backfill_overlay_v2_1/kline_carry_forward_manifest.json"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "production_public_common_v2.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "production_public_common_v2_1.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "production_public_common_v2_1_1.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "production_public_fetch_v2.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "production_public_fetch_v2_1.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "production_public_merge_v2.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "production_public_common_v2_2.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "finality_audit_v2_2.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "create_finality_audit_implementation_seal_v2_2.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "tests/test_finality_audit_v2_2.py"
    ),
    AUDIT_ROOT_REL / "sealed_plan_verification.json",
    AUDIT_ROOT_REL / "reuse_verification.json",
    CLAUDE_REVIEW_REL,
)


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    if temp.exists():
        raise ResumeValidationError(f"stale temp file: {temp}")
    try:
        with temp.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def build(root: Path) -> tuple[Path, str]:
    root = root.resolve()
    _, operator_seal = load_v2_2_contract(root)
    audit_root = root / AUDIT_ROOT_REL
    forbidden_before_seal = (
        audit_root / "request_ledger.jsonl",
        audit_root / "fetch_report.json",
        audit_root / "finality_ledger.parquet",
        audit_root / "finality_summary.json",
        audit_root / "signed_report.json",
    )
    if any(path.exists() for path in forbidden_before_seal):
        raise ResumeValidationError(
            "network or post-fetch artifact exists before implementation seal"
        )
    day_markers = audit_root / "markers" / "days"
    if day_markers.exists() and any(day_markers.iterdir()):
        raise ResumeValidationError("day marker exists before implementation seal")
    for relative in PINNED:
        if not (root / relative).is_file():
            raise ResumeValidationError(f"pinned file missing: {relative}")
    review = json.loads((root / CLAUDE_REVIEW_REL).read_text(encoding="utf-8"))
    if (
        review.get("verdict") != "PASS_PRE_FETCH"
        or review.get("stamp") != STAMP
        or review.get("finding_counts")
        != {"blocker": 0, "high": 0, "medium": 0, "low": 0}
    ):
        raise ResumeValidationError("Claude pre-fetch review is not passing")
    files = {
        relative.as_posix(): sha256_file(root / relative)
        for relative in PINNED
    }
    seal: dict[str, Any] = {
        "schema_version": (
            "ProductionPublicFinalityAuditImplementationSealV2_2"
        ),
        "status": "FROZEN_BEFORE_FIRST_ADDITIONAL_REQUEST",
        "authority": "VALIDATION_ONLY",
        "stamp": STAMP,
        "operator_seal_sha256": sha256_file(root / OPERATOR_SEAL_REL),
        "operator_seal_payload_sha256": operator_seal["signature"][
            "seal_payload_sha256"
        ],
        "files": files,
        "runtime_dependencies": {
            "python": platform.python_version(),
            "httpx": importlib.metadata.version("httpx"),
            "numpy": importlib.metadata.version("numpy"),
            "pandas": importlib.metadata.version("pandas"),
            "pyarrow": importlib.metadata.version("pyarrow"),
            "pyyaml": importlib.metadata.version("pyyaml"),
        },
        "frozen_scope": {
            "total_unique_audit_keys": 1878461,
            "total_utc_day_units": 31027,
            "verified_reuse_units": 1280,
            "additional_fetch_units": 29747,
            "corrected_snapshot": "FORBIDDEN",
            "economic_outcome_calculation": "FORBIDDEN",
            "run1_or_run2_replay": "FORBIDDEN",
            "capital_connection": "FORBIDDEN",
        },
    }
    seal["signature"] = {
        "method": "sha256-canonical-json-without-signature",
        "signer": "OpenAI Codex",
        "value": canonical_sha256(seal),
    }
    path = root / IMPLEMENTATION_SEAL_REL
    payload = json.dumps(
        seal, indent=2, sort_keys=True
    ).encode("utf-8") + b"\n"
    if path.exists():
        if path.read_bytes() != payload:
            raise ResumeValidationError("implementation seal conflicts")
    else:
        _atomic_write(path, payload)
    return path, sha256_file(path)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    path, digest = build(args.root)
    print(json.dumps({"path": str(path), "sha256": digest}, indent=2))


if __name__ == "__main__":
    main()
