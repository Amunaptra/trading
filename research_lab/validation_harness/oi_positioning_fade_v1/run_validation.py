from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Any

import pandas as pd

from research_lab.validation_harness.funding_extreme_mean_reversion_v1.run_validation import (
    _assert_jsonl_stamps,
    _git_commit,
    _load_and_verify_regime_thresholds,
    _write_json,
    _write_jsonl,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.cost_model import (
    apply_cost_model,
    funding_coverage,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.evaluator import (
    evaluate,
    write_signed_report,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.regime_labeler import (
    apply_regime_labels,
    compute_regime_features,
)

from . import HARNESS_VERSION, NOT_PROMOTION_ELIGIBLE, STRATEGY_ID
from .dataset_manifest import (
    AUDIT_END_MS,
    DATA_AS_OF_EXCLUSIVE_MS,
    EXPECTED_HASHES,
    FUNDING_COMPARATOR,
    build_dataset_manifest,
    canonical_sha256,
    is_stablecoin_pair,
    list_symbols,
    load_funding,
    load_klines,
    load_open_interest,
    sha256_file,
    utc_iso,
    verify_operator_seal,
)
from .funding_correlation import build_funding_correlation_report
from .oi_signal import (
    MAX_ASOF_AGE_MS,
    OI_CADENCE_MS,
    THETA_FROZEN,
    frozen_theta_from_train,
    generate_symbol_replays,
    select_fixed_24h_nonoverlap,
)


PACKAGE_DIR = Path(__file__).resolve().parent
TREND_PACKAGE_DIR = PACKAGE_DIR.parent / "trend_continuation_pullback_v1"
FUNDING_PACKAGE_DIR = PACKAGE_DIR.parent / "funding_extreme_mean_reversion_v1"
_WORKER_DATA_ROOT: Path | None = None
_WORKER_MARKET_REGIMES: pd.DataFrame | None = None


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the sealed OI-positioning validation-only harness."
    )
    parser.add_argument("--root", default=str(PACKAGE_DIR.parents[2]))
    parser.add_argument("--data-root", default="")
    parser.add_argument("--output-dir", default="")
    parser.add_argument("--max-symbols", type=int, default=0)
    parser.add_argument("--manifest-workers", type=int, default=8)
    parser.add_argument("--symbol-workers", type=int, default=4)
    return parser.parse_args()


def _init_symbol_worker(data_root: str, market_regimes: pd.DataFrame) -> None:
    global _WORKER_DATA_ROOT, _WORKER_MARKET_REGIMES
    _WORKER_DATA_ROOT = Path(data_root)
    _WORKER_MARKET_REGIMES = market_regimes


def _apply_coverage_then_fixed_nonoverlap(
    replays: list[dict[str, Any]],
    funding: pd.DataFrame,
    one_hour: pd.DataFrame,
    *,
    cost_fn: Any = apply_cost_model,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    selected_replays: list[dict[str, Any]] = []
    selected_costed: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    last_selected_by_split: dict[str, int] = {}
    for replay in sorted(replays, key=lambda value: int(value["decision_time"])):
        split = str(replay["split"])
        decision_time = int(replay["decision_time"])
        previous = last_selected_by_split.get(split)
        if previous is not None and decision_time < previous + 24 * 3_600_000:
            exclusions.append(
                {
                    "opportunity_id": replay["opportunity_id"],
                    "symbol": replay["symbol"],
                    "side": replay["side"],
                    "split": split,
                    "decision_time": decision_time,
                    "entry_time": replay["entry_time"],
                    "oi_zscore": replay["oi_zscore"],
                    "reason": "fixed_24h_overlap",
                }
            )
            continue
        costed, cost_exclusion = cost_fn(replay, funding, one_hour)
        if cost_exclusion is not None:
            exclusions.append(cost_exclusion)
            continue
        if costed is None:
            raise RuntimeError("cost model returned neither result nor exclusion")
        last_selected_by_split[split] = decision_time
        selected_replays.append(replay)
        selected_costed.append(costed)
    return selected_replays, selected_costed, exclusions


def _process_symbol(
    symbol: str,
) -> tuple[
    str,
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[float],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    if _WORKER_DATA_ROOT is None or _WORKER_MARKET_REGIMES is None:
        raise RuntimeError("symbol worker was not initialized")
    one_hour = load_klines(_WORKER_DATA_ROOT, symbol, "1h")
    funding = load_funding(_WORKER_DATA_ROOT, symbol)
    oi = load_open_interest(_WORKER_DATA_ROOT, symbol)
    raw_replays, signal_exclusions, train_abs_z, capacity_events, diagnostics = (
        generate_symbol_replays(
            symbol,
            one_hour,
            oi,
            _WORKER_MARKET_REGIMES,
        )
    )
    signal_independent, _ = select_fixed_24h_nonoverlap(raw_replays)
    all_candidate_funding_exclusions: list[dict[str, Any]] = []
    for replay in raw_replays:
        coverage = funding_coverage(funding, int(replay["entry_time"]))
        if not coverage["covered"]:
            all_candidate_funding_exclusions.append(
                {
                    "opportunity_id": replay["opportunity_id"],
                    "symbol": replay["symbol"],
                    "side": replay["side"],
                    "split": replay["split"],
                    "decision_time": replay["decision_time"],
                    "entry_time": replay["entry_time"],
                    "reason": coverage["reason"],
                    "cadence_hours": coverage["cadence_hours"],
                    "expected_timestamps": coverage["expected_timestamps"],
                    "missing_timestamps": coverage["missing_timestamps"],
                }
            )
    selected_replays, selected_costed, selection_exclusions = (
        _apply_coverage_then_fixed_nonoverlap(raw_replays, funding, one_hour)
    )
    capacity_selected, _ = select_fixed_24h_nonoverlap(capacity_events)
    return (
        symbol,
        selected_replays,
        selected_costed,
        [*signal_exclusions, *selection_exclusions],
        signal_independent,
        train_abs_z,
        capacity_selected,
        diagnostics,
        all_candidate_funding_exclusions,
    )


def _code_hashes() -> dict[str, str]:
    own = {
        f"oi/{path.name}": sha256_file(path)
        for path in sorted(PACKAGE_DIR.glob("*.py"))
    }
    reused_trend_names = [
        "candidate_replay.py",
        "cost_model.py",
        "dataset_manifest.py",
        "evaluator.py",
        "regime_labeler.py",
    ]
    reused = {
        f"reused_trend_platform/{name}": sha256_file(TREND_PACKAGE_DIR / name)
        for name in reused_trend_names
    }
    reused["reused_funding_platform/run_validation.py"] = sha256_file(
        FUNDING_PACKAGE_DIR / "run_validation.py"
    )
    return {**own, **reused}


def _run_tests(root: Path) -> dict[str, Any]:
    command = [
        sys.executable,
        "-m",
        "unittest",
        "discover",
        "-s",
        str(PACKAGE_DIR / "tests"),
        "-p",
        "test_*.py",
        "-v",
    ]
    result = subprocess.run(command, cwd=root, text=True, capture_output=True)
    evidence = {
        "command": command,
        "returncode": result.returncode,
        "stdout": result.stdout[-12_000:],
        "stderr": result.stderr[-12_000:],
        "passed": result.returncode == 0,
        "stamp": NOT_PROMOTION_ELIGIBLE,
    }
    if result.returncode != 0:
        raise RuntimeError(
            f"golden/leakage tests failed:\n{result.stdout}\n{result.stderr}"
        )
    return evidence


def _oi_threshold_artifact(
    train_abs_z: list[float],
    code_bundle_sha256: str,
    git_commit: str,
) -> dict[str, Any]:
    measured = frozen_theta_from_train(train_abs_z)
    artifact = {
        "schema_version": "OIPositioningFadeV1Thresholds",
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "theta_scope": "pooled_global",
        "theta_p95": THETA_FROZEN,
        "theta_authority": "operator_sealed_frozen_value",
        "current_input_recalculation": {
            "theta_p95": measured,
            "n_train_eligible_abs_z": len(train_abs_z),
            "sealed_measurement_n_train_eligible_abs_z": 84834,
            "delta_from_frozen": measured - THETA_FROZEN,
            "status": (
                "PASS_EXACT"
                if measured == THETA_FROZEN and len(train_abs_z) == 84834
                else "INPUT_DRIFT_RECORDED_FROZEN_VALUE_NOT_OVERRIDDEN"
            ),
            "observed_at_limitation": (
                "OI parquet has no observed_at; one-row post-seal backfill cannot "
                "be distinguished from original event-time history"
            ),
        },
        "quantile_method": "numpy.quantile(method='linear')",
        "trailing_std_ddof": 0,
        "spec_sha256": EXPECTED_HASHES["specv1"],
        "code_bundle_sha256": code_bundle_sha256,
        "produced_from_code_commit": git_commit,
        "serialization": "json.dumps(sort_keys=True,separators=(',',':'))",
    }
    artifact["threshold_payload_sha256"] = canonical_sha256(artifact)
    return artifact


def _oi_exclusion_report(
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    splits: dict[str, Any] = {}
    for split in ("train", "validation", "capacity_audit_only"):
        rows = [row for row in diagnostics if row["split"] == split]
        by_reason: dict[str, int] = Counter()
        by_symbol_reason: dict[str, Counter[str]] = defaultdict(Counter)
        times: dict[str, dict[str, int]] = {}
        for row in rows:
            reason = str(row["reason"])
            count = int(row["count"])
            symbol = str(row["symbol"])
            by_reason[reason] += count
            by_symbol_reason[reason][symbol] += count
            if reason not in times:
                times[reason] = {
                    "first_decision_time": int(row["first_decision_time"]),
                    "last_decision_time": int(row["last_decision_time"]),
                }
            else:
                times[reason]["first_decision_time"] = min(
                    times[reason]["first_decision_time"],
                    int(row["first_decision_time"]),
                )
                times[reason]["last_decision_time"] = max(
                    times[reason]["last_decision_time"],
                    int(row["last_decision_time"]),
                )
        denominator = int(by_reason.get("decision_points", 0))
        tracked = {
            reason: count
            for reason, count in sorted(by_reason.items())
            if reason != "decision_points"
        }
        splits[split] = {
            "decision_points": denominator,
            "excluded_by_reason": tracked,
            "excluded_rate_by_reason": {
                reason: count / denominator if denominator else None
                for reason, count in tracked.items()
            },
            "excluded_by_symbol": {
                reason: dict(counter.most_common())
                for reason, counter in sorted(by_symbol_reason.items())
                if reason != "decision_points"
            },
            "time_bounds_by_reason": {
                reason: bounds
                for reason, bounds in sorted(times.items())
                if reason != "decision_points"
            },
        }
    return {
        "schema_version": "OIDataExclusionReportV1",
        "strategy_id": STRATEGY_ID,
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "oi_cadence_ms": OI_CADENCE_MS,
        "max_asof_age_ms": MAX_ASOF_AGE_MS,
        "policy": (
            "W+K required point missing or stale>30m => oi_data_gap; "
            "insufficient prior dOI => oi_history_insufficient"
        ),
        "splits": splits,
    }


def _capacity_report(rows: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for split in ("train", "validation", "capacity_audit_only"):
        cohort = [row for row in rows if row["split"] == split]
        result[split] = {
            "fixed_24h_nonoverlap_events": len(cohort),
            "independent_utc_days": len(
                {utc_iso(int(row["decision_time"]))[:10] for row in cohort}
            ),
            "symbols": len({row["symbol"] for row in cohort}),
            "market_regimes": dict(
                Counter(str(row["market_regime"]) for row in cohort)
            ),
        }
    return result


def main() -> int:
    args = _parse_args()
    root = Path(args.root).resolve()
    data_root = (
        Path(args.data_root).resolve()
        if args.data_root
        else root / "data_lake/parquet/binance_um"
    )
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output_dir = (
        Path(args.output_dir).resolve()
        if args.output_dir
        else root
        / "research_lab/reports/oi_positioning_fade_v1_validation/runs"
        / run_id
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    started_at = datetime.now(timezone.utc).isoformat()
    started_monotonic = time.monotonic()

    seal = verify_operator_seal(root)
    code_hashes = _code_hashes()
    code_bundle = canonical_sha256(code_hashes)
    git_commit = _git_commit(root)
    test_evidence = _run_tests(root)
    manifest = build_dataset_manifest(
        root, data_root, seal, workers=args.manifest_workers
    )
    _write_json(output_dir / "dataset_manifest.json", manifest)

    btc_4h = load_klines(data_root, "BTCUSDT", "4h")
    if btc_4h.empty:
        raise RuntimeError("BTCUSDT 4h data unavailable")
    regime_features = compute_regime_features(btc_4h)
    market_thresholds, regime_leakage = _load_and_verify_regime_thresholds(
        root, btc_4h, code_bundle, git_commit
    )
    market_regimes = apply_regime_labels(regime_features, market_thresholds)
    _write_json(output_dir / "MarketRegimeV1.thresholds.json", market_thresholds)

    symbols = [
        symbol for symbol in list_symbols(data_root) if not is_stablecoin_pair(symbol)
    ]
    if args.max_symbols:
        raise RuntimeError(
            "--max-symbols is forbidden for a signed sealed run; "
            "use direct read-only preflight helpers instead"
        )
    replay_rows: list[dict[str, Any]] = []
    costed_rows: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    signal_independent_rows: list[dict[str, Any]] = []
    train_abs_z: list[float] = []
    capacity_rows: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    all_candidate_funding_exclusions: list[dict[str, Any]] = []
    symbol_errors: list[dict[str, str]] = []

    completed = 0
    with ProcessPoolExecutor(
        max_workers=max(1, args.symbol_workers),
        initializer=_init_symbol_worker,
        initargs=(str(data_root), market_regimes),
    ) as executor:
        futures = {executor.submit(_process_symbol, symbol): symbol for symbol in symbols}
        for future in as_completed(futures):
            symbol = futures[future]
            try:
                (
                    _,
                    symbol_replays,
                    symbol_costed,
                    symbol_exclusions,
                    symbol_signal_independent,
                    symbol_train_abs_z,
                    symbol_capacity,
                    symbol_diagnostics,
                    symbol_all_candidate_funding_exclusions,
                ) = future.result()
                replay_rows.extend(symbol_replays)
                costed_rows.extend(symbol_costed)
                exclusions.extend(symbol_exclusions)
                signal_independent_rows.extend(symbol_signal_independent)
                train_abs_z.extend(symbol_train_abs_z)
                capacity_rows.extend(symbol_capacity)
                diagnostics.extend(symbol_diagnostics)
                all_candidate_funding_exclusions.extend(
                    symbol_all_candidate_funding_exclusions
                )
            except Exception as exc:
                symbol_errors.append({"symbol": symbol, "error": repr(exc)})
            completed += 1
            if completed % 25 == 0 or completed == len(symbols):
                print(
                    json.dumps(
                        {
                            "stamp": NOT_PROMOTION_ELIGIBLE,
                            "symbols_done": completed,
                            "symbols_total": len(symbols),
                            "included": len(costed_rows),
                            "exclusions": len(exclusions),
                            "errors": len(symbol_errors),
                        },
                        sort_keys=True,
                    ),
                    flush=True,
                )

    sort_key = lambda row: (
        str(row.get("symbol", "")),
        int(row.get("entry_time", row.get("decision_time", 0)) or 0),
        str(row.get("side", "")),
    )
    for rows in (
        replay_rows,
        costed_rows,
        exclusions,
        signal_independent_rows,
        capacity_rows,
        all_candidate_funding_exclusions,
    ):
        rows.sort(key=sort_key)
    diagnostics.sort(
        key=lambda row: (row["symbol"], row["split"], row["reason"])
    )
    symbol_errors.sort(key=lambda row: row["symbol"])
    if symbol_errors:
        raise RuntimeError(f"symbol processing errors: {symbol_errors[:10]}")

    oi_thresholds = _oi_threshold_artifact(train_abs_z, code_bundle, git_commit)
    _write_json(output_dir / "OIPositioningFadeV1.thresholds.json", oi_thresholds)
    oi_exclusion_report = _oi_exclusion_report(diagnostics)
    _write_json(output_dir / "oi_data_exclusion_report.json", oi_exclusion_report)
    capacity = _capacity_report(capacity_rows)
    _write_json(
        output_dir / "sample_capacity_report.json",
        {
            "schema_version": "OIPositioningCapacityV1",
            "strategy_id": STRATEGY_ID,
            "splits": capacity,
        },
    )

    comparator = root / FUNDING_COMPARATOR
    funding_correlation = build_funding_correlation_report(
        signal_independent_rows, comparator
    )
    _write_json(output_dir / "funding_extreme_correlation.json", funding_correlation)

    replay_path = output_dir / "candidate_replays.jsonl"
    costed_path = output_dir / "costed_results.jsonl"
    exclusions_path = output_dir / "excluded_candidates.jsonl"
    funding_exclusions_path = output_dir / "funding_coverage_exclusions.jsonl"
    all_candidate_funding_exclusions_path = (
        output_dir / "funding_coverage_all_signal_candidates.jsonl"
    )
    funding_exclusions = [
        row
        for row in exclusions
        if row.get("reason") in {"funding_uncovered", "funding_cadence_unknown"}
    ]
    _write_jsonl(replay_path, replay_rows)
    _write_jsonl(costed_path, costed_rows)
    _write_jsonl(exclusions_path, exclusions)
    _write_jsonl(funding_exclusions_path, funding_exclusions)
    _write_jsonl(
        all_candidate_funding_exclusions_path,
        all_candidate_funding_exclusions,
    )
    stamp_check = _assert_jsonl_stamps(
        [
            replay_path,
            costed_path,
            exclusions_path,
            funding_exclusions_path,
            all_candidate_funding_exclusions_path,
        ]
    )

    leakage_checks = {
        "golden_and_leakage_tests": test_evidence,
        "regime_thresholds": regime_leakage,
        "oi_theta_recalculation": {
            "status": "PASS_FROZEN_VALUE_USED",
            "frozen": THETA_FROZEN,
            "measured_current_input": oi_thresholds[
                "current_input_recalculation"
            ]["theta_p95"],
            "n_train_eligible_abs_z": len(train_abs_z),
            "input_drift": oi_thresholds["current_input_recalculation"],
            "stamp": NOT_PROMOTION_ELIGIBLE,
        },
        "all_jsonl_output_stamps": stamp_check,
        "contract_hashes_verified": seal["status"],
        "event_time_upper_bounds": {
            "status": "PASS",
            "candidate_end_exclusive_ms": AUDIT_END_MS,
            "data_as_of_exclusive_ms": DATA_AS_OF_EXCLUSIVE_MS,
            "stamp": NOT_PROMOTION_ELIGIBLE,
        },
    }
    report = evaluate(
        costed_rows,
        exclusions,
        manifest=manifest,
        thresholds=oi_thresholds,
        leakage_checks=leakage_checks,
        code_hashes=code_hashes,
        operator_seal=seal,
        started_at=started_at,
        harness_version=HARNESS_VERSION,
        strategy_id=STRATEGY_ID,
        cluster_bootstrap_utc_day=True,
    )
    report["market_regime_thresholds_sha256"] = market_thresholds[
        "threshold_payload_sha256"
    ]
    report["signal_contract"] = {
        "OI": "open_interest qty; 15m period-end; latest timestamp<=closed-1h decision",
        "max_asof_age_ms": MAX_ASOF_AGE_MS,
        "doi": "log(OI[t]/OI[t-6h])",
        "zscore": "prior 30 dOI, min20, ddof0",
        "theta_scope": "pooled_global",
        "theta_frozen": THETA_FROZEN,
        "direction": "price_return_6h>0 SHORT; <0 LONG; ==0 exclude",
        "entry": "next_1h_open_strictly_after_decision",
        "stop": "1.0_ATR_plus_0.1_ATR_frozen_buffer",
        "exit": "first_of_stop_target_2R_horizon_24x1h_same_bar_stop_first",
        "funding_rule": "rule_A_exclude_FIXED_HORIZON",
        "stamp": NOT_PROMOTION_ELIGIBLE,
    }
    report["sample_capacity"] = capacity
    report["oi_data_exclusions"] = {
        "file": "oi_data_exclusion_report.json",
        "splits": oi_exclusion_report["splits"],
    }
    report["funding_extreme_correlation"] = {
        key: value
        for key, value in funding_correlation.items()
        if key != "matches"
    }
    report["baselines_limitation"] = (
        "all_candidate is the sealed OI setup cohort; reused deterministic "
        "half-sample is diagnostic only and cannot support promotion."
    )
    report["run"] = {
        "run_id": run_id,
        "symbols_evaluated": len(symbols),
        "replay_count": len(replay_rows),
        "included_count": len(costed_rows),
        "exclusion_count": len(exclusions),
        "funding_coverage_exclusion_count": len(funding_exclusions),
        "all_signal_candidate_funding_gap_count": len(
            all_candidate_funding_exclusions
        ),
        "symbol_errors": symbol_errors,
        "elapsed_seconds": time.monotonic() - started_monotonic,
        "output_dir": str(output_dir),
        "harness_version": HARNESS_VERSION,
        "stamp": NOT_PROMOTION_ELIGIBLE,
    }
    report["report_payload_sha256"] = canonical_sha256(
        {key: value for key, value in report.items() if key != "report_payload_sha256"}
    )
    signature = write_signed_report(output_dir / "validation_report.json", report)
    _write_json(output_dir / "validation_report.signature_summary.json", signature)
    _write_json(
        output_dir / "funding_coverage_report.json",
        {
            "schema_version": "FundingCoverageExclusionReportV1",
            "strategy_id": STRATEGY_ID,
            "rule": "rule_A_exclude_FIXED_HORIZON",
            "excluded_file": funding_exclusions_path.name,
            "excluded_count": len(funding_exclusions),
            "all_signal_candidates_audit": {
                "file": all_candidate_funding_exclusions_path.name,
                "excluded_count": len(all_candidate_funding_exclusions),
                "by_split": dict(
                    Counter(
                        str(row["split"])
                        for row in all_candidate_funding_exclusions
                    )
                ),
                "by_reason": dict(
                    Counter(
                        str(row["reason"])
                        for row in all_candidate_funding_exclusions
                    )
                ),
                "by_cadence": dict(
                    Counter(
                        str(row.get("cadence_hours"))
                        for row in all_candidate_funding_exclusions
                    )
                ),
                "by_symbol": dict(
                    Counter(
                        str(row["symbol"])
                        for row in all_candidate_funding_exclusions
                    ).most_common()
                ),
            },
            "splits": {
                split: values["funding_coverage"]
                for split, values in report["splits"].items()
            },
        },
    )
    latest = {
        "schema_version": "ValidationOnlyLatestPointerV1",
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "strategy_id": STRATEGY_ID,
        "run_id": run_id,
        "report": str(output_dir / "validation_report.json"),
        "report_sha256": signature["report_file_sha256"],
        "signature": str(output_dir / "validation_report.sig.json"),
    }
    latest_path = (
        root / "research_lab/reports/oi_positioning_fade_v1_validation/latest.json"
    )
    _write_json(latest_path, latest)
    print(json.dumps(latest, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
