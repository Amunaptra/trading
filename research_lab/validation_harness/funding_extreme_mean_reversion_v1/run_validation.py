from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Any

import pandas as pd

from research_lab.validation_harness.trend_continuation_pullback_v1.cost_model import (
    apply_cost_model,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.evaluator import (
    evaluate,
    write_signed_report,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.regime_labeler import (
    apply_regime_labels,
    compute_regime_features,
    fit_train_thresholds,
)

from . import HARNESS_VERSION, NOT_PROMOTION_ELIGIBLE, STRATEGY_ID
from .dataset_manifest import (
    AS_OF_EXCLUSIVE_MS,
    build_dataset_manifest,
    canonical_sha256,
    is_stablecoin_pair,
    list_symbols,
    load_funding,
    load_klines,
    sha256_file,
    verify_operator_seal,
)
from .funding_signal import (
    THETA_FROZEN,
    generate_symbol_replays,
)


PACKAGE_DIR = Path(__file__).resolve().parent
REUSED_PACKAGE_DIR = PACKAGE_DIR.parent / "trend_continuation_pullback_v1"
_WORKER_DATA_ROOT: Path | None = None
_WORKER_MARKET_REGIMES: pd.DataFrame | None = None


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the sealed funding-extreme validation-only harness."
    )
    parser.add_argument("--root", default=str(PACKAGE_DIR.parents[2]))
    parser.add_argument("--data-root", default="")
    parser.add_argument("--output-dir", default="")
    parser.add_argument("--max-symbols", type=int, default=0)
    parser.add_argument("--manifest-workers", type=int, default=8)
    parser.add_argument("--symbol-workers", type=int, default=4)
    parser.add_argument("--skip-tests", action="store_true")
    return parser.parse_args()


def _init_symbol_worker(data_root: str, market_regimes: pd.DataFrame) -> None:
    global _WORKER_DATA_ROOT, _WORKER_MARKET_REGIMES
    _WORKER_DATA_ROOT = Path(data_root)
    _WORKER_MARKET_REGIMES = market_regimes


def _process_symbol(
    symbol: str,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    if _WORKER_DATA_ROOT is None or _WORKER_MARKET_REGIMES is None:
        raise RuntimeError("symbol worker was not initialized")
    one_hour = load_klines(_WORKER_DATA_ROOT, symbol, "1h")
    funding = load_funding(_WORKER_DATA_ROOT, symbol)
    replays, signal_exclusions = generate_symbol_replays(
        symbol,
        one_hour,
        funding,
        _WORKER_MARKET_REGIMES,
    )
    selected_replays, selected_costed, selection_exclusions = (
        _apply_coverage_then_fixed_nonoverlap(replays, funding, one_hour)
    )
    exclusions = [*signal_exclusions, *selection_exclusions]
    return symbol, selected_replays, selected_costed, exclusions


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
        last_selected = last_selected_by_split.get(split)
        if last_selected is not None and decision_time < last_selected + 24 * 3_600_000:
            exclusions.append(
                {
                    "opportunity_id": replay["opportunity_id"],
                    "symbol": replay["symbol"],
                    "side": replay["side"],
                    "split": split,
                    "decision_time": decision_time,
                    "entry_time": replay["entry_time"],
                    "funding_zscore": replay["funding_zscore"],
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


def _git_commit(root: Path) -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return "unavailable"


def _code_hashes(root: Path) -> dict[str, str]:
    own = {
        f"funding/{path.name}": sha256_file(path)
        for path in sorted(PACKAGE_DIR.glob("*.py"))
    }
    reused_names = [
        "candidate_replay.py",
        "cost_model.py",
        "dataset_manifest.py",
        "evaluator.py",
        "regime_labeler.py",
    ]
    reused = {
        f"reused_trend_platform/{name}": sha256_file(REUSED_PACKAGE_DIR / name)
        for name in reused_names
    }
    return {**own, **reused}


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    stamped = (
        value
        if isinstance(value, dict) and value.get("stamp") == NOT_PROMOTION_ELIGIBLE
        else {**value, "stamp": NOT_PROMOTION_ELIGIBLE}
    )
    path.write_text(
        json.dumps(stamped, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            stamped = {**row, "stamp": NOT_PROMOTION_ELIGIBLE}
            handle.write(
                json.dumps(stamped, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                + "\n"
            )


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
        raise RuntimeError(f"golden/leakage tests failed:\n{result.stdout}\n{result.stderr}")
    return evidence


def _load_and_verify_regime_thresholds(
    root: Path,
    btc_4h: pd.DataFrame,
    code_bundle_sha256: str,
    git_commit: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    path = root / "docs/arch/contracts/MarketRegimeV1.thresholds.json"
    thresholds = json.loads(path.read_text(encoding="utf-8"))
    payload = {key: value for key, value in thresholds.items() if key != "threshold_payload_sha256"}
    if canonical_sha256(payload) != thresholds.get("threshold_payload_sha256"):
        raise RuntimeError("reused MarketRegimeV1 thresholds payload hash mismatch")
    fresh = fit_train_thresholds(
        compute_regime_features(btc_4h),
        code_bundle_sha256,
        git_commit,
    )
    keys = [
        "theta_up",
        "theta_down",
        "train_tercile_33",
        "train_tercile_67",
        "n_defined_bars",
    ]
    mismatches = {
        key: {"frozen": thresholds.get(key), "fresh": fresh.get(key)}
        for key in keys
        if thresholds.get(key) != fresh.get(key)
    }
    if mismatches:
        raise RuntimeError(f"reused MarketRegimeV1 threshold drift: {mismatches}")

    mutated = btc_4h.copy()
    train_end = int(datetime(2026, 5, 20, tzinfo=timezone.utc).timestamp() * 1000)
    mutated.loc[mutated["close_time"] >= train_end, "close"] *= 100.0
    future_mutated = fit_train_thresholds(
        compute_regime_features(mutated),
        code_bundle_sha256,
        git_commit,
    )
    if any(fresh[key] != future_mutated[key] for key in keys):
        raise RuntimeError("MarketRegimeV1 train-only future mutation leakage")
    return thresholds, {
        "name": "MarketRegimeV1_reuse_and_train_only_future_mutation",
        "status": "PASS",
        "compared_fields": keys,
        "frozen_thresholds_file_sha256": sha256_file(path),
        "stamp": NOT_PROMOTION_ELIGIBLE,
    }


def _assert_jsonl_stamps(paths: list[Path]) -> dict[str, Any]:
    checked = 0
    for path in paths:
        with path.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                checked += 1
                if json.loads(line).get("stamp") != NOT_PROMOTION_ELIGIBLE:
                    raise RuntimeError(f"missing output stamp: {path}:{line_number}")
    return {
        "name": "all_jsonl_rows_NOT_PROMOTION_ELIGIBLE",
        "status": "PASS",
        "rows_checked": checked,
        "stamp": NOT_PROMOTION_ELIGIBLE,
    }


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
        / "research_lab/reports/funding_extreme_mean_reversion_v1_validation/runs"
        / run_id
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    started_at = datetime.now(timezone.utc).isoformat()
    started_monotonic = time.monotonic()

    seal = verify_operator_seal(root)
    code_hashes = _code_hashes(root)
    code_bundle = canonical_sha256(code_hashes)
    git_commit = _git_commit(root)
    test_evidence = (
        {"passed": False, "skipped": True, "stamp": NOT_PROMOTION_ELIGIBLE}
        if args.skip_tests
        else _run_tests(root)
    )

    manifest = build_dataset_manifest(
        root,
        data_root,
        seal,
        workers=args.manifest_workers,
    )
    _write_json(output_dir / "dataset_manifest.json", manifest)

    btc_4h = load_klines(data_root, "BTCUSDT", "4h")
    if btc_4h.empty:
        raise RuntimeError("BTCUSDT 4h data unavailable")
    regime_features = compute_regime_features(btc_4h)
    thresholds, regime_leakage = _load_and_verify_regime_thresholds(
        root,
        btc_4h,
        code_bundle,
        git_commit,
    )
    market_regimes = apply_regime_labels(regime_features, thresholds)
    _write_json(output_dir / "MarketRegimeV1.thresholds.json", thresholds)

    symbols = [symbol for symbol in list_symbols(data_root) if not is_stablecoin_pair(symbol)]
    if args.max_symbols:
        symbols = symbols[: args.max_symbols]
    replay_rows: list[dict[str, Any]] = []
    costed_rows: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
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
                _, symbol_replays, symbol_costed, symbol_exclusions = future.result()
                replay_rows.extend(symbol_replays)
                costed_rows.extend(symbol_costed)
                exclusions.extend(symbol_exclusions)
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
                            "replays": len(replay_rows),
                            "included": len(costed_rows),
                            "exclusions": len(exclusions),
                            "errors": len(symbol_errors),
                        },
                        sort_keys=True,
                    ),
                    flush=True,
                )

    replay_rows.sort(key=lambda row: (row["symbol"], row["entry_time"], row["side"]))
    costed_rows.sort(key=lambda row: (row["symbol"], row["entry_time"], row["side"]))
    exclusions.sort(
        key=lambda row: (
            row.get("symbol", ""),
            row.get("entry_time", row.get("decision_time", 0)),
            row.get("side", ""),
            row.get("reason", ""),
        )
    )
    symbol_errors.sort(key=lambda row: row["symbol"])

    replay_path = output_dir / "candidate_replays.jsonl"
    costed_path = output_dir / "costed_results.jsonl"
    exclusions_path = output_dir / "excluded_candidates.jsonl"
    funding_exclusions_path = output_dir / "funding_coverage_exclusions.jsonl"
    funding_coverage_exclusions = [
        item
        for item in exclusions
        if item.get("reason") in {"funding_uncovered", "funding_cadence_unknown"}
    ]
    _write_jsonl(replay_path, replay_rows)
    _write_jsonl(costed_path, costed_rows)
    _write_jsonl(exclusions_path, exclusions)
    _write_jsonl(funding_exclusions_path, funding_coverage_exclusions)
    stamp_check = _assert_jsonl_stamps(
        [replay_path, costed_path, exclusions_path, funding_exclusions_path]
    )

    leakage_checks = {
        "golden_and_leakage_tests": test_evidence,
        "regime_thresholds": regime_leakage,
        "all_jsonl_output_stamps": stamp_check,
        "contract_hashes_verified": seal["status"],
        "event_time_upper_bound": {
            "status": "PASS",
            "as_of_exclusive_ms": AS_OF_EXCLUSIVE_MS,
            "stamp": NOT_PROMOTION_ELIGIBLE,
        },
    }
    report = evaluate(
        costed_rows,
        exclusions,
        manifest=manifest,
        thresholds=thresholds,
        leakage_checks=leakage_checks,
        code_hashes=code_hashes,
        operator_seal=seal,
        started_at=started_at,
        harness_version=HARNESS_VERSION,
        strategy_id=STRATEGY_ID,
        cluster_bootstrap_utc_day=True,
    )
    report["signal_contract"] = {
        "funding_zscore": "PIT prior 30 events, min 20, ddof=0",
        "theta_frozen": THETA_FROZEN,
        "direction": "positive_extreme_SHORT; negative_extreme_LONG",
        "entry": "first_1h_open_strictly_after_funding_timestamp",
        "stop": "1.0_ATR_plus_0.1_ATR_frozen_buffer",
        "exit": "first_of_stop_target_2R_horizon_24x1h_same_bar_stop_first",
        "funding_rule": "rule_A_exclude_FIXED_HORIZON",
        "stamp": NOT_PROMOTION_ELIGIBLE,
    }
    report["baselines_limitation"] = (
        "all_extreme_events equals the primary setup cohort; the sealed spec does not "
        "fully define a non-extreme regime/time matched sampling algorithm, so the "
        "reused deterministic half-sample remains diagnostic and cannot support "
        "promotion."
    )
    report["run"] = {
        "run_id": run_id,
        "symbols_evaluated": len(symbols),
        "replay_count": len(replay_rows),
        "included_count": len(costed_rows),
        "exclusion_count": len(exclusions),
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
            "excluded_count": len(funding_coverage_exclusions),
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
        root / "research_lab/reports/funding_extreme_mean_reversion_v1_validation/latest.json"
    )
    _write_json(latest_path, latest)
    print(json.dumps(latest, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
