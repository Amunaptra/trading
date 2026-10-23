from __future__ import annotations

import importlib.metadata
import platform
from pathlib import Path
from typing import Any

from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
    sha256_file,
)

from .production_public_common_v2 import (
    FETCH_ROOT_REL as V2_FETCH_ROOT_REL,
    INPUT_MANIFEST_REL,
    INPUT_SNAPSHOT_REL,
    MAGNITUDE_CONTRACT_REL,
    RUN1_ATTEMPT_REL,
    RUN1_REPORT_REL,
    STAMP,
    ProductionPublicV2Error,
    canonical_sha256,
    load_frozen_contract,
    load_json,
    load_yaml,
    verify_file_map,
    verify_implementation_seal as verify_v2_implementation_seal,
)


AMENDMENT_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCoverageRepairAmendmentV2_1.yaml"
)
CARD_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCoverageRepairCardV2_1.yaml"
)
CORROBORATION_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicFundingEmptyCorroborationV2_1.json"
)
OPERATOR_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCoverageRepairSealV2_1.json"
)
IMPLEMENTATION_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCoverageRepairImplementationSealV2_1.json"
)
RUN2_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/DataCoverageRun2SealV2_1.json"
)
FETCH_ROOT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "backfill_overlay_v2_1"
)
CARRY_MANIFEST_REL = FETCH_ROOT_REL / "kline_carry_forward_manifest.json"
AERGO_COMPLETION_PLAN_REL = (
    FETCH_ROOT_REL / "bounded_aergo_completion_plan.json"
)
FUNDING_FETCH_REPORT_REL = FETCH_ROOT_REL / "funding_fetch_report.json"
MERGED_ROOT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "merged_snapshot_v2_1"
)
RUN2_OUTPUT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "outputs/run2_v2_1"
)

EXPECTED_AMENDMENT_SHA256 = (
    "5fcb81cb6ed8c6ff384df535f69cecc09b13c55e68c811acdb5388da14002174"
)
EXPECTED_CARD_SHA256 = (
    "d41d13b876ef2775638024acc7c43f94786dc1d760b002751382a9b9f8416a88"
)
EXPECTED_CORROBORATION_SHA256 = (
    "877a7790cb990263be8b3b06b107da5a97225f7f22e04aa454582902b13cabd1"
)
EXPECTED_OPERATOR_SEAL_SHA256 = (
    "94231dbba5f2d835e76d1f72e2eaaf229192bdb9cc0b221e29ee8353a9e11ae5"
)
EXPECTED_V2_IMPLEMENTATION_SEAL_SHA256 = (
    "81846d0a53948a96c190a134fd69a0682cf3b95dc71b1192bd9a4db0cdc75f10"
)
EXPECTED_V2_FETCH_PLAN_FILE_SHA256 = (
    "99312062c8335ad970557bcdd4fd09f8d30b1cca799975be85e5d9eda6fdd9b4"
)
EXPECTED_V2_FETCH_PLAN_PAYLOAD_SHA256 = (
    "19312f16de4869969cdba0679986d83ea3aa60c5068aba1d6468d7d228d6ec28"
)
OBSERVED_EMPTY_SYMBOLS = frozenset(
    {"FISUSDT", "FXSUSDT", "PORT3USDT", "QUICKUSDT", "SLERFUSDT"}
)
EXPECTED_FUNDING_SYMBOLS = 464
EXPECTED_SELECTION_UNITS = 18_706
EXPECTED_PRECOMPLETION_UNITS = 18_608
EXPECTED_AERGO_COMPLETION = {"15m": 51, "1h": 47}


def _assert_hash(path: Path, expected: str, label: str) -> None:
    actual = sha256_file(path)
    if actual != expected:
        raise ProductionPublicV2Error(
            f"{label} drift: expected={expected} actual={actual}"
        )


def load_v2_1_operator_seal(root: Path) -> dict[str, Any]:
    root = root.resolve()
    path = root / OPERATOR_SEAL_REL
    _assert_hash(path, EXPECTED_OPERATOR_SEAL_SHA256, "V2.1 operator seal")
    seal = load_json(path)
    if (
        seal.get("schema_version")
        != "ProductionPublicCoverageRepairSealV2_1"
        or seal.get("status") != "OPERATOR_SEALED"
        or seal.get("authority") != "VALIDATION_ONLY"
        or seal.get("stamp") != STAMP
    ):
        raise ProductionPublicV2Error("V2.1 operator seal status drift")
    signature = seal.get("signature", {})
    unsigned = dict(seal)
    unsigned.pop("signature", None)
    if signature.get("seal_payload_sha256") != canonical_sha256(unsigned):
        raise ProductionPublicV2Error("V2.1 operator seal signature drift")
    expected = {
        "amendment": EXPECTED_AMENDMENT_SHA256,
        "card_preseal": EXPECTED_CARD_SHA256,
        "funding_empty_corroboration": EXPECTED_CORROBORATION_SHA256,
    }
    artifacts = seal.get("sealed_artifacts", {})
    for key, digest in expected.items():
        if artifacts.get(key, {}).get("sha256") != digest:
            raise ProductionPublicV2Error(
                f"V2.1 operator seal artifact drift: {key}"
            )
    return seal


def load_v2_1_contract(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    root = root.resolve()
    contract = load_frozen_contract(root)
    verify_v2_implementation_seal(
        root, EXPECTED_V2_IMPLEMENTATION_SEAL_SHA256
    )
    for relative, expected, label in (
        (AMENDMENT_REL, EXPECTED_AMENDMENT_SHA256, "V2.1 amendment"),
        (CARD_REL, EXPECTED_CARD_SHA256, "V2.1 card"),
        (
            CORROBORATION_REL,
            EXPECTED_CORROBORATION_SHA256,
            "V2.1 corroboration",
        ),
    ):
        _assert_hash(root / relative, expected, label)
    amendment = load_yaml(root / AMENDMENT_REL)
    corroboration = load_json(root / CORROBORATION_REL)
    if amendment.get("authority") != "VALIDATION_ONLY":
        raise ProductionPublicV2Error("V2.1 amendment authority drift")
    if not corroboration.get("summary", {}).get("all_expected_404"):
        raise ProductionPublicV2Error("V2.1 corroboration drift")
    load_v2_1_operator_seal(root)
    return contract, amendment


def verify_v2_1_implementation_seal(
    root: Path, expected_sha256: str
) -> dict[str, Any]:
    root = root.resolve()
    path = root / IMPLEMENTATION_SEAL_REL
    _assert_hash(path, expected_sha256, "V2.1 implementation seal")
    seal = load_json(path)
    if (
        seal.get("schema_version")
        != "ProductionPublicCoverageRepairImplementationSealV2_1"
        or seal.get("status") != "FROZEN_BEFORE_FETCH"
        or seal.get("authority") != "VALIDATION_ONLY"
        or seal.get("stamp") != STAMP
    ):
        raise ProductionPublicV2Error("V2.1 implementation seal status drift")
    if (
        seal.get("operator_seal_sha256")
        != EXPECTED_OPERATOR_SEAL_SHA256
    ):
        raise ProductionPublicV2Error("V2.1 implementation lineage drift")
    if (
        seal.get("v2_fetch_plan_file_sha256")
        != EXPECTED_V2_FETCH_PLAN_FILE_SHA256
    ):
        raise ProductionPublicV2Error("V2 fetch-plan whole-file drift")
    signature = seal.get("signature", {})
    unsigned = dict(seal)
    unsigned.pop("signature", None)
    if signature.get("value") != canonical_sha256(unsigned):
        raise ProductionPublicV2Error("V2.1 implementation signature drift")
    actual_dependencies = {
        "python": platform.python_version(),
        "httpx": importlib.metadata.version("httpx"),
        "numpy": importlib.metadata.version("numpy"),
        "pandas": importlib.metadata.version("pandas"),
        "pyarrow": importlib.metadata.version("pyarrow"),
        "pyyaml": importlib.metadata.version("pyyaml"),
    }
    if seal.get("runtime_dependencies") != actual_dependencies:
        raise ProductionPublicV2Error("V2.1 dependency drift")
    files = seal.get("files", {})
    required = {
        AMENDMENT_REL.as_posix(),
        CARD_REL.as_posix(),
        CORROBORATION_REL.as_posix(),
        OPERATOR_SEAL_REL.as_posix(),
        MAGNITUDE_CONTRACT_REL.as_posix(),
        INPUT_MANIFEST_REL.as_posix(),
        RUN1_ATTEMPT_REL.as_posix(),
        RUN1_REPORT_REL.as_posix(),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_common_v2.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_fetch_v2.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_merge_v2.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "production_public_common_v2_1.py"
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
            "create_production_public_implementation_seal_v2_1.py"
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
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "tests/test_production_public_v2_1.py"
        ),
    }
    missing = sorted(required - set(files))
    if missing:
        raise ProductionPublicV2Error(
            f"V2.1 implementation seal omits critical files: {missing}"
        )
    if (
        seal.get("amendment_sha256") != EXPECTED_AMENDMENT_SHA256
        or seal.get("card_sha256") != EXPECTED_CARD_SHA256
        or seal.get("corroboration_sha256")
        != EXPECTED_CORROBORATION_SHA256
    ):
        raise ProductionPublicV2Error(
            "V2.1 implementation sealed-artifact drift"
        )
    verify_file_map(root, files, "V2.1 implementation seal")
    return seal
