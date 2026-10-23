from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
from pathlib import Path
from typing import Any

from .production_public_common_v2 import (
    CARD_REL,
    CONTRACT_REL,
    IMPLEMENTATION_SEAL_REL,
    INPUT_MANIFEST_REL,
    MAGNITUDE_CONTRACT_REL,
    OPERATOR_SEAL_REL,
    EXPECTED_MAGNITUDE_CONTRACT_SHA256,
    EXPECTED_RUN1_IMPLEMENTATION_SEAL_SHA256,
    RUN1_ATTEMPT_REL,
    RUN1_REPORT_REL,
    STAMP,
    canonical_sha256,
    load_frozen_contract,
    sha256_file,
)


IMPLEMENTATION_FILES = (
    CONTRACT_REL,
    CARD_REL,
    OPERATOR_SEAL_REL,
    MAGNITUDE_CONTRACT_REL,
    INPUT_MANIFEST_REL,
    RUN1_ATTEMPT_REL,
    RUN1_REPORT_REL,
    Path("docs/arch/contracts/CostModelV1.yaml"),
    Path("docs/arch/contracts/MarketRegimeV1.yaml"),
    Path("docs/arch/magnitude_feasibility_v1/ImplementationSealV1.json"),
    Path(
        "research_lab/validation_harness/alpha_discovery_v1/"
        "cost_horizon_adapter.py"
    ),
    Path(
        "research_lab/validation_harness/alpha_discovery_v1/dataset_panel.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/__init__.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "production_public_common_v2.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "production_public_fetch_v2.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "production_public_merge_v2.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "run_coverage_repaired_v2.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "create_production_public_implementation_seal_v2.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "coverage_merge.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "integrity.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "path_replay.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/report.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "run_coverage_repaired.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "run_feasibility.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/tests/"
        "test_production_public_v2.py"
    ),
)


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    if path.exists():
        if path.read_bytes() != payload:
            raise RuntimeError(f"implementation seal conflicts: {path}")
        return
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
    load_frozen_contract(root)
    missing = [path.as_posix() for path in IMPLEMENTATION_FILES if not (root / path).is_file()]
    if missing:
        raise RuntimeError(f"implementation files missing: {missing}")
    if (
        sha256_file(root / MAGNITUDE_CONTRACT_REL)
        != EXPECTED_MAGNITUDE_CONTRACT_SHA256
    ):
        raise RuntimeError("MagnitudeFeasibilityContractV1 drift")
    run1_seal_path = (
        root
        / "docs/arch/magnitude_feasibility_v1/ImplementationSealV1.json"
    )
    if (
        sha256_file(run1_seal_path)
        != EXPECTED_RUN1_IMPLEMENTATION_SEAL_SHA256
    ):
        raise RuntimeError("run1 ImplementationSealV1 drift")
    files = {
        path.as_posix(): sha256_file(root / path)
        for path in IMPLEMENTATION_FILES
    }
    seal: dict[str, Any] = {
        "schema_version": "ProductionPublicCoverageRepairImplementationSealV2",
        "status": "FROZEN_BEFORE_FETCH",
        "authority": "VALIDATION_ONLY",
        "stamp": STAMP,
        "operator_seal_sha256": files[OPERATOR_SEAL_REL.as_posix()],
        "contract_sha256": files[CONTRACT_REL.as_posix()],
        "card_sha256": files[CARD_REL.as_posix()],
        "runtime_dependencies": {
            "python": platform.python_version(),
            "httpx": importlib.metadata.version("httpx"),
            "numpy": importlib.metadata.version("numpy"),
            "pandas": importlib.metadata.version("pandas"),
            "pyarrow": importlib.metadata.version("pyarrow"),
            "pyyaml": importlib.metadata.version("pyyaml"),
        },
        "implementation_decisions": {
            "fetch_root": (
                "research_lab/validation_harness/magnitude_feasibility_v1/"
                "backfill_overlay_v2"
            ),
            "overlay_parquet_root": (
                "research_lab/validation_harness/magnitude_feasibility_v1/"
                "backfill_overlay_v2/parquet"
            ),
            "merged_snapshot_root": (
                "research_lab/validation_harness/magnitude_feasibility_v1/"
                "merged_snapshot_v2"
            ),
            "run2_output": (
                "research_lab/validation_harness/magnitude_feasibility_v1/"
                "outputs/run2_v2"
            ),
            "raw_manifest_schema": (
                "ProductionPublicRawManifestBeforeMergeV2"
            ),
            "run2_seal_path": (
                "docs/arch/magnitude_feasibility_v1/"
                "DataCoverageRun2SealV2.json"
            ),
            "run2_seal_schema": "DataCoverageRun2SealV2",
            "run2_replay": (
                "reuse pinned run_coverage_repaired._run_paired_control, "
                "run_feasibility._pair_flat, path_replay and report"
            ),
            "minimum_symbols_per_anchor": (
                "included symbols after path and funding exclusions; "
                "preserve pinned V1 runner semantics"
            ),
            "empty_funding_series": "unresolved series failure",
            "coverage_failure_verdict": "MEASUREMENT_BUILD_INCOMPLETE",
            "cohort_internal_verdict": (
                "preserve pinned V1 INSUFFICIENT_CAPACITY semantics"
            ),
            "rest_http_200_validation": (
                "same strict OHLC, volume, event-time, dedupe and closed-bar "
                "checks as Vision before REST authority is accepted"
            ),
        },
        "files": files,
    }
    seal["signature"] = {
        "signer": "OpenAI Codex",
        "method": "sha256-canonical-json-without-signature",
        "value": canonical_sha256(seal),
    }
    path = root / IMPLEMENTATION_SEAL_REL
    payload = json.dumps(
        seal, indent=2, sort_keys=True
    ).encode("utf-8") + b"\n"
    _atomic_write(path, payload)
    return path, sha256_file(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    path, digest = build(args.root)
    print(json.dumps({"path": str(path), "sha256": digest}, sort_keys=True))


if __name__ == "__main__":
    main()
