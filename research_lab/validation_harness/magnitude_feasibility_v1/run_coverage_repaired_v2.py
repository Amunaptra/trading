from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path
from typing import Any, Mapping

import pandas as pd

from research_lab.validation_harness.alpha_discovery_v1.cost_horizon_adapter import (
    verify_frozen_cost_contract,
)
from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
    ExplicitBounds,
    build_manifest,
    canonical_sha256,
    funding_paths,
    kline_paths,
    load_funding,
    load_klines,
)

from . import AS_OF_EXCLUSIVE_MS, DATA_START_MS, HARNESS_VERSION
from .integrity import verify_manifest
from .production_public_common_v2 import (
    CARD_REL,
    CONTRACT_REL,
    FETCH_ROOT_REL,
    EXPECTED_MAGNITUDE_CONTRACT_SHA256,
    EXPECTED_RUN1_IMPLEMENTATION_SEAL_SHA256,
    IMPLEMENTATION_SEAL_REL,
    MAGNITUDE_CONTRACT_REL,
    MERGED_ROOT_REL,
    OPERATOR_SEAL_REL,
    RUN1_ATTEMPT_REL,
    RUN1_REPORT_REL,
    RUN2_OUTPUT_REL,
    RUN2_SEAL_REL,
    STAMP,
    ProductionPublicV2Error,
    canonical_sha256 as common_canonical_sha256,
    load_frozen_contract,
    load_json,
    sha256_file,
    verify_file_map,
    verify_implementation_seal,
)
from .run_coverage_repaired import _identity_frame, _run_paired_control
from .run_feasibility import _pair_flat


COST_MODEL_REL = Path("docs/arch/contracts/CostModelV1.yaml")
MARKET_REGIME_REL = Path("docs/arch/contracts/MarketRegimeV1.yaml")
RUN1_IMPLEMENTATION_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/ImplementationSealV1.json"
)
PATH_REPLAY_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/path_replay.py"
)
REPORT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/report.py"
)
V1_RUNNER_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "run_coverage_repaired.py"
)
RUN_FEASIBILITY_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "run_feasibility.py"
)


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        dict(value), indent=2, sort_keys=True
    ).encode("utf-8") + b"\n"
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    if path.exists():
        if path.read_bytes() != payload:
            raise ProductionPublicV2Error(f"artifact conflicts: {path}")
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


def _signature(value: Mapping[str, Any]) -> str:
    payload = dict(value)
    payload.pop("signature", None)
    return common_canonical_sha256(payload)


def create_run2_seal(
    root: Path,
    *,
    implementation_seal_sha256: str,
) -> tuple[Path, str]:
    root = root.resolve()
    load_frozen_contract(root)
    verify_implementation_seal(root, implementation_seal_sha256)
    if (
        sha256_file(root / MAGNITUDE_CONTRACT_REL)
        != EXPECTED_MAGNITUDE_CONTRACT_SHA256
    ):
        raise ProductionPublicV2Error("MagnitudeFeasibilityContractV1 drift")
    if (
        sha256_file(root / RUN1_IMPLEMENTATION_SEAL_REL)
        != EXPECTED_RUN1_IMPLEMENTATION_SEAL_SHA256
    ):
        raise ProductionPublicV2Error("run1 ImplementationSealV1 drift")
    build_report_path = root / FETCH_ROOT_REL / "build_report.json"
    build_report = load_json(build_report_path)
    payload = dict(build_report)
    expected_payload = str(payload.pop("build_report_payload_sha256", ""))
    if common_canonical_sha256(payload) != expected_payload:
        raise ProductionPublicV2Error("V2 build report payload drift")
    if int(build_report.get("conflicts", -1)) != 0:
        raise ProductionPublicV2Error("V2 build has source conflicts")
    overlay_manifest_path = root / str(build_report["overlay_manifest_path"])
    merged_manifest_path = root / str(build_report["merged_manifest_path"])
    if (
        sha256_file(overlay_manifest_path)
        != build_report["overlay_manifest_sha256"]
    ):
        raise ProductionPublicV2Error("V2 overlay manifest drift")
    if (
        sha256_file(merged_manifest_path)
        != build_report["merged_manifest_sha256"]
    ):
        raise ProductionPublicV2Error("V2 merged manifest drift")
    file_paths = [
        CONTRACT_REL,
        CARD_REL,
        OPERATOR_SEAL_REL,
        IMPLEMENTATION_SEAL_REL,
        MAGNITUDE_CONTRACT_REL,
        COST_MODEL_REL,
        MARKET_REGIME_REL,
        RUN1_ATTEMPT_REL,
        RUN1_REPORT_REL,
        RUN1_IMPLEMENTATION_SEAL_REL,
        PATH_REPLAY_REL,
        REPORT_REL,
        V1_RUNNER_REL,
        RUN_FEASIBILITY_REL,
        Path(build_report["overlay_manifest_path"]),
        Path(build_report["merged_manifest_path"]),
        FETCH_ROOT_REL / "raw_manifest_before_merge.json",
        FETCH_ROOT_REL / "build_report.json",
    ]
    files = {
        path.as_posix(): sha256_file(root / path) for path in file_paths
    }
    seal = {
        "schema_version": "DataCoverageRun2SealV2",
        "status": "FROZEN_BEFORE_RUN2",
        "authority": "VALIDATION_ONLY",
        "stamp": STAMP,
        "implementation_seal_sha256": implementation_seal_sha256,
        "contract_sha256": files[CONTRACT_REL.as_posix()],
        "run1_attempt_ledger_sha256": files[RUN1_ATTEMPT_REL.as_posix()],
        "run1_signed_report_sha256": files[RUN1_REPORT_REL.as_posix()],
        "merged_snapshot_root": MERGED_ROOT_REL.as_posix(),
        "overlay_manifest_path": build_report["overlay_manifest_path"],
        "overlay_manifest_sha256": build_report[
            "overlay_manifest_sha256"
        ],
        "merged_manifest_path": build_report["merged_manifest_path"],
        "merged_manifest_sha256": build_report[
            "merged_manifest_sha256"
        ],
        "run2_output": RUN2_OUTPUT_REL.as_posix(),
        "files": files,
    }
    seal["signature"] = {
        "signer": "OpenAI Codex",
        "method": "sha256-canonical-json-without-signature",
        "value": _signature(seal),
    }
    path = root / RUN2_SEAL_REL
    _atomic_json(path, seal)
    return path, sha256_file(path)


def _verify_run2_seal(
    root: Path, expected_sha256: str
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    root = root.resolve()
    seal_path = root / RUN2_SEAL_REL
    if sha256_file(seal_path) != expected_sha256:
        raise ProductionPublicV2Error("DataCoverageRun2SealV2 drift")
    seal = load_json(seal_path)
    if seal.get("schema_version") != "DataCoverageRun2SealV2":
        raise ProductionPublicV2Error("run2 seal schema drift")
    if seal.get("authority") != "VALIDATION_ONLY" or seal.get("stamp") != STAMP:
        raise ProductionPublicV2Error("run2 seal authority drift")
    signature = seal.get("signature", {})
    if signature.get("value") != _signature(seal):
        raise ProductionPublicV2Error("run2 seal signature drift")
    implementation_sha = str(seal["implementation_seal_sha256"])
    verify_implementation_seal(root, implementation_sha)
    verify_file_map(root, seal["files"], "DataCoverageRun2SealV2")
    contract = load_frozen_contract(root)
    magnitude = json.loads(
        (root / MAGNITUDE_CONTRACT_REL).read_text(encoding="utf-8")
    )
    return seal, contract, magnitude


def run(root: Path, *, run2_seal_sha256: str) -> Path:
    root = root.resolve()
    seal, contract, magnitude = _verify_run2_seal(
        root, run2_seal_sha256
    )
    verify_frozen_cost_contract(root)
    frozen = contract["frozen_inputs"]
    if sha256_file(root / RUN1_ATTEMPT_REL) != frozen[
        "run1_attempt_ledger_sha256"
    ]:
        raise ProductionPublicV2Error("run1 attempt ledger drift")
    if sha256_file(root / RUN1_REPORT_REL) != frozen[
        "run1_signed_report_sha256"
    ]:
        raise ProductionPublicV2Error("run1 signed report drift")
    if (
        sha256_file(root / MAGNITUDE_CONTRACT_REL)
        != EXPECTED_MAGNITUDE_CONTRACT_SHA256
    ):
        raise ProductionPublicV2Error("MagnitudeFeasibilityContractV1 drift")
    if (
        sha256_file(root / RUN1_IMPLEMENTATION_SEAL_REL)
        != EXPECTED_RUN1_IMPLEMENTATION_SEAL_SHA256
    ):
        raise ProductionPublicV2Error("run1 ImplementationSealV1 drift")
    run1_seal = load_json(root / RUN1_IMPLEMENTATION_SEAL_REL)
    verify_file_map(root, run1_seal["files"], "run1 ImplementationSealV1")
    expected_pins = contract["remeasurement"]["run_seal_pins"]
    if sha256_file(root / PATH_REPLAY_REL) != expected_pins[
        "path_replay_sha256"
    ]:
        raise ProductionPublicV2Error("path replay drift")
    if sha256_file(root / REPORT_REL) != expected_pins[
        "report_module_sha256"
    ]:
        raise ProductionPublicV2Error("report module drift")

    merged_manifest_path = root / str(seal["merged_manifest_path"])
    data_root = root / MERGED_ROOT_REL
    if Path(str(seal["merged_snapshot_root"])) != MERGED_ROOT_REL:
        raise ProductionPublicV2Error("run2 merged snapshot path drift")
    verify_manifest(
        root,
        merged_manifest_path,
        str(seal["merged_manifest_sha256"]),
        allowed_root=data_root,
    )
    attempts = pd.read_parquet(root / RUN1_ATTEMPT_REL)
    expected_rows = int(frozen["attempt_rows"])
    if len(attempts) != expected_rows:
        raise ProductionPublicV2Error(
            f"run1 population drift: expected={expected_rows} actual={len(attempts)}"
        )
    source_identity = _identity_frame(attempts)
    expected_denominators = contract["acceptance"]["denominators"]
    actual_denominators = attempts.groupby("cohort").size().to_dict()
    for cohort in ("15m_to_1h", "1h_to_4h"):
        if int(actual_denominators.get(cohort, -1)) != int(
            expected_denominators[cohort]
        ):
            raise ProductionPublicV2Error(
                f"frozen cohort denominator drift: {cohort}"
            )

    symbols = sorted(source_identity["symbol"].unique())
    bounds = ExplicitBounds(DATA_START_MS, AS_OF_EXCLUSIVE_MS)
    loaded: dict[str, dict[str, pd.DataFrame]] = {}
    used_files: set[Path] = set()
    for symbol in symbols:
        loaded[str(symbol)] = {
            "15m": load_klines(data_root, str(symbol), "15m", bounds).frame,
            "1h": load_klines(data_root, str(symbol), "1h", bounds).frame,
            "funding": load_funding(data_root, str(symbol), bounds).frame,
        }
        used_files.update(kline_paths(data_root, str(symbol), "15m"))
        used_files.update(kline_paths(data_root, str(symbol), "1h"))
        used_files.update(funding_paths(data_root, str(symbol)))

    pairs, attempt_rows, summaries = _run_paired_control(
        attempts=attempts,
        loaded=loaded,
        magnitude_contract=magnitude,
    )
    result_identity = _identity_frame(pd.DataFrame(attempt_rows))
    if not source_identity.equals(result_identity):
        raise ProductionPublicV2Error("run2 identity-key set mismatch")

    coverage_pass = all(
        bool(summary["coverage_repair_acceptance"]["pass"])
        for summary in summaries.values()
    )
    coverage_verdict = (
        "PASS_COVERAGE_REPAIRED"
        if coverage_pass
        else "MEASUREMENT_BUILD_INCOMPLETE"
    )
    measurable = [
        summary["verdict"]
        for summary in summaries.values()
        if summary["verdict"] != "INSUFFICIENT_CAPACITY"
    ]
    if "MAGNITUDE_PRESENT_SELECTION_UNPROVEN" in measurable:
        magnitude_verdict = "MAGNITUDE_PRESENT_SELECTION_UNPROVEN"
    elif measurable:
        magnitude_verdict = "MAGNITUDE_SCARCE"
    else:
        magnitude_verdict = "INSUFFICIENT_CAPACITY"

    output_dir = root / RUN2_OUTPUT_REL
    temp_dir = output_dir.with_name(f"{output_dir.name}.tmp")
    if output_dir.exists() or temp_dir.exists():
        raise ProductionPublicV2Error("V2 run2 output already exists")
    manifest = build_manifest(root, data_root, bounds, used_files)
    manifest["source"] = MERGED_ROOT_REL.as_posix()
    manifest["stamp"] = STAMP
    manifest.pop("manifest_payload_sha256", None)
    manifest["manifest_payload_sha256"] = canonical_sha256(manifest)
    temp_dir.mkdir(parents=True)
    try:
        pair_path = temp_dir / "paired_outcomes.parquet"
        pd.DataFrame([_pair_flat(pair) for pair in pairs]).to_parquet(
            pair_path, index=False
        )
        attempts_path = temp_dir / "attempt_ledger.parquet"
        pd.DataFrame(attempt_rows).to_parquet(attempts_path, index=False)
        manifest_path = temp_dir / "dataset_manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        report = {
            "schema_version": "MagnitudeFeasibilityCoverageRepairedReportV2",
            "harness_version": HARNESS_VERSION,
            "stamp": STAMP,
            "claim_type": "ORACLE_UPPER_BOUND_NOT_EXECUTABLE",
            "coverage_verdict": coverage_verdict,
            "magnitude_verdict": magnitude_verdict,
            "paired_control": {
                "source_attempt_sha256": frozen[
                    "run1_attempt_ledger_sha256"
                ],
                "source_rows": len(source_identity),
                "result_rows": len(result_identity),
                "identity_exact": True,
            },
            "contract_sha256": sha256_file(root / CONTRACT_REL),
            "implementation_seal_sha256": seal[
                "implementation_seal_sha256"
            ],
            "run2_seal_sha256": run2_seal_sha256,
            "overlay_manifest_sha256": seal[
                "overlay_manifest_sha256"
            ],
            "merged_manifest_sha256": seal[
                "merged_manifest_sha256"
            ],
            "dataset_manifest_payload_sha256": manifest[
                "manifest_payload_sha256"
            ],
            "cohorts": summaries,
            "artifacts": {
                "paired_outcomes.parquet": sha256_file(pair_path),
                "attempt_ledger.parquet": sha256_file(attempts_path),
                "dataset_manifest.json": sha256_file(manifest_path),
            },
        }
        report["report_payload_sha256"] = canonical_sha256(report)
        report["signature"] = {
            "signer": "OpenAI Codex",
            "method": "sha256-canonical-json",
            "value": report["report_payload_sha256"],
        }
        (temp_dir / "signed_report.json").write_text(
            json.dumps(report, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        temp_dir.rename(output_dir)
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    return output_dir


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    subparsers = parser.add_subparsers(dest="command", required=True)
    seal_parser = subparsers.add_parser("create-seal")
    seal_parser.add_argument("--implementation-seal-sha256", required=True)
    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("--run2-seal-sha256", required=True)
    args = parser.parse_args()
    if args.command == "create-seal":
        path, digest = create_run2_seal(
            args.root,
            implementation_seal_sha256=args.implementation_seal_sha256,
        )
        print(json.dumps({"path": str(path), "sha256": digest}, sort_keys=True))
        return
    print(run(args.root, run2_seal_sha256=args.run2_seal_sha256))


if __name__ == "__main__":
    main()
