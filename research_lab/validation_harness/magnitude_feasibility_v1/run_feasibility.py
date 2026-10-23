from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter, defaultdict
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
    first_membership_decision_time,
    funding_paths,
    kline_paths,
    list_symbols,
    load_funding,
    load_klines,
    sha256_file,
)
from research_lab.validation_harness.alpha_discovery_v1.regime_panel import (
    apply_regime_labels,
    asof_regime,
    compute_regime_features,
)

from . import AS_OF_EXCLUSIVE_MS, DATA_START_MS, HARNESS_VERSION, STAMP
from .path_replay import replay_side
from .report import cohort_summary


CONTRACT_REL = Path(
    "docs/arch/magnitude_feasibility_v1/MagnitudeFeasibilityContractV1.yaml"
)
CARD_REL = Path("docs/arch/magnitude_feasibility_v1/FalsifiabilityCardV1.yaml")
SEAL_REL = Path("docs/arch/magnitude_feasibility_v1/ImplementationSealV1.json")


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _verify_contract(root: Path) -> tuple[dict[str, Any], str]:
    contract = _load_json(root / CONTRACT_REL)
    if contract["status"] != "FROZEN_BEFORE_RUN":
        raise RuntimeError("Magnitude contract is not frozen")
    if contract["promotion_eligibility"] != STAMP:
        raise RuntimeError("promotion stamp drift")
    return contract, sha256_file(root / CONTRACT_REL)


def _verify_implementation_seal(
    root: Path, expected_seal_sha256: str
) -> dict[str, Any]:
    path = root / SEAL_REL
    actual = sha256_file(path)
    if actual != expected_seal_sha256:
        raise RuntimeError(
            f"implementation seal drift: expected={expected_seal_sha256} actual={actual}"
        )
    seal = _load_json(path)
    for rel, expected in seal["files"].items():
        actual_file = sha256_file(root / rel)
        if actual_file != expected:
            raise RuntimeError(
                f"sealed source drift: {rel} expected={expected} actual={actual_file}"
            )
    return seal


def _baseline_index(root: Path, contract: dict[str, Any]) -> dict[str, dict[str, Any]]:
    spec = contract["data"]["baseline_manifest"]
    path = root / spec["path"]
    if sha256_file(path) != spec["file_sha256"]:
        raise RuntimeError("baseline manifest file hash drift")
    baseline = _load_json(path)
    if baseline["manifest_payload_sha256"] != spec["payload_sha256"]:
        raise RuntimeError("baseline manifest payload drift")
    if baseline["file_count"] != spec["file_count"]:
        raise RuntimeError("baseline manifest count drift")
    if baseline["total_bytes"] != spec["total_bytes"]:
        raise RuntimeError("baseline manifest bytes drift")
    return {entry["path"]: entry for entry in baseline["files"]}


def _verify_used_files(
    root: Path,
    used_files: set[Path],
    baseline: dict[str, dict[str, Any]],
) -> None:
    for path in sorted(used_files):
        rel = path.relative_to(root).as_posix()
        expected = baseline.get(rel)
        if expected is None:
            raise RuntimeError(f"used file absent from frozen baseline: {rel}")
        if path.stat().st_size != expected["size"]:
            raise RuntimeError(f"used file size drift: {rel}")
        if sha256_file(path) != expected["sha256"]:
            raise RuntimeError(f"used file hash drift: {rel}")


def _eligible_path(
    frame: pd.DataFrame,
    decision_time: int,
    bar_ms: int,
) -> pd.DataFrame:
    entry_time = decision_time + 1
    index = frame["open_time"].searchsorted(entry_time, side="left")
    return frame.iloc[index : index + 4].copy()


def _pair_flat(pair: dict[str, Any]) -> dict[str, Any]:
    row = {
        "cohort": pair["cohort"],
        "symbol": pair["symbol"],
        "decision_time": pair["decision_time"],
        "utc_day": pair["utc_day"],
        "market_regime": pair["market_regime"],
        "oracle_pair_success": pair["oracle_pair_success"],
        "stamp": STAMP,
    }
    for side in ("long", "short"):
        for key, value in pair[side].items():
            if key == "funding_coverage":
                row[f"{side}_funding_cadence_hours"] = value["cadence_hours"]
            elif key in {"cost", "cost_stress_1_5x"}:
                for metric, metric_value in value.items():
                    row[f"{side}_{key}_{metric}"] = metric_value
            else:
                row[f"{side}_{key}"] = value
    return row


def _run_cohort(
    *,
    name: str,
    config: dict[str, Any],
    symbols: list[str],
    loaded: dict[str, dict[str, pd.DataFrame]],
    memberships: dict[str, int],
    regimes: pd.DataFrame,
    contract: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    timeframe = str(config["path_bar"])
    bar_ms = int(config["horizon_ms"]) // int(config["holding_bars"])
    step_ms = int(config["independence_step_ms"])
    candidates_by_anchor: dict[int, list[str]] = defaultdict(list)
    first_entry = (
        (min(memberships.values()) + 1 + step_ms - 1) // step_ms
    ) * step_ms
    last_entry = AS_OF_EXCLUSIVE_MS - int(config["horizon_ms"])
    for entry_time in range(first_entry, last_entry + 1, step_ms):
        decision_time = entry_time - 1
        candidates_by_anchor[decision_time] = [
            symbol
            for symbol in symbols
            if memberships[symbol] <= decision_time
        ]

    exclusions: Counter[str] = Counter()
    included: list[dict[str, Any]] = []
    attempted_pairs = 0
    attempted_by_day: Counter[str] = Counter()
    eligible_anchors: dict[int, str] = {}
    eligible_regimes: set[str] = set()
    eligible_symbols: set[str] = set()
    attempt_ledger: list[dict[str, Any]] = []
    minimum_symbols = int(contract["data"]["minimum_symbols_per_anchor"])
    for decision_time, anchor_symbols in sorted(candidates_by_anchor.items()):
        if len(anchor_symbols) < minimum_symbols:
            exclusions["membership_anchor_below_minimum"] += len(anchor_symbols)
            continue
        anchor_day = pd.Timestamp(
            decision_time, unit="ms", tz="UTC"
        ).strftime("%Y-%m-%d")
        eligible_anchors[decision_time] = anchor_day
        eligible_symbols.update(anchor_symbols)
        regime = asof_regime(regimes, decision_time)
        if regime != "warmup_undefined":
            eligible_regimes.add(regime)
        anchor_pairs: list[dict[str, Any]] = []
        for symbol in anchor_symbols:
            attempted_pairs += 1
            attempted_by_day[anchor_day] += 1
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
            if long_error:
                exclusions[long_error] += 1
                attempt_ledger.append(
                    {
                        "stamp": STAMP,
                        "cohort": name,
                        "symbol": symbol,
                        "decision_time": decision_time,
                        "utc_day": anchor_day,
                        "market_regime": regime,
                        "included": False,
                        "exclusion_reason": long_error,
                        "oracle_pair_success": False,
                    }
                )
                continue
            short, short_error = replay_side(
                symbol=symbol,
                side="short",
                decision_time=decision_time,
                path=path,
                funding=loaded[symbol]["funding"],
                one_hour=loaded[symbol]["1h"],
                bar_ms=bar_ms,
            )
            if short_error:
                exclusions[short_error] += 1
                attempt_ledger.append(
                    {
                        "stamp": STAMP,
                        "cohort": name,
                        "symbol": symbol,
                        "decision_time": decision_time,
                        "utc_day": anchor_day,
                        "market_regime": regime,
                        "included": False,
                        "exclusion_reason": short_error,
                        "oracle_pair_success": False,
                    }
                )
                continue
            oracle_success = bool(
                long["target_first"] or short["target_first"]
            )
            anchor_pairs.append(
                {
                    "cohort": name,
                    "symbol": symbol,
                    "decision_time": decision_time,
                    "utc_day": anchor_day,
                    "market_regime": regime,
                    "long": long,
                    "short": short,
                    "oracle_pair_success": oracle_success,
                }
            )
            attempt_ledger.append(
                {
                    "stamp": STAMP,
                    "cohort": name,
                    "symbol": symbol,
                    "decision_time": decision_time,
                    "utc_day": anchor_day,
                    "market_regime": regime,
                    "included": True,
                    "exclusion_reason": None,
                    "oracle_pair_success": oracle_success,
                }
            )
        included.extend(anchor_pairs)

    capacity = {
        "anchors": len(eligible_anchors),
        "days": len(set(eligible_anchors.values())),
        "symbols": len(eligible_symbols),
        "regimes": len(eligible_regimes),
    }
    gates = {
        **contract["capacity_gates"][name],
        "oracle_pair_conservative_success_rate_minimum": contract[
            "capacity_gates"
        ][
            "oracle_pair_conservative_success_rate_minimum"
        ],
        "oracle_pair_conservative_success_ci_lower_minimum": contract[
            "capacity_gates"
        ][
            "oracle_pair_conservative_success_ci_lower_minimum"
        ],
        "funding_coverage_constrained_rate": contract["capacity_gates"][
            "funding_coverage_constrained_rate"
        ],
        "total_exclusion_constrained_rate": contract["capacity_gates"][
            "total_exclusion_constrained_rate"
        ],
    }
    summary = cohort_summary(
        cohort=name,
        pairs=included,
        exclusions=exclusions,
        attempted_pairs=attempted_pairs,
        attempted_by_day=dict(attempted_by_day),
        capacity=capacity,
        gates=gates,
    )
    return included, attempt_ledger, summary


def run(root: Path, seal_sha256: str) -> Path:
    root = root.resolve()
    contract, contract_sha = _verify_contract(root)
    seal = _verify_implementation_seal(root, seal_sha256)
    verify_frozen_cost_contract(root)
    output_dir = (root / contract["single_run_policy"]["output_dir"]).resolve()
    temp_dir = output_dir.with_name(output_dir.name + ".tmp")
    if output_dir.exists() or temp_dir.exists():
        raise RuntimeError("single-run output already exists")

    baseline = _baseline_index(root, contract)
    data_root = root / contract["data"]["source"]
    bounds = ExplicitBounds(DATA_START_MS, AS_OF_EXCLUSIVE_MS)
    symbols = list_symbols(data_root, ("1h",))
    loaded: dict[str, dict[str, pd.DataFrame]] = {}
    memberships: dict[str, int] = {}
    used_files: set[Path] = set()
    for symbol in symbols:
        one_hour = load_klines(data_root, symbol, "1h", bounds).frame
        membership = first_membership_decision_time(one_hour)
        if membership is None:
            continue
        fifteen = load_klines(data_root, symbol, "15m", bounds).frame
        funding = load_funding(data_root, symbol, bounds).frame
        loaded[symbol] = {"15m": fifteen, "1h": one_hour, "funding": funding}
        memberships[symbol] = membership
        used_files.update(kline_paths(data_root, symbol, "15m"))
        used_files.update(kline_paths(data_root, symbol, "1h"))
        used_files.update(funding_paths(data_root, symbol))
    symbols = sorted(loaded)

    btc4 = load_klines(data_root, "BTCUSDT", "4h", bounds).frame
    used_files.update(kline_paths(data_root, "BTCUSDT", "4h"))
    thresholds_path = (
        root
        / "research_lab/validation_harness/alpha_discovery_v1/outputs/"
        "stage1_round4_rank_symmetry/market_regime_thresholds.json"
    )
    thresholds = _load_json(thresholds_path)
    if sha256_file(thresholds_path) != contract["regime"]["threshold_file_sha256"]:
        raise RuntimeError("frozen MarketRegime threshold file hash drift")
    if (
        thresholds["threshold_payload_sha256"]
        != contract["regime"]["threshold_payload_sha256"]
    ):
        raise RuntimeError("frozen MarketRegime threshold payload drift")
    regime_contract = root / "docs/arch/contracts/MarketRegimeV1.yaml"
    if sha256_file(regime_contract) != contract["regime"]["contract_sha256"]:
        raise RuntimeError("MarketRegimeV1 contract hash drift")
    regimes = apply_regime_labels(compute_regime_features(btc4), thresholds)
    _verify_used_files(root, used_files, baseline)
    manifest = build_manifest(root, data_root, bounds, used_files)
    manifest["source"] = contract["data"]["source"]
    manifest.pop("manifest_payload_sha256", None)
    manifest["manifest_payload_sha256"] = canonical_sha256(manifest)

    all_pairs: list[dict[str, Any]] = []
    all_attempts: list[dict[str, Any]] = []
    summaries: dict[str, Any] = {}
    for name, config in contract["cohorts"].items():
        pairs, attempts, summary = _run_cohort(
            name=name,
            config=config,
            symbols=symbols,
            loaded=loaded,
            memberships=memberships,
            regimes=regimes,
            contract=contract,
        )
        all_pairs.extend(pairs)
        all_attempts.extend(attempts)
        summaries[name] = summary

    measurable = [
        value["verdict"]
        for value in summaries.values()
        if value["verdict"] != "INSUFFICIENT_CAPACITY"
    ]
    if "MAGNITUDE_PRESENT_SELECTION_UNPROVEN" in measurable:
        verdict = "MAGNITUDE_PRESENT_SELECTION_UNPROVEN"
    elif measurable:
        verdict = "MAGNITUDE_SCARCE"
    else:
        verdict = "INSUFFICIENT_CAPACITY"

    temp_dir.mkdir(parents=True)
    try:
        pair_path = temp_dir / "paired_outcomes.parquet"
        pd.DataFrame([_pair_flat(pair) for pair in all_pairs]).to_parquet(
            pair_path, index=False
        )
        attempts_path = temp_dir / "attempt_ledger.parquet"
        pd.DataFrame(all_attempts).to_parquet(attempts_path, index=False)
        manifest_path = temp_dir / "dataset_manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
        )
        report = {
            "schema_version": "MagnitudeFeasibilityReportV1",
            "harness_version": HARNESS_VERSION,
            "stamp": STAMP,
            "claim_type": "ORACLE_UPPER_BOUND_NOT_EXECUTABLE",
            "overall_verdict": verdict,
            "contract_sha256": contract_sha,
            "card_sha256": seal["files"][CARD_REL.as_posix()],
            "implementation_seal_sha256": seal_sha256,
            "sealed_source_files": seal["files"],
            "cost_contract_sha256": contract["economics"][
                "cost_contract_sha256"
            ],
            "market_regime_contract_sha256": contract["regime"][
                "contract_sha256"
            ],
            "market_regime_threshold_payload_sha256": thresholds[
                "threshold_payload_sha256"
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
            "signer": "Codex",
            "method": "sha256-canonical-json",
            "value": report["report_payload_sha256"],
        }
        report_path = temp_dir / "signed_report.json"
        report_path.write_text(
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
    parser.add_argument("--seal-sha256", required=True)
    args = parser.parse_args()
    print(run(args.root, args.seal_sha256))


if __name__ == "__main__":
    main()
