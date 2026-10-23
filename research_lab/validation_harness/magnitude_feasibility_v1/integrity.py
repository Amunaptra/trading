from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


IMPLEMENTATION_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "DataCoverageRepairImplementationSealV1.json"
)
REQUIRED_IMPLEMENTATION_FILES = {
    "docs/arch/contracts/CostModelV1.yaml",
    "docs/arch/contracts/MarketRegimeV1.yaml",
    "docs/arch/magnitude_feasibility_v1/BackfillSymbolSetV1.json",
    "docs/arch/magnitude_feasibility_v1/DataCoverageRepairContractV1.yaml",
    "docs/arch/magnitude_feasibility_v1/ImplementationSealV1.json",
    "docs/arch/magnitude_feasibility_v1/InputSnapshotManifestV1.json",
    "docs/arch/magnitude_feasibility_v1/MagnitudeFeasibilityContractV1.yaml",
    "research_lab/validation_harness/alpha_discovery_v1/__init__.py",
    "research_lab/validation_harness/alpha_discovery_v1/cost_horizon_adapter.py",
    "research_lab/validation_harness/alpha_discovery_v1/dataset_panel.py",
    "research_lab/validation_harness/alpha_discovery_v1/metrics_core.py",
    "research_lab/validation_harness/alpha_discovery_v1/regime_panel.py",
    "research_lab/validation_harness/magnitude_feasibility_v1/__init__.py",
    "research_lab/validation_harness/magnitude_feasibility_v1/backfill_fetch.py",
    "research_lab/validation_harness/magnitude_feasibility_v1/coverage_merge.py",
    "research_lab/validation_harness/magnitude_feasibility_v1/integrity.py",
    "research_lab/validation_harness/magnitude_feasibility_v1/path_replay.py",
    "research_lab/validation_harness/magnitude_feasibility_v1/report.py",
    "research_lab/validation_harness/magnitude_feasibility_v1/run_coverage_repaired.py",
    "research_lab/validation_harness/magnitude_feasibility_v1/run_feasibility.py",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError(f"expected JSON object: {path}")
    return payload


def verify_file_map(root: Path, files: dict[str, str], label: str) -> None:
    if not files:
        raise RuntimeError(f"{label} file map is empty")
    for relative, expected in files.items():
        path = (root / relative).resolve()
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise RuntimeError(f"{label} path escapes workspace: {relative}") from exc
        if not path.is_file():
            raise RuntimeError(f"{label} file is missing: {relative}")
        actual = sha256_file(path)
        if actual != expected:
            raise RuntimeError(
                f"{label} file drift: {relative} expected={expected} actual={actual}"
            )


def verify_implementation_seal(
    root: Path, expected_sha256: str
) -> dict[str, Any]:
    root = root.resolve()
    path = root / IMPLEMENTATION_SEAL_REL
    actual = sha256_file(path)
    if actual != expected_sha256:
        raise RuntimeError(
            f"implementation seal drift: expected={expected_sha256} actual={actual}"
        )
    seal = load_json(path)
    files = seal.get("files", {})
    missing = sorted(REQUIRED_IMPLEMENTATION_FILES - set(files))
    if missing:
        raise RuntimeError(
            f"implementation seal omits critical files: {missing}"
        )
    verify_file_map(root, files, "implementation seal")
    return seal


def verify_manifest(
    root: Path,
    manifest_path: Path,
    expected_sha256: str,
    *,
    allowed_root: Path,
) -> dict[str, Any]:
    root = root.resolve()
    allowed_root = allowed_root.resolve()
    actual_manifest = sha256_file(manifest_path)
    if actual_manifest != expected_sha256:
        raise RuntimeError(
            f"manifest drift: expected={expected_sha256} actual={actual_manifest}"
        )
    manifest = load_json(manifest_path)
    files = manifest.get("files")
    if not isinstance(files, list):
        raise RuntimeError("manifest files must be an array")
    if int(manifest.get("file_count", -1)) != len(files):
        raise RuntimeError("manifest file_count mismatch")
    total_bytes = 0
    seen: set[str] = set()
    for entry in files:
        relative = str(entry["path"])
        if relative in seen:
            raise RuntimeError(f"duplicate manifest path: {relative}")
        seen.add(relative)
        path = (root / relative).resolve()
        try:
            path.relative_to(allowed_root)
        except ValueError as exc:
            raise RuntimeError(
                f"manifest entry escapes allowed root: {relative}"
            ) from exc
        stat = path.stat()
        expected_size = int(entry["size"])
        if stat.st_size != expected_size:
            raise RuntimeError(
                f"manifest size drift: {relative} "
                f"expected={expected_size} actual={stat.st_size}"
            )
        actual = sha256_file(path)
        if actual != str(entry["sha256"]):
            raise RuntimeError(f"manifest file hash drift: {relative}")
        total_bytes += stat.st_size
    if int(manifest.get("total_bytes", -1)) != total_bytes:
        raise RuntimeError("manifest total_bytes mismatch")
    actual_parquet = {
        path.relative_to(root).as_posix()
        for path in allowed_root.rglob("*.parquet")
    }
    listed_parquet = {
        str(entry["path"])
        for entry in files
        if str(entry["path"]).endswith(".parquet")
    }
    if actual_parquet != listed_parquet:
        extra = sorted(actual_parquet - listed_parquet)[:5]
        missing = sorted(listed_parquet - actual_parquet)[:5]
        raise RuntimeError(
            f"manifest parquet set mismatch: extra={extra} missing={missing}"
        )
    return manifest
