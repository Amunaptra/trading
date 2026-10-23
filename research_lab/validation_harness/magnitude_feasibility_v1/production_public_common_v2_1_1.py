from __future__ import annotations

import importlib.metadata
import platform
from pathlib import Path
from typing import Any

from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
    sha256_file,
)

from .production_public_common_v2 import (
    STAMP,
    ProductionPublicV2Error,
    canonical_sha256,
    load_json,
    load_yaml,
    verify_file_map,
)
from .production_public_common_v2_1 import (
    AMENDMENT_REL,
    CARD_REL,
    CORROBORATION_REL,
    OPERATOR_SEAL_REL,
    load_v2_1_contract,
)


ADDENDUM_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCoverageRepairAddendumV2_1_1.yaml"
)
CARD_V2_1_1_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCoverageRepairCardV2_1_1.yaml"
)
HEADER_EVIDENCE_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicVisionHeaderEvidenceV2_1_1.json"
)
OPERATOR_SEAL_V2_1_1_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCoverageRepairSealV2_1_1.json"
)
IMPLEMENTATION_SEAL_V2_1_1_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCoverageRepairImplementationSealV2_1_1.json"
)

EXPECTED_ADDENDUM_SHA256 = (
    "63b1f401506d5acb7d9505976d7ed36bbcd0aa6c3a5063830254c929afe5189e"
)
EXPECTED_CARD_V2_1_1_SHA256 = (
    "74f94a0ce0da99422efbd611e653bce279098df0f7f1e188850c641a3cec0c60"
)
EXPECTED_HEADER_EVIDENCE_SHA256 = (
    "b4afee89bca6584f3980079ca63bbfd678f26056a0e3dcf078d09180c60c0170"
)
EXPECTED_OPERATOR_SEAL_V2_1_1_SHA256 = (
    "d8e263ae956ede995a3d2405229aad3d564559162e311693f9c8e7a50166614d"
)
EXPECTED_FROZEN_FETCH_V2_SHA256 = (
    "ea674d7247be85a115dd3a9f23f11b571dc5e979c0d8dd8f6b7d1e8481253fb1"
)
EXPECTED_FROZEN_MERGE_V2_SHA256 = (
    "2e0c9b7a8566e9d61913c1c9a34e0ff0e723b56da30008dcf3ea3103fbf364cd"
)


def _assert_hash(path: Path, expected: str, label: str) -> None:
    actual = sha256_file(path)
    if actual != expected:
        raise ProductionPublicV2Error(
            f"{label} drift: expected={expected} actual={actual}"
        )


def load_v2_1_1_contract(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    root = root.resolve()
    contract, _ = load_v2_1_contract(root)
    for relative, expected, label in (
        (ADDENDUM_REL, EXPECTED_ADDENDUM_SHA256, "V2.1.1 addendum"),
        (CARD_V2_1_1_REL, EXPECTED_CARD_V2_1_1_SHA256, "V2.1.1 card"),
        (
            HEADER_EVIDENCE_REL,
            EXPECTED_HEADER_EVIDENCE_SHA256,
            "V2.1.1 header evidence",
        ),
        (
            OPERATOR_SEAL_V2_1_1_REL,
            EXPECTED_OPERATOR_SEAL_V2_1_1_SHA256,
            "V2.1.1 operator seal",
        ),
    ):
        _assert_hash(root / relative, expected, label)
    addendum = load_yaml(root / ADDENDUM_REL)
    evidence = load_json(root / HEADER_EVIDENCE_REL)
    seal = load_json(root / OPERATOR_SEAL_V2_1_1_REL)
    if (
        addendum.get("authority") != "VALIDATION_ONLY"
        or evidence.get("status") != "PRESEAL_EVIDENCE"
        or seal.get("status") != "OPERATOR_SEALED"
        or seal.get("authority") != "VALIDATION_ONLY"
        or seal.get("stamp") != STAMP
    ):
        raise ProductionPublicV2Error("V2.1.1 governance status drift")
    unsigned = dict(seal)
    signature = unsigned.pop("signature", {})
    if signature.get("seal_payload_sha256") != canonical_sha256(unsigned):
        raise ProductionPublicV2Error("V2.1.1 operator signature drift")
    artifacts = seal.get("sealed_artifacts", {})
    expected_artifacts = {
        "addendum": EXPECTED_ADDENDUM_SHA256,
        "card_preseal": EXPECTED_CARD_V2_1_1_SHA256,
        "vision_header_evidence": EXPECTED_HEADER_EVIDENCE_SHA256,
    }
    for key, digest in expected_artifacts.items():
        if artifacts.get(key, {}).get("sha256") != digest:
            raise ProductionPublicV2Error(
                f"V2.1.1 operator artifact drift: {key}"
            )
    for relative, expected, label in (
        (
            Path(
                "research_lab/validation_harness/"
                "magnitude_feasibility_v1/production_public_fetch_v2.py"
            ),
            EXPECTED_FROZEN_FETCH_V2_SHA256,
            "frozen V2 fetch",
        ),
        (
            Path(
                "research_lab/validation_harness/"
                "magnitude_feasibility_v1/production_public_merge_v2.py"
            ),
            EXPECTED_FROZEN_MERGE_V2_SHA256,
            "frozen V2 merge",
        ),
    ):
        _assert_hash(root / relative, expected, label)
    return contract, addendum


def verify_v2_1_1_implementation_seal(
    root: Path, expected_sha256: str
) -> dict[str, Any]:
    root = root.resolve()
    path = root / IMPLEMENTATION_SEAL_V2_1_1_REL
    _assert_hash(path, expected_sha256, "V2.1.1 implementation seal")
    seal = load_json(path)
    if (
        seal.get("schema_version")
        != "ProductionPublicCoverageRepairImplementationSealV2_1_1"
        or seal.get("status") != "FROZEN_BEFORE_RESUME"
        or seal.get("authority") != "VALIDATION_ONLY"
        or seal.get("stamp") != STAMP
        or seal.get("operator_seal_sha256")
        != EXPECTED_OPERATOR_SEAL_V2_1_1_SHA256
    ):
        raise ProductionPublicV2Error("V2.1.1 implementation status drift")
    unsigned = dict(seal)
    signature = unsigned.pop("signature", {})
    if signature.get("value") != canonical_sha256(unsigned):
        raise ProductionPublicV2Error("V2.1.1 implementation signature drift")
    actual_dependencies = {
        "python": platform.python_version(),
        "httpx": importlib.metadata.version("httpx"),
        "numpy": importlib.metadata.version("numpy"),
        "pandas": importlib.metadata.version("pandas"),
        "pyarrow": importlib.metadata.version("pyarrow"),
        "pyyaml": importlib.metadata.version("pyyaml"),
    }
    if seal.get("runtime_dependencies") != actual_dependencies:
        raise ProductionPublicV2Error("V2.1.1 dependency drift")
    required = {
        ADDENDUM_REL.as_posix(),
        CARD_V2_1_1_REL.as_posix(),
        HEADER_EVIDENCE_REL.as_posix(),
        OPERATOR_SEAL_V2_1_1_REL.as_posix(),
        AMENDMENT_REL.as_posix(),
        CARD_REL.as_posix(),
        CORROBORATION_REL.as_posix(),
        OPERATOR_SEAL_REL.as_posix(),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_common_v2_1_1.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_fetch_v2_1.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_merge_v2_1.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "run_coverage_repaired_v2_1.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "create_production_public_implementation_seal_v2_1_1.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "coverage_merge.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "integrity.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "path_replay.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "report.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "run_coverage_repaired.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "run_feasibility.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/tests/"
            "test_production_public_v2_1_1.py"
        ),
    }
    files = seal.get("files", {})
    missing = sorted(required - set(files))
    if missing:
        raise ProductionPublicV2Error(
            f"V2.1.1 implementation omits critical files: {missing}"
        )
    verify_file_map(root, files, "V2.1.1 implementation seal")
    return seal
