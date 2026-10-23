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

from .create_production_public_implementation_seal_v2_1 import (
    IMPLEMENTATION_FILES as V2_1_IMPLEMENTATION_FILES,
)
from .production_public_common_v2 import STAMP, canonical_sha256
from .production_public_common_v2_1 import IMPLEMENTATION_SEAL_REL
from .production_public_common_v2_1_1 import (
    ADDENDUM_REL,
    CARD_V2_1_1_REL,
    EXPECTED_OPERATOR_SEAL_V2_1_1_SHA256,
    HEADER_EVIDENCE_REL,
    IMPLEMENTATION_SEAL_V2_1_1_REL,
    OPERATOR_SEAL_V2_1_1_REL,
    load_v2_1_1_contract,
)


IMPLEMENTATION_FILES = tuple(
    dict.fromkeys(
        (
            *V2_1_IMPLEMENTATION_FILES,
            IMPLEMENTATION_SEAL_REL,
            ADDENDUM_REL,
            CARD_V2_1_1_REL,
            HEADER_EVIDENCE_REL,
            OPERATOR_SEAL_V2_1_1_REL,
            Path(
                "research_lab/validation_harness/"
                "magnitude_feasibility_v1/"
                "production_public_common_v2_1_1.py"
            ),
            Path(
                "research_lab/validation_harness/"
                "magnitude_feasibility_v1/"
                "create_production_public_implementation_seal_v2_1_1.py"
            ),
            Path(
                "research_lab/validation_harness/"
                "magnitude_feasibility_v1/tests/"
                "test_production_public_v2_1_1.py"
            ),
        )
    )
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
    load_v2_1_1_contract(root)
    missing = [
        path.as_posix()
        for path in IMPLEMENTATION_FILES
        if not (root / path).is_file()
    ]
    if missing:
        raise RuntimeError(f"implementation files missing: {missing}")
    files = {
        path.as_posix(): sha256_file(root / path)
        for path in IMPLEMENTATION_FILES
    }
    seal: dict[str, Any] = {
        "schema_version": (
            "ProductionPublicCoverageRepairImplementationSealV2_1_1"
        ),
        "status": "FROZEN_BEFORE_RESUME",
        "authority": "VALIDATION_ONLY",
        "stamp": STAMP,
        "operator_seal_sha256": EXPECTED_OPERATOR_SEAL_V2_1_1_SHA256,
        "partial_state": {
            "selection_units_present": 18612,
            "remaining_aergo_units": 94,
            "parse_pending_http_200": 92,
            "unfetched": 2,
        },
        "runtime_dependencies": {
            "python": platform.python_version(),
            "httpx": importlib.metadata.version("httpx"),
            "numpy": importlib.metadata.version("numpy"),
            "pandas": importlib.metadata.version("pandas"),
            "pyarrow": importlib.metadata.version("pyarrow"),
            "pyyaml": importlib.metadata.version("pyyaml"),
        },
        "implementation_decisions": {
            "accepted_vision_headers": 2,
            "header_match": "exact_full_12_tuple_only",
            "parser_call_sites": [
                "completion_fetch_day_v2_1_1",
                "carry_validate_day_semantics",
                "merge_kline_frames",
            ],
            "preexisting_day_marker_mutation": "FORBIDDEN",
            "immutable_http_artifact_resume": "ALLOWED_FOR_MISSING_94_ONLY",
            "fresh_funding_symbols_after_completion": 464,
            "old_v2_funding_reuse": "FORBIDDEN",
        },
        "files": files,
    }
    seal["signature"] = {
        "signer": "OpenAI Codex",
        "method": "sha256-canonical-json-without-signature",
        "value": canonical_sha256(seal),
    }
    path = root / IMPLEMENTATION_SEAL_V2_1_1_REL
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
