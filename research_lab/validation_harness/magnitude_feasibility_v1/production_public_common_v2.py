from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import yaml

from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
    sha256_file,
)


CONTRACT_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCoverageRepairContractV2.yaml"
)
CARD_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCoverageRepairCardV2.yaml"
)
OPERATOR_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCoverageRepairSealV2.json"
)
IMPLEMENTATION_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCoverageRepairImplementationSealV2.json"
)
RUN2_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/DataCoverageRun2SealV2.json"
)
MAGNITUDE_CONTRACT_REL = Path(
    "docs/arch/magnitude_feasibility_v1/MagnitudeFeasibilityContractV1.yaml"
)
INPUT_MANIFEST_REL = Path(
    "docs/arch/magnitude_feasibility_v1/InputSnapshotManifestV1.json"
)
RUN1_ATTEMPT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "outputs/run1/attempt_ledger.parquet"
)
RUN1_REPORT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "outputs/run1/signed_report.json"
)
INPUT_SNAPSHOT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/input_snapshot"
)
FETCH_ROOT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "backfill_overlay_v2"
)
MERGED_ROOT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "merged_snapshot_v2"
)
RUN2_OUTPUT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/outputs/run2_v2"
)

STAMP = "NOT_PROMOTION_ELIGIBLE"
FAPI_HOST = "fapi.binance.com"
FAPI_BASE_URL = f"https://{FAPI_HOST}"
VISION_HOST = "data.binance.vision"
VISION_BASE_URL = f"https://{VISION_HOST}"
TIMEFRAME_MS = {"15m": 15 * 60 * 1000, "1h": 60 * 60 * 1000}

EXPECTED_CONTRACT_SHA256 = (
    "e87ce358e08b5c9a4b7f4522624f42179f2efec227a594dfbe0a47b71b81c77b"
)
EXPECTED_CARD_SHA256 = (
    "b309e25152f4ec1694ae0b479c93cfa0f28ece3737e246a45bc24e7fe9d68d56"
)
EXPECTED_OPERATOR_SEAL_SHA256 = (
    "018b322b6305378ca18a992b0823446549921a4dee7fbf3d07d10f458209c494"
)
EXPECTED_MAGNITUDE_CONTRACT_SHA256 = (
    "f4c1e91cf5e1f0900b4dfff2e041f80dbc8a784be7f794b38ee9c924cf663fb8"
)
EXPECTED_RUN1_IMPLEMENTATION_SEAL_SHA256 = (
    "b5505e01ab4c07b1206916fdd3c84b66dc27eb71296c6613ba50c12496dafb5c"
)


class ProductionPublicV2Error(RuntimeError):
    pass


class SourceAuthorityViolation(ProductionPublicV2Error):
    pass


class ResponseContractViolation(ProductionPublicV2Error):
    pass


class ResumeValidationError(ProductionPublicV2Error):
    pass


class UnresolvedSeriesFailure(ProductionPublicV2Error):
    pass


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_utc_ms(value: str) -> int:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    return int(parsed.timestamp() * 1000)


def load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ProductionPublicV2Error(f"expected JSON object: {path}")
    return payload


def load_yaml(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ProductionPublicV2Error(f"expected YAML object: {path}")
    return payload


def _assert_file_hash(path: Path, expected: str, label: str) -> None:
    actual = sha256_file(path)
    if actual != expected:
        raise ProductionPublicV2Error(
            f"{label} drift: expected={expected} actual={actual}"
        )


def load_frozen_contract(root: Path) -> dict[str, Any]:
    root = root.resolve()
    contract_path = root / CONTRACT_REL
    card_path = root / CARD_REL
    seal_path = root / OPERATOR_SEAL_REL
    _assert_file_hash(contract_path, EXPECTED_CONTRACT_SHA256, "V2 contract")
    _assert_file_hash(card_path, EXPECTED_CARD_SHA256, "V2 card")
    _assert_file_hash(
        seal_path, EXPECTED_OPERATOR_SEAL_SHA256, "V2 operator seal"
    )
    contract = load_yaml(contract_path)
    seal = load_json(seal_path)
    if contract.get("status") != "OPERATOR_SEALED_FOR_ONE_OFFLINE_VALIDATION_RUN":
        raise ProductionPublicV2Error("V2 contract is not operator-sealed")
    if contract.get("authority") != "VALIDATION_ONLY":
        raise ProductionPublicV2Error("V2 authority drift")
    if contract.get("stamp") != STAMP:
        raise ProductionPublicV2Error("V2 promotion stamp drift")
    if seal.get("status") != "OPERATOR_SEALED":
        raise ProductionPublicV2Error("operator seal status drift")
    sealed = seal.get("sealed_artifacts", {})
    expected = {
        "contract_sha256": EXPECTED_CONTRACT_SHA256,
        "card_sha256": EXPECTED_CARD_SHA256,
    }
    if any(sealed.get(key) != value for key, value in expected.items()):
        raise ProductionPublicV2Error("operator seal artifact map drift")
    source = contract["source_authority"]
    if source["fapi_rest"]["host"] != FAPI_HOST:
        raise SourceAuthorityViolation("fapi source authority drift")
    if source["binance_vision"]["host"] != VISION_HOST:
        raise SourceAuthorityViolation("Vision source authority drift")
    return contract


def verify_file_map(root: Path, files: Mapping[str, str], label: str) -> None:
    root = root.resolve()
    if not files:
        raise ProductionPublicV2Error(f"{label} file map is empty")
    for relative, expected in files.items():
        path = (root / relative).resolve()
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise ProductionPublicV2Error(
                f"{label} path escapes workspace: {relative}"
            ) from exc
        if not path.is_file():
            raise ProductionPublicV2Error(
                f"{label} file is missing: {relative}"
            )
        _assert_file_hash(path, str(expected), f"{label} file {relative}")


def verify_implementation_seal(
    root: Path, expected_sha256: str
) -> dict[str, Any]:
    root = root.resolve()
    path = root / IMPLEMENTATION_SEAL_REL
    _assert_file_hash(path, expected_sha256, "V2 implementation seal")
    seal = load_json(path)
    if seal.get("schema_version") != "ProductionPublicCoverageRepairImplementationSealV2":
        raise ProductionPublicV2Error("V2 implementation seal schema drift")
    if seal.get("authority") != "VALIDATION_ONLY" or seal.get("stamp") != STAMP:
        raise ProductionPublicV2Error("V2 implementation seal authority drift")
    if seal.get("operator_seal_sha256") != EXPECTED_OPERATOR_SEAL_SHA256:
        raise ProductionPublicV2Error("V2 implementation seal lineage drift")
    signature = seal.get("signature", {})
    unsigned = dict(seal)
    unsigned.pop("signature", None)
    if signature.get("value") != canonical_sha256(unsigned):
        raise ProductionPublicV2Error("V2 implementation seal signature drift")
    expected_dependencies = seal.get("runtime_dependencies", {})
    actual_dependencies = {
        "python": platform.python_version(),
        "httpx": importlib.metadata.version("httpx"),
        "numpy": importlib.metadata.version("numpy"),
        "pandas": importlib.metadata.version("pandas"),
        "pyarrow": importlib.metadata.version("pyarrow"),
        "pyyaml": importlib.metadata.version("pyyaml"),
    }
    if expected_dependencies != actual_dependencies:
        raise ProductionPublicV2Error(
            "V2 implementation runtime dependency drift"
        )
    required = {
        CONTRACT_REL.as_posix(),
        CARD_REL.as_posix(),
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
            "run_coverage_repaired_v2.py"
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
            "path_replay.py"
        ),
        (
            "research_lab/validation_harness/magnitude_feasibility_v1/"
            "report.py"
        ),
    }
    files = seal.get("files", {})
    missing = sorted(required - set(files))
    if missing:
        raise ProductionPublicV2Error(
            f"V2 implementation seal omits critical files: {missing}"
        )
    verify_file_map(root, files, "V2 implementation seal")
    return seal
