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

from .finality_audit_v2_2 import (
    FETCH_REPORT_SHA256,
    FAILED_LEDGER_IMPLEMENTATION_SEAL_REL,
    FAILED_LEDGER_IMPLEMENTATION_SEAL_SHA256,
    FAILED_LEDGER_SEAL_REVIEW_REL,
    LEDGER_AMENDMENT_REL,
    LEDGER_AMENDMENT_REVIEW_REL,
    LEDGER_IMPLEMENTATION_SEAL_REL,
    LEDGER_SEAL_FAILURE_REL,
    LEDGER_SEAL_REVIEW_REL,
    PREFETCH_IMPLEMENTATION_SEAL_SHA256,
)
from .production_public_common_v2 import (
    STAMP,
    ResumeValidationError,
    canonical_sha256,
    load_json,
)
from .production_public_common_v2_2 import (
    AUDIT_ROOT_REL,
    IMPLEMENTATION_SEAL_REL,
    load_v2_2_contract,
)


PINNED = (
    LEDGER_AMENDMENT_REL,
    LEDGER_AMENDMENT_REVIEW_REL,
    LEDGER_SEAL_REVIEW_REL,
    FAILED_LEDGER_IMPLEMENTATION_SEAL_REL,
    FAILED_LEDGER_SEAL_REVIEW_REL,
    LEDGER_SEAL_FAILURE_REL,
    IMPLEMENTATION_SEAL_REL,
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "production_public_common_v2_2.py"
    ),
    Path(
        "research_lab/validation_harness/alpha_discovery_v1/"
        "__init__.py"
    ),
    Path(
        "research_lab/validation_harness/alpha_discovery_v1/"
        "dataset_panel.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "__init__.py"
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
        "finality_audit_v2_2.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "create_finality_ledger_implementation_seal_v2_2_2.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "tests/test_finality_audit_v2_2.py"
    ),
    AUDIT_ROOT_REL / "fetch_report.json",
    AUDIT_ROOT_REL / "fetch_plan.json",
    AUDIT_ROOT_REL / "run_meta.json",
    AUDIT_ROOT_REL / "request_ledger.jsonl",
    AUDIT_ROOT_REL / "sealed_plan_verification.json",
    AUDIT_ROOT_REL / "reuse_verification.json",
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
    load_v2_2_contract(root)
    audit_root = root / AUDIT_ROOT_REL
    if sha256_file(root / IMPLEMENTATION_SEAL_REL) != (
        PREFETCH_IMPLEMENTATION_SEAL_SHA256
    ):
        raise ResumeValidationError("pre-fetch implementation seal drift")
    if sha256_file(root / FAILED_LEDGER_IMPLEMENTATION_SEAL_REL) != (
        FAILED_LEDGER_IMPLEMENTATION_SEAL_SHA256
    ):
        raise ResumeValidationError("failed V2.2.1 ledger seal drift")
    failure = load_json(root / LEDGER_SEAL_FAILURE_REL)
    if (
        failure.get("status") != "FAILED_BEFORE_LEDGER_READ"
        or failure.get("failed_seal", {}).get("sha256")
        != FAILED_LEDGER_IMPLEMENTATION_SEAL_SHA256
    ):
        raise ResumeValidationError("failed ledger seal evidence drift")
    if sha256_file(audit_root / "fetch_report.json") != FETCH_REPORT_SHA256:
        raise ResumeValidationError("completed fetch report drift")
    report = load_json(audit_root / "fetch_report.json")
    if (
        report.get("verdict") != "PASS_FETCH_COMPLETE"
        or int(report.get("selection_unit_count", -1)) != 29747
        or report.get("source_counts") != {"rest": 29745, "vision": 2}
    ):
        raise ResumeValidationError("completed fetch report status drift")
    day_count = sum(
        1
        for _ in (audit_root / "markers" / "days").glob("*.complete.json")
    )
    http_count = sum(
        1
        for _ in (audit_root / "markers" / "http").glob("*.complete.json")
    )
    if (day_count, http_count) != (29747, 29751):
        raise ResumeValidationError("completed fetch marker count drift")
    for name in (
        "finality_ledger.parquet",
        "finality_summary.json",
        "included_attempt_exposure.parquet",
        "signed_report.json",
    ):
        if (audit_root / name).exists():
            raise ResumeValidationError(
                f"post-fetch output exists before ledger seal: {name}"
            )
    review = load_json(root / LEDGER_AMENDMENT_REVIEW_REL)
    if (
        review.get("verdict") != "PASS_LEDGER_AMENDMENT"
        or review.get("finding_counts")
        != {"blocker": 0, "high": 0, "medium": 0, "low": 0}
    ):
        raise ResumeValidationError("ledger amendment review is not passing")
    seal_review = load_json(root / LEDGER_SEAL_REVIEW_REL)
    if (
        seal_review.get("verdict") != "PASS_LEDGER_SEAL"
        or seal_review.get("finding_counts")
        != {"blocker": 0, "high": 0, "medium": 0, "low": 0}
    ):
        raise ResumeValidationError("ledger seal review is not passing")
    for relative in PINNED:
        if not (root / relative).is_file():
            raise ResumeValidationError(f"pinned file missing: {relative}")
    files = {
        relative.as_posix(): sha256_file(root / relative)
        for relative in PINNED
    }
    seal: dict[str, Any] = {
        "schema_version": (
            "ProductionPublicFinalityLedgerImplementationSealV2_2_2"
        ),
        "status": "FROZEN_AFTER_FETCH_BEFORE_LEDGER",
        "authority": "VALIDATION_ONLY",
        "stamp": STAMP,
        "prefetch_implementation_seal_sha256": (
            PREFETCH_IMPLEMENTATION_SEAL_SHA256
        ),
        "fetch_report_sha256": FETCH_REPORT_SHA256,
        "failed_ledger_implementation_seal_sha256": (
            FAILED_LEDGER_IMPLEMENTATION_SEAL_SHA256
        ),
        "completed_fetch": {
            "day_markers": day_count,
            "http_markers": http_count,
            "network_refetch": "FORBIDDEN",
        },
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
            "old_reader_change": "additive taker_buy_base projection only",
            "classification_rule_change": False,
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
    path = root / LEDGER_IMPLEMENTATION_SEAL_REL
    payload = json.dumps(
        seal, indent=2, sort_keys=True
    ).encode("utf-8") + b"\n"
    if path.exists():
        if path.read_bytes() != payload:
            raise ResumeValidationError("ledger implementation seal conflicts")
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
