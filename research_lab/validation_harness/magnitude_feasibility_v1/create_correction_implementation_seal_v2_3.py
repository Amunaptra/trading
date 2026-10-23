from __future__ import annotations

import importlib.metadata
import json
import os
import platform
from pathlib import Path
from typing import Any

from .correction_v2_3 import (
    AUTHORITY,
    BASE_MANIFEST_REL,
    CARD_REL,
    CONTRACT_REL,
    CORRECTED_RUN_REL,
    EXPECTED_OPERATOR_SEAL_SHA256,
    FINALITY_EXPOSURE_REL,
    FINALITY_LEDGER_REL,
    FROZEN_SOURCE_SHA256,
    IMPLEMENTATION_SEAL_REL,
    OLD_RUN_REL,
    OPERATOR_SEAL_REL,
    PACKAGE_REL,
    PLAN_REL,
    STAMP,
    CorrectionContractError,
    canonical_sha256,
    load_json,
    sha256_file,
    verify_operator_scope,
)


PRE_RUN_REVIEW_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCorrectionImplementationReviewV2_3.json"
)
CURRENT_CODE_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "correction_v2_3.py"
)
GENERATOR_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "create_correction_implementation_seal_v2_3.py"
)
TEST_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "tests/test_correction_v2_3.py"
)
PINNED = (
    PLAN_REL,
    CONTRACT_REL,
    CARD_REL,
    OPERATOR_SEAL_REL,
    Path(
        "docs/arch/magnitude_feasibility_v1/"
        "ProductionPublicCorrectionIndependentReviewV2_3.json"
    ),
    Path(
        "docs/arch/magnitude_feasibility_v1/"
        "ProductionPublicCorrectionClaudeReviewV2_3.json"
    ),
    Path(
        "docs/arch/magnitude_feasibility_v1/"
        "ProductionPublicCorrectionDeltaReviewV2_3.json"
    ),
    PRE_RUN_REVIEW_REL,
    Path(
        "docs/arch/magnitude_feasibility_v1/"
        "MagnitudeFeasibilityContractV1.yaml"
    ),
    Path("docs/arch/contracts/MarketRegimeV1.yaml"),
    Path("docs/arch/contracts/CostModelV1.yaml"),
    BASE_MANIFEST_REL,
    FINALITY_LEDGER_REL,
    FINALITY_EXPOSURE_REL,
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "finality_audit_v2_2/finality_summary.json"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "finality_audit_v2_2/independent_recalc.json"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "finality_audit_v2_2/signed_report.json"
    ),
    OLD_RUN_REL / "attempt_ledger.parquet",
    OLD_RUN_REL / "paired_outcomes.parquet",
    OLD_RUN_REL / "signed_report.json",
    CURRENT_CODE_REL,
    GENERATOR_REL,
    TEST_REL,
    *(Path(relative) for relative in FROZEN_SOURCE_SHA256),
)


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    if temporary.exists():
        raise CorrectionContractError(f"stale seal temp file: {temporary}")
    try:
        with temporary.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _verify_review(path: Path) -> dict[str, Any]:
    review = load_json(path)
    counts = review.get("finding_counts")
    if (
        review.get("schema_version")
        != "ProductionPublicCorrectionImplementationReviewV2_3"
        or review.get("verdict") != "PASS_PRE_RUN"
        or review.get("stamp") != STAMP
        or counts != {"blocker": 0, "high": 0, "medium": 0, "low": 0}
    ):
        raise CorrectionContractError(
            "V2.3 pre-run implementation review is not all-zero PASS"
        )
    return review


def build(root: Path) -> tuple[Path, str]:
    root = root.resolve()
    verify_operator_scope(root)
    if (root / CORRECTED_RUN_REL).exists() or (root / PACKAGE_REL).exists():
        raise CorrectionContractError(
            "corrected output exists before implementation seal"
        )
    for relative in PINNED:
        if not (root / relative).is_file():
            raise CorrectionContractError(f"pinned file missing: {relative}")
    _verify_review(root / PRE_RUN_REVIEW_REL)
    files = {
        relative.as_posix(): sha256_file(root / relative)
        for relative in PINNED
    }
    for relative, expected in FROZEN_SOURCE_SHA256.items():
        if files.get(relative) != expected:
            raise CorrectionContractError(
                f"frozen source drift before implementation seal: {relative}"
            )
    seal: dict[str, Any] = {
        "schema_version": "ProductionPublicCorrectionImplementationSealV2_3",
        "status": "FROZEN_BEFORE_CORRECTED_COMPUTE",
        "authority": AUTHORITY,
        "stamp": STAMP,
        "operator_seal_sha256": EXPECTED_OPERATOR_SEAL_SHA256,
        "files": files,
        "runtime_dependencies": {
            "python": platform.python_version(),
            "numpy": importlib.metadata.version("numpy"),
            "pandas": importlib.metadata.version("pandas"),
            "pyarrow": importlib.metadata.version("pyarrow"),
            "pyyaml": importlib.metadata.version("pyyaml"),
        },
        "frozen_scope": {
            "overlay_keys": 452,
            "exposed_attempts": 5050,
            "attempts": 727201,
            "included_attempts": 469460,
            "network": "FORBIDDEN",
            "old_output_mutation": "FORBIDDEN",
            "run2": "FORBIDDEN",
            "v4_shadow_capital": "FORBIDDEN",
            "authoritative_pass_during_compute": False,
        },
    }
    seal["signature"] = {
        "algorithm": "sha256_canonical_json_excluding_signature",
        "signer": "OpenAI Codex",
        "value": canonical_sha256(seal),
    }
    path = root / IMPLEMENTATION_SEAL_REL
    payload = (
        json.dumps(seal, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    )
    if path.exists():
        if path.read_bytes() != payload:
            raise CorrectionContractError("implementation seal conflicts")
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
