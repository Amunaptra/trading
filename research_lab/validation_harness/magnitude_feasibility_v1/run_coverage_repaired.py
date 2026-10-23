from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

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
    sha256_file,
)

from . import AS_OF_EXCLUSIVE_MS, DATA_START_MS, HARNESS_VERSION, STAMP
from .path_replay import replay_side
from .report import cohort_summary
from .run_feasibility import _eligible_path, _pair_flat
from .integrity import (
    load_json as load_integrity_json,
    verify_file_map,
    verify_implementation_seal,
    verify_manifest,
)


REPAIR_CONTRACT_REL = Path(
    "docs/arch/magnitude_feasibility_v1/DataCoverageRepairContractV1.yaml"
)
REPAIR_CARD_REL = Path(
    "docs/arch/magnitude_feasibility_v1/DataCoverageRepairCardV1.yaml"
)
REPAIR_IMPLEMENTATION_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/DataCoverageRepairImplementationSealV1.json"
)
RUN2_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/DataCoverageRun2SealV1.json"
)
MAGNITUDE_CONTRACT_REL = Path(
    "docs/arch/magnitude_feasibility_v1/MagnitudeFeasibilityContractV1.yaml"
)
RUN1_ATTEMPT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "outputs/run1/attempt_ledger.parquet"
)
RUN1_REPORT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "outputs/run1/signed_report.json"
)
RUN1_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/ImplementationSealV1.json"
)
COST_MODEL_REL = Path("docs/arch/contracts/CostModelV1.yaml")
MARKET_REGIME_REL = Path("docs/arch/contracts/MarketRegimeV1.yaml")


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _verify_run2_seal(
    root: Path, expected_sha256: str
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    seal_path = root / RUN2_SEAL_REL
    actual = sha256_file(seal_path)
    if actual != expected_sha256:
        raise RuntimeError(
            f"run2 seal drift: expected={expected_sha256} actual={actual}"
        )
    seal = _load_json(seal_path)
    implementation_path = root / REPAIR_IMPLEMENTATION_SEAL_REL
    implementation_sha = sha256_file(implementation_path)
    if implementation_sha != seal["repair_implementation_seal_sha256"]:
        raise RuntimeError("repair implementation seal drift")
    verify_implementation_seal(root, implementation_sha)
    verify_file_map(root, seal["files"], "run2 seal")
    repair_contract = _load_json(root / REPAIR_CONTRACT_REL)
    magnitude_contract = _load_json(root / MAGNITUDE_CONTRACT_REL)
    if repair_contract["status"] != "FROZEN_BEFORE_BUILD":
        raise RuntimeError("repair contract is not frozen")
    return seal, repair_contract, magnitude_contract


def _identity_frame(attempts: pd.DataFrame) -> pd.DataFrame:
    columns = ["cohort", "symbol", "decision_time"]
    frame = attempts[columns].copy()
    frame["cohort"] = frame["cohort"].astype(str)
    frame["symbol"] = frame["symbol"].astype(str)
    frame["decision_time"] = frame["decision_time"].astype("int64")
    if frame.duplicated(columns).any():
        raise RuntimeError("run1 attempt identity contains duplicates")
    return frame.sort_values(columns).reset_index(drop=True)


def _run_paired_control(
    *,
    attempts: pd.DataFrame,
    loaded: dict[str, dict[str, pd.DataFrame]],
    magnitude_contract: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    all_pairs: list[dict[str, Any]] = []
    all_attempts: list[dict[str, Any]] = []
    summaries: dict[str, Any] = {}
    for cohort, cohort_attempts in attempts.groupby("cohort", sort=True):
        config = magnitude_contract["cohorts"][str(cohort)]
        timeframe = str(config["path_bar"])
        bar_ms = int(config["horizon_ms"]) // int(config["holding_bars"])
        exclusions: Counter[str] = Counter()
        pairs: list[dict[str, Any]] = []
        attempted_by_day: Counter[str] = Counter()
        for row in cohort_attempts.sort_values(
            ["decision_time", "symbol"]
        ).itertuples(index=False):
            symbol = str(row.symbol)
            decision_time = int(row.decision_time)
            utc_day = str(row.utc_day)
            regime = str(row.market_regime)
            attempted_by_day[utc_day] += 1
            path = _eligible_path(
                loaded[symbol][timeframe], decision_time, bar_ms
            )
            long, long_error = replay_side(
                symbol=symbol,
                side="long",
                decision_time=decision_time,
                path=path,
                funding=loaded[symbol]["funding"],
                one_hour=loaded[symbol]["1h"],
                bar_ms=bar_ms,
            )
            error = long_error
            short = None
            if error is None:
                short, error = replay_side(
                    symbol=symbol,
                    side="short",
                    decision_time=decision_time,
                    path=path,
                    funding=loaded[symbol]["funding"],
                    one_hour=loaded[symbol]["1h"],
                    bar_ms=bar_ms,
                )
            success = bool(
                error is None
                and long is not None
                and short is not None
                and (long["target_first"] or short["target_first"])
            )
            attempt_record = {
                "stamp": STAMP,
                "cohort": str(cohort),
                "symbol": symbol,
                "decision_time": decision_time,
                "utc_day": utc_day,
                "market_regime": regime,
                "included": error is None,
                "exclusion_reason": error,
                "oracle_pair_success": success,
            }
            all_attempts.append(attempt_record)
            if error is not None:
                exclusions[str(error)] += 1
                continue
            pair = {
                "cohort": str(cohort),
                "symbol": symbol,
                "decision_time": decision_time,
                "utc_day": utc_day,
                "market_regime": regime,
                "long": long,
                "short": short,
                "oracle_pair_success": success,
            }
            pairs.append(pair)
            all_pairs.append(pair)

        capacity = {
            "anchors": int(cohort_attempts["decision_time"].nunique()),
            "days": int(cohort_attempts["utc_day"].nunique()),
            "symbols": int(cohort_attempts["symbol"].nunique()),
            "regimes": int(
                cohort_attempts.loc[
                    cohort_attempts["market_regime"] != "warmup_undefined",
                    "market_regime",
                ].nunique()
            ),
        }
        gates = {
            **magnitude_contract["capacity_gates"][str(cohort)],
            "oracle_pair_conservative_success_rate_minimum": magnitude_contract[
                "capacity_gates"
            ]["oracle_pair_conservative_success_rate_minimum"],
            "oracle_pair_conservative_success_ci_lower_minimum": magnitude_contract[
                "capacity_gates"
            ]["oracle_pair_conservative_success_ci_lower_minimum"],
            "funding_coverage_constrained_rate": magnitude_contract[
                "capacity_gates"
            ]["funding_coverage_constrained_rate"],
            "total_exclusion_constrained_rate": magnitude_contract[
                "capacity_gates"
            ]["total_exclusion_constrained_rate"],
        }
        summaries[str(cohort)] = cohort_summary(
            cohort=str(cohort),
            pairs=pairs,
            exclusions=exclusions,
            attempted_pairs=len(cohort_attempts),
            attempted_by_day=dict(attempted_by_day),
            capacity=capacity,
            gates=gates,
        )
        path_gap_rate = (
            int(exclusions.get("path_gap_or_invalid", 0)) / len(cohort_attempts)
            if len(cohort_attempts)
            else 1.0
        )
        included_by_anchor = Counter(
            int(pair["decision_time"]) for pair in pairs
        )
        attempted_anchors = sorted(
            int(value) for value in cohort_attempts["decision_time"].unique()
        )
        minimum_symbols_per_anchor = min(
            (included_by_anchor.get(anchor, 0) for anchor in attempted_anchors),
            default=0,
        )
        acceptance = {
            "path_gap_rate": path_gap_rate,
            "path_gap_rate_pass": path_gap_rate < 0.01,
            "funding_exclusion_rate_pass": summaries[str(cohort)][
                "funding_exclusion_rate"
            ]
            < 0.10,
            "minimum_symbols_per_anchor": minimum_symbols_per_anchor,
            "minimum_symbols_per_anchor_pass": minimum_symbols_per_anchor >= 50,
            "minimum_utc_days_pass": capacity["days"] >= 20,
            "minimum_regimes_pass": capacity["regimes"] >= 3,
        }
        acceptance["pass"] = all(
            value
            for key, value in acceptance.items()
            if key.endswith("_pass")
        )
        summaries[str(cohort)]["coverage_repair_acceptance"] = acceptance
        if not acceptance["pass"]:
            summaries[str(cohort)]["verdict"] = "INSUFFICIENT_CAPACITY"
    return all_pairs, all_attempts, summaries


def run(root: Path, run2_seal_sha256: str) -> Path:
    root = root.resolve()
    seal, repair_contract, magnitude_contract = _verify_run2_seal(
        root, run2_seal_sha256
    )
    verify_frozen_cost_contract(root)
    frozen = repair_contract["frozen_inputs"]
    if sha256_file(root / MAGNITUDE_CONTRACT_REL) != frozen[
        "magnitude_contract_sha256"
    ]:
        raise RuntimeError("MagnitudeFeasibility contract drift")
    if sha256_file(root / RUN1_ATTEMPT_REL) != frozen[
        "run1_attempt_ledger_sha256"
    ]:
        raise RuntimeError("run1 attempt ledger drift")
    if sha256_file(root / RUN1_REPORT_REL) != frozen[
        "run1_signed_report_sha256"
    ]:
        raise RuntimeError("run1 signed report drift")
    if sha256_file(root / RUN1_SEAL_REL) != frozen[
        "run1_implementation_seal_sha256"
    ]:
        raise RuntimeError("run1 implementation seal drift")
    run1_seal = load_integrity_json(root / RUN1_SEAL_REL)
    verify_file_map(root, run1_seal["files"], "run1 implementation seal")
    if sha256_file(root / Path("research_lab/validation_harness/magnitude_feasibility_v1/path_replay.py")) != frozen[
        "path_replay_sha256"
    ]:
        raise RuntimeError("path replay drift")
    if sha256_file(root / Path("research_lab/validation_harness/magnitude_feasibility_v1/report.py")) != frozen[
        "report_module_sha256"
    ]:
        raise RuntimeError("report module drift")
    if sha256_file(root / COST_MODEL_REL) != frozen[
        "cost_model_contract_sha256"
    ]:
        raise RuntimeError("CostModelV1 drift")
    if sha256_file(root / MARKET_REGIME_REL) != frozen[
        "market_regime_contract_sha256"
    ]:
        raise RuntimeError("MarketRegimeV1 drift")

    overlay_manifest_path = root / seal["overlay_manifest_path"]
    merged_manifest_path = root / seal["merged_manifest_path"]
    if sha256_file(overlay_manifest_path) != seal["overlay_manifest_sha256"]:
        raise RuntimeError("overlay manifest drift")
    if sha256_file(merged_manifest_path) != seal["merged_manifest_sha256"]:
        raise RuntimeError("merged manifest drift")
    data_root = root / repair_contract["boundaries"]["merged_snapshot_root"]
    verify_manifest(
        root,
        merged_manifest_path,
        seal["merged_manifest_sha256"],
        allowed_root=data_root,
    )

    attempts = pd.read_parquet(root / RUN1_ATTEMPT_REL)
    expected_rows = int(repair_contract["paired_control"]["population_rows"])
    if len(attempts) != expected_rows:
        raise RuntimeError(
            f"run1 population drift: expected={expected_rows} actual={len(attempts)}"
        )
    source_identity = _identity_frame(attempts)
    symbols = sorted(source_identity["symbol"].unique())
    bounds = ExplicitBounds(DATA_START_MS, AS_OF_EXCLUSIVE_MS)
    loaded: dict[str, dict[str, pd.DataFrame]] = {}
    used_files: set[Path] = set()
    for symbol in symbols:
        loaded[symbol] = {
            "15m": load_klines(data_root, symbol, "15m", bounds).frame,
            "1h": load_klines(data_root, symbol, "1h", bounds).frame,
            "funding": load_funding(data_root, symbol, bounds).frame,
        }
        used_files.update(kline_paths(data_root, symbol, "15m"))
        used_files.update(kline_paths(data_root, symbol, "1h"))
        used_files.update(funding_paths(data_root, symbol))

    pairs, attempt_rows, summaries = _run_paired_control(
        attempts=attempts,
        loaded=loaded,
        magnitude_contract=magnitude_contract,
    )
    result_identity = _identity_frame(pd.DataFrame(attempt_rows))
    if not source_identity.equals(result_identity):
        raise RuntimeError("run2 paired-control identity mismatch")

    measurable = [
        summary["verdict"]
        for summary in summaries.values()
        if summary["verdict"] != "INSUFFICIENT_CAPACITY"
    ]
    if "MAGNITUDE_PRESENT_SELECTION_UNPROVEN" in measurable:
        verdict = "MAGNITUDE_PRESENT_SELECTION_UNPROVEN"
    elif measurable:
        verdict = "MAGNITUDE_SCARCE"
    else:
        verdict = "INSUFFICIENT_CAPACITY"

    output_dir = root / repair_contract["remeasurement"]["new_output"]
    temp_dir = output_dir.with_name(output_dir.name + ".tmp")
    if output_dir.exists() or temp_dir.exists():
        raise RuntimeError("run2 output already exists")
    manifest = build_manifest(root, data_root, bounds, used_files)
    manifest["source"] = repair_contract["boundaries"]["merged_snapshot_root"]
    manifest.pop("manifest_payload_sha256", None)
    manifest["manifest_payload_sha256"] = canonical_sha256(manifest)
    temp_dir.mkdir(parents=True)
    try:
        pair_path = temp_dir / "paired_outcomes.parquet"
        pd.DataFrame([_pair_flat(pair) for pair in pairs]).to_parquet(
            pair_path, index=False
        )
        attempt_path = temp_dir / "attempt_ledger.parquet"
        pd.DataFrame(attempt_rows).to_parquet(attempt_path, index=False)
        manifest_path = temp_dir / "dataset_manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
        )
        report = {
            "schema_version": "MagnitudeFeasibilityCoverageRepairedReportV1",
            "harness_version": HARNESS_VERSION,
            "stamp": STAMP,
            "claim_type": "ORACLE_UPPER_BOUND_NOT_EXECUTABLE",
            "overall_verdict": verdict,
            "paired_control": {
                "source_attempt_sha256": frozen["run1_attempt_ledger_sha256"],
                "source_rows": len(source_identity),
                "result_rows": len(result_identity),
                "identity_exact": True,
            },
            "repair_contract_sha256": sha256_file(root / REPAIR_CONTRACT_REL),
            "repair_card_sha256": seal["files"][REPAIR_CARD_REL.as_posix()],
            "repair_implementation_seal_sha256": seal[
                "repair_implementation_seal_sha256"
            ],
            "run2_seal_sha256": run2_seal_sha256,
            "overlay_manifest_sha256": seal["overlay_manifest_sha256"],
            "merged_manifest_sha256": seal["merged_manifest_sha256"],
            "dataset_manifest_payload_sha256": manifest[
                "manifest_payload_sha256"
            ],
            "cohorts": summaries,
            "artifacts": {
                "paired_outcomes.parquet": sha256_file(pair_path),
                "attempt_ledger.parquet": sha256_file(attempt_path),
                "dataset_manifest.json": sha256_file(manifest_path),
            },
        }
        report["report_payload_sha256"] = canonical_sha256(report)
        report["signature"] = {
            "signer": "Codex",
            "method": "sha256-canonical-json",
            "value": report["report_payload_sha256"],
        }
        (temp_dir / "signed_report.json").write_text(
            json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
        )
        temp_dir.rename(output_dir)
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    return output_dir


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--run2-seal-sha256", required=True)
    args = parser.parse_args()
    print(run(args.root, args.run2_seal_sha256))


if __name__ == "__main__":
    main()
