from __future__ import annotations

import argparse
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
    INPUT_MANIFEST_REL,
    MAGNITUDE_CONTRACT_REL,
    RUN1_ATTEMPT_REL,
    RUN1_REPORT_REL,
    STAMP,
    canonical_sha256,
)
from .production_public_common_v2_1 import (
    AMENDMENT_REL,
    CARD_REL,
    CORROBORATION_REL,
    EXPECTED_OPERATOR_SEAL_SHA256,
    EXPECTED_V2_FETCH_PLAN_FILE_SHA256,
    IMPLEMENTATION_SEAL_REL,
    OPERATOR_SEAL_REL,
    V2_FETCH_ROOT_REL,
    load_v2_1_contract,
)


IMPLEMENTATION_FILES = (
    AMENDMENT_REL,
    CARD_REL,
    CORROBORATION_REL,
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
        "production_public_common_v2_1.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "production_public_fetch_v2_1.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "production_public_merge_v2_1.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "run_coverage_repaired_v2_1.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "create_production_public_implementation_seal_v2_1.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "coverage_merge.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/integrity.py"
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
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/tests/"
        "test_production_public_v2_1.py"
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
        temp.unlink(missing_ok=True)


def build(root: Path) -> tuple[Path, str]:
    root = root.resolve()
    load_v2_1_contract(root)
    missing = [
        path.as_posix()
        for path in IMPLEMENTATION_FILES
        if not (root / path).is_file()
    ]
    if missing:
        raise RuntimeError(f"implementation files missing: {missing}")
    plan_path = root / V2_FETCH_ROOT_REL / "fetch_plan.json"
    if sha256_file(plan_path) != EXPECTED_V2_FETCH_PLAN_FILE_SHA256:
        raise RuntimeError("V2 fetch-plan whole-file drift")
    files = {
        path.as_posix(): sha256_file(root / path)
        for path in IMPLEMENTATION_FILES
    }
    seal: dict[str, Any] = {
        "schema_version": (
            "ProductionPublicCoverageRepairImplementationSealV2_1"
        ),
        "status": "FROZEN_BEFORE_FETCH",
        "authority": "VALIDATION_ONLY",
        "stamp": STAMP,
        "operator_seal_sha256": EXPECTED_OPERATOR_SEAL_SHA256,
        "amendment_sha256": files[AMENDMENT_REL.as_posix()],
        "card_sha256": files[CARD_REL.as_posix()],
        "corroboration_sha256": files[CORROBORATION_REL.as_posix()],
        "v2_fetch_plan_file_sha256": sha256_file(plan_path),
        "runtime_dependencies": {
            "python": platform.python_version(),
            "httpx": importlib.metadata.version("httpx"),
            "numpy": importlib.metadata.version("numpy"),
            "pandas": importlib.metadata.version("pandas"),
            "pyarrow": importlib.metadata.version("pyarrow"),
            "pyyaml": importlib.metadata.version("pyyaml"),
        },
        "implementation_decisions": {
            "completed_18608_refetch": "FORBIDDEN",
            "bounded_kline_completion": "exact 98 AERGOUSDT units only",
            "carry_forward_funding_artifact_count": 0,
            "fresh_funding_symbols": 464,
            "old_v2_funding_reuse": "FORBIDDEN",
            "observed_empty_symbols": [
                "FISUSDT",
                "FXSUSDT",
                "PORT3USDT",
                "QUICKUSDT",
                "SLERFUSDT",
            ],
            "funding_merge_root": (
                "research_lab/validation_harness/"
                "magnitude_feasibility_v1/backfill_overlay_v2_1"
            ),
            "merged_snapshot_root": (
                "research_lab/validation_harness/"
                "magnitude_feasibility_v1/merged_snapshot_v2_1"
            ),
            "run2_output": (
                "research_lab/validation_harness/"
                "magnitude_feasibility_v1/outputs/run2_v2_1"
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
    payload = (
        json.dumps(seal, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    )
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
