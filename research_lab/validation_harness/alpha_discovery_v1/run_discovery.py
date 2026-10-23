from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from research_lab.validation_harness.alpha_discovery_v1 import (
    DISCOVERY_AS_OF_EXCLUSIVE_MS,
    NOT_PROMOTION_ELIGIBLE,
    TIMEFRAMES,
)
from research_lab.validation_harness.alpha_discovery_v1.cost_horizon_adapter import (
    apply_cost_model,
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
    load_open_interest,
    oi_paths,
    sha256_file,
)
from research_lab.validation_harness.alpha_discovery_v1.family_scorers import (
    score_families,
)
from research_lab.validation_harness.alpha_discovery_v1.feature_panel import (
    build_cross_section_panel,
    build_symbol_features,
)
from research_lab.validation_harness.alpha_discovery_v1.independence_grid import (
    raw_candidate_density,
    thin_to_independence_grid,
)
from research_lab.validation_harness.alpha_discovery_v1.label_panel import (
    build_forward_label_panel,
)
from research_lab.validation_harness.alpha_discovery_v1.regime_panel import (
    apply_regime_labels,
    asof_regime,
    compute_regime_features,
    fit_train_thresholds,
)
from research_lab.validation_harness.alpha_discovery_v1.metrics_core import (
    benjamini_hochberg,
    spearman_rank_ic,
)
from research_lab.validation_harness.alpha_discovery_v1.scorecard import (
    build_signed_scorecard,
    evaluate_hypothesis,
    write_scorecard,
)
from research_lab.validation_harness.alpha_discovery_v1.scoring_contract import (
    STAGE1_SCORING_CONTRACT_SHA256,
    load_scoring_contract,
)
from research_lab.validation_harness.alpha_discovery_v1.walk_forward import (
    fit_no_trade_threshold,
    folds_from_contract,
    ic_diagnostics,
    select_validation_top1,
    time_slice,
)
DATA_START_MS = int(
    datetime(2026, 2, 11, tzinfo=timezone.utc).timestamp() * 1000
)
FUNDING_CONSTRAINED_THRESHOLD = 0.10


def _code_hashes(package_dir: Path) -> dict[str, str]:
    return {
        path.name: sha256_file(path)
        for path in sorted(package_dir.glob("*.py"))
    }


def _bundle_sha256(hashes: dict[str, str]) -> str:
    return canonical_sha256(
        [{"path": path, "sha256": value} for path, value in sorted(hashes.items())]
    )


def _verify_round3_control(
    root: Path,
    output_dir: Path,
    contract: dict[str, Any],
) -> dict[str, Any]:
    control = contract["round4_remeasurement"]
    required_output = (root / control["required_output_dir"]).resolve()
    forbidden_output = (root / control["forbidden_output_dir"]).resolve()
    if output_dir != required_output:
        raise RuntimeError(
            f"Round-4 output path drift: expected={required_output} actual={output_dir}"
        )
    if output_dir == forbidden_output:
        raise RuntimeError("Round-4 cannot overwrite the sealed Round-3 output")
    if output_dir.exists():
        raise RuntimeError("Round-4 output already exists; one-off rerun refused")
    baseline = control["round3_baseline"]
    baseline_dir = (root / baseline["directory"]).resolve()
    for name, expected in baseline["files"].items():
        actual = sha256_file(baseline_dir / name)
        if actual != expected:
            raise RuntimeError(
                f"Round-3 baseline drift for {name}: expected={expected} actual={actual}"
            )
    return baseline


def _verify_paired_inputs(
    manifest: dict[str, Any],
    regime_thresholds: dict[str, Any],
    baseline: dict[str, Any],
) -> None:
    expected_manifest = baseline["dataset_manifest_payload_sha256"]
    actual_manifest = manifest["manifest_payload_sha256"]
    if actual_manifest != expected_manifest:
        raise RuntimeError(
            "Round-4 dataset differs from Round-3 paired control: "
            f"expected={expected_manifest} actual={actual_manifest}"
        )
    if manifest["file_count"] != baseline["dataset_file_count"]:
        raise RuntimeError("Round-4 dataset file-count drift")
    if manifest["total_bytes"] != baseline["dataset_total_bytes"]:
        raise RuntimeError("Round-4 dataset byte-count drift")
    for key, expected in baseline["regime_semantic_values"].items():
        actual = regime_thresholds[key]
        if actual != expected:
            raise RuntimeError(
                f"Round-4 regime semantic drift for {key}: "
                f"expected={expected} actual={actual}"
            )


def _utc_fields(timestamp_ms: int) -> tuple[str, str]:
    value = pd.Timestamp(timestamp_ms, unit="ms", tz="UTC")
    return value.strftime("%Y-%m-%d"), value.strftime("%G-W%V")


def _load_regimes(
    data_root: Path,
    bounds: ExplicitBounds,
    code_bundle_sha256: str,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    btc_4h = load_klines(data_root, "BTCUSDT", "4h", bounds).frame
    features = compute_regime_features(btc_4h)
    thresholds = fit_train_thresholds(
        features,
        code_bundle_sha256,
    )
    return apply_regime_labels(features, thresholds), thresholds


def _opportunity_id(
    family: str,
    timeframe: str,
    fold: str,
    symbol: str,
    side: str,
    decision_time: int,
) -> str:
    payload = (
        f"alpha_discovery_v1|{family}|{timeframe}|{fold}|"
        f"{symbol}|{side}|{decision_time}"
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def _panel_for_timeframe(
    *,
    data_root: Path,
    bounds: ExplicitBounds,
    symbols: list[str],
    timeframe: str,
    families: dict[str, Any],
    used_files: set[Path],
) -> tuple[pd.DataFrame, list[dict[str, Any]], dict[str, int]]:
    btc = load_klines(data_root, "BTCUSDT", timeframe, bounds).frame
    used_files.update(kline_paths(data_root, "BTCUSDT", timeframe))
    symbol_frames: dict[str, pd.DataFrame] = {}
    label_frames: list[pd.DataFrame] = []
    exclusions: list[dict[str, Any]] = []
    counters: Counter[str] = Counter()
    for index, symbol in enumerate(symbols, start=1):
        one_hour_loaded = load_klines(data_root, symbol, "1h", bounds)
        membership_start = first_membership_decision_time(one_hour_loaded.frame)
        used_files.update(kline_paths(data_root, symbol, "1h"))
        if membership_start is None:
            counters["membership_unavailable"] += 1
            continue
        bars_loaded = load_klines(data_root, symbol, timeframe, bounds)
        funding_loaded = load_funding(data_root, symbol, bounds)
        oi_loaded = load_open_interest(data_root, symbol, bounds)
        used_files.update(kline_paths(data_root, symbol, timeframe))
        used_files.update(funding_paths(data_root, symbol))
        used_files.update(oi_paths(data_root, symbol))
        counters["kline_duplicates"] += bars_loaded.duplicate_rows
        counters["funding_duplicates"] += funding_loaded.duplicate_rows
        counters["oi_duplicates"] += oi_loaded.duplicate_rows
        if bars_loaded.frame.empty:
            counters["timeframe_empty"] += 1
            continue
        features = build_symbol_features(
            symbol,
            timeframe,
            bars_loaded.frame,
            btc,
            oi_loaded.frame,
            funding_loaded.frame,
            membership_start,
        )
        labels, label_exclusions = build_forward_label_panel(
            symbol,
            timeframe,
            bars_loaded.frame,
            membership_start,
        )
        symbol_frames[symbol] = features
        label_frames.append(labels)
        exclusions.extend(label_exclusions)
        if index % 50 == 0:
            print(
                f"[{timeframe}] loaded {index}/{len(symbols)} symbols",
                flush=True,
            )
    panel, _, capacity_exclusions = build_cross_section_panel(symbol_frames)
    exclusions.extend(capacity_exclusions)
    if not label_frames:
        raise RuntimeError(f"{timeframe}: no forward labels")
    labels = pd.concat(label_frames, ignore_index=True)
    panel = panel.merge(
        labels,
        on=["symbol", "timeframe", "decision_time"],
        how="inner",
        validate="one_to_one",
    )
    panel = score_families(panel, families)
    counters["panel_rows"] = len(panel)
    counters["panel_symbols"] = panel["symbol"].nunique()
    return panel, exclusions, dict(counters)


def _cost_selected(
    *,
    selected: list[dict[str, Any]],
    family: str,
    timeframe: str,
    data_root: Path,
    bounds: ExplicitBounds,
    regimes: pd.DataFrame,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    costed: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    cache: dict[str, tuple[pd.DataFrame, pd.DataFrame]] = {}
    for row in selected:
        symbol = str(row["symbol"])
        if symbol not in cache:
            cache[symbol] = (
                load_funding(data_root, symbol, bounds).frame,
                load_klines(data_root, symbol, "1h", bounds).frame,
            )
        funding, one_hour = cache[symbol]
        decision_time = int(row["decision_time"])
        side = str(row["side"])
        replay = {
            "opportunity_id": _opportunity_id(
                family,
                timeframe,
                str(row["fold"]),
                symbol,
                side,
                decision_time,
            ),
            "strategy_id": "alpha_discovery_v1",
            "family": family,
            "fold": str(row["fold"]),
            "symbol": symbol,
            "side": side,
            "timeframe": timeframe,
            "decision_time": decision_time,
            "entry_time": int(row["entry_time"]),
            "exit_time": int(row["exit_time"]),
            "entry_ref_price": float(row["entry_ref_price"]),
            "exit_ref_price": float(row["exit_ref_price"]),
            "holding_bars": TIMEFRAMES[timeframe].holding_bars,
            "holding_ms": TIMEFRAMES[timeframe].holding_ms,
            "score": float(row[f"score__{family}"]),
            "forward_log_return_4": float(row["forward_log_return_4"]),
        }
        result, error = apply_cost_model(replay, funding, one_hour)
        if error is not None:
            exclusions.append(
                {
                    **error,
                    "family": family,
                    "fold": str(row["fold"]),
                    "no_replacement": True,
                }
            )
            continue
        assert result is not None
        utc_day, utc_week = _utc_fields(decision_time)
        result["market_regime"] = asof_regime(regimes, decision_time)
        result["utc_day"] = utc_day
        result["utc_week"] = utc_week
        result["hypothesis_key"] = f"{family}::{timeframe}"
        result["stamp"] = NOT_PROMOTION_ELIGIBLE
        costed.append(result)
    return costed, exclusions


def run(root: Path, output_dir: Path) -> dict[str, Any]:
    package_dir = root / "research_lab/validation_harness/alpha_discovery_v1"
    data_root = root / "data_lake/parquet/binance_um"
    contract = load_scoring_contract(root)
    round3_baseline = _verify_round3_control(root, output_dir, contract)
    cost_contract = verify_frozen_cost_contract(root)
    if cost_contract["sha256"] != contract["cost"]["contract_sha256"]:
        raise RuntimeError("CostModelV1 cross-contract hash drift")
    market_regime_hash = sha256_file(
        root / "docs/arch/contracts/MarketRegimeV1.yaml"
    )
    if market_regime_hash != contract["regime"]["contract_sha256"]:
        raise RuntimeError("MarketRegimeV1 hash drift")
    code_hashes = _code_hashes(package_dir)
    code_bundle_sha256 = _bundle_sha256(code_hashes)
    bounds = ExplicitBounds(DATA_START_MS, DISCOVERY_AS_OF_EXCLUSIVE_MS)
    symbols = list_symbols(data_root, tuple(TIMEFRAMES))
    used_files: set[Path] = set()
    regimes, regime_thresholds = _load_regimes(
        data_root,
        bounds,
        code_bundle_sha256,
    )
    used_files.update(kline_paths(data_root, "BTCUSDT", "4h"))
    folds = folds_from_contract(contract)
    pending: dict[str, dict[str, Any]] = {}
    all_costed: list[dict[str, Any]] = []
    exclusions_by_hypothesis: dict[str, Any] = {}
    panel_counters: dict[str, Any] = {}

    for timeframe in contract["timeframes"]:
        panel, panel_exclusions, counters = _panel_for_timeframe(
            data_root=data_root,
            bounds=bounds,
            symbols=symbols,
            timeframe=timeframe,
            families=contract["families"],
            used_files=used_files,
        )
        panel_counters[timeframe] = counters
        for family in contract["families"]:
            score_column = f"score__{family}"
            fold_ic_rows: list[pd.DataFrame] = []
            fold_means: dict[str, float | None] = {}
            selected_before_grid: list[dict[str, Any]] = []
            selected_on_grid: list[dict[str, Any]] = []
            thresholds: dict[str, Any] = {}
            for fold in folds:
                train = time_slice(
                    panel,
                    fold.train_start_ms,
                    fold.train_end_ms,
                )
                train = train[train["exit_time"] < fold.train_end_ms]
                threshold = fit_no_trade_threshold(
                    train,
                    score_column,
                    float(contract["selector"]["threshold_quantile"]),
                )
                thresholds[fold.name] = threshold
                validation = time_slice(
                    panel,
                    fold.validation_start_ms,
                    fold.validation_end_ms,
                )
                validation = validation[
                    validation["exit_time"] < fold.validation_end_ms
                ]
                ic_rows = spearman_rank_ic(
                    validation,
                    score_column,
                    "forward_log_return_4",
                )
                ic_rows["fold"] = fold.name
                fold_ic_rows.append(ic_rows)
                fold_means[fold.name] = (
                    float(ic_rows["rank_ic"].mean())
                    if not ic_rows.empty
                    else None
                )
                _, selected = select_validation_top1(
                    validation,
                    score_column,
                    float(threshold["threshold"]),
                )
                selected["fold"] = fold.name
                raw_rows = selected.to_dict(orient="records")
                selected_before_grid.extend(raw_rows)
                selected_on_grid.extend(
                    thin_to_independence_grid(raw_rows, timeframe)
                )
            combined_ic = (
                pd.concat(fold_ic_rows, ignore_index=True)
                if fold_ic_rows
                else pd.DataFrame()
            )
            ic = ic_diagnostics(
                combined_ic,
                int(contract["statistics"]["ic_hac"]["max_lag_bars"]),
            )
            hypothesis_key = f"{family}::{timeframe}"
            costed, cost_exclusions = _cost_selected(
                selected=selected_on_grid,
                family=family,
                timeframe=timeframe,
                data_root=data_root,
                bounds=bounds,
                regimes=regimes,
            )
            funding_excluded = [
                item
                for item in cost_exclusions
                if item["reason"]
                in {"funding_uncovered", "funding_cadence_unknown"}
            ]
            denominator = len(costed) + len(funding_excluded)
            funding_rate = (
                len(funding_excluded) / denominator if denominator else 1.0
            )
            funding_coverage = {
                "included": len(costed),
                "excluded_count": len(funding_excluded),
                "excluded_rate": funding_rate,
                "funding_coverage_constrained": (
                    funding_rate >= FUNDING_CONSTRAINED_THRESHOLD
                ),
                "constraint_threshold": FUNDING_CONSTRAINED_THRESHOLD,
                "excluded_by_reason": dict(
                    Counter(item["reason"] for item in funding_excluded)
                ),
                "excluded_by_symbol": dict(
                    Counter(str(item["symbol"]) for item in funding_excluded)
                ),
                "excluded_by_cadence": dict(
                    Counter(
                        str(item.get("cadence_hours"))
                        for item in funding_excluded
                    )
                ),
                "excluded_by_utc_day": dict(
                    Counter(
                        _utc_fields(int(item["entry_time"]))[0]
                        for item in funding_excluded
                    )
                ),
                "excluded_by_timeframe": dict(
                    Counter(
                        str(item["timeframe"])
                        for item in funding_excluded
                    )
                ),
                "no_replacement": True,
            }
            pending[hypothesis_key] = {
                "family": family,
                "timeframe": timeframe,
                "ic": ic,
                "p_value": (
                    float(ic["p_one_sided"])
                    if ic.get("p_one_sided") is not None
                    else 1.0
                ),
                "fold_ic_means": fold_means,
                "top1_records": costed,
                "raw_density": raw_candidate_density(selected_before_grid),
                "funding_coverage": funding_coverage,
                "thresholds": thresholds,
            }
            all_costed.extend(costed)
            exclusions_by_hypothesis[hypothesis_key] = {
                "panel": dict(Counter(item["reason"] for item in panel_exclusions)),
                "cost": dict(Counter(item["reason"] for item in cost_exclusions)),
                "cost_details": cost_exclusions,
            }
            print(
                f"[{hypothesis_key}] ic={ic.get('mean')} "
                f"grid={len(selected_on_grid)} costed={len(costed)}",
                flush=True,
            )

    expected_keys = {
        f"{family}::{timeframe}"
        for family in contract["families"]
        for timeframe in contract["timeframes"]
    }
    if set(pending) != expected_keys or len(pending) != 18:
        raise RuntimeError("BH family must contain exactly 18 hypotheses")
    q_values = benjamini_hochberg(
        {key: pending[key]["p_value"] for key in sorted(expected_keys)}
    )
    hypotheses = []
    for key in sorted(expected_keys):
        item = pending[key]
        evaluated = evaluate_hypothesis(
            family=item["family"],
            timeframe=item["timeframe"],
            ic=item["ic"],
            q_value=q_values[key],
            fold_ic_means=item["fold_ic_means"],
            top1_records=item["top1_records"],
            raw_density=item["raw_density"],
            funding_coverage=item["funding_coverage"],
        )
        evaluated["train_frozen_thresholds"] = item["thresholds"]
        hypotheses.append(evaluated)

    manifest = build_manifest(root, data_root, bounds, used_files)
    _verify_paired_inputs(manifest, regime_thresholds, round3_baseline)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "dataset_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "market_regime_thresholds.json").write_text(
        json.dumps(
            regime_thresholds,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    report = build_signed_scorecard(
        scoring_contract_sha256=STAGE1_SCORING_CONTRACT_SHA256,
        dataset_manifest_sha256=manifest["manifest_payload_sha256"],
        regime_thresholds_sha256=regime_thresholds[
            "threshold_payload_sha256"
        ],
        code_hashes=code_hashes,
        hypotheses=hypotheses,
        exclusions={
            "panel_counters": panel_counters,
            "by_hypothesis": exclusions_by_hypothesis,
        },
    )
    signature = write_scorecard(output_dir, report, all_costed)
    print(
        json.dumps(
            {
                "overall_verdict": report["overall_verdict"],
                "passing_hypotheses": report["passing_hypotheses"],
                "report_sha256": signature["report_file_sha256"],
                "recalculation_sha256": signature[
                    "recalculation_file_sha256"
                ],
            },
            sort_keys=True,
        ),
        flush=True,
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("/srv/ai-server/trading"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(
            "/srv/ai-server/trading/research_lab/validation_harness/"
            "alpha_discovery_v1/outputs/stage1"
        ),
    )
    args = parser.parse_args()
    run(args.root.resolve(), args.output_dir.resolve())


if __name__ == "__main__":
    main()
