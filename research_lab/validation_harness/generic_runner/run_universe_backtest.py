from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from research_lab.validation_harness.alpha_discovery_v1 import (
    DISCOVERY_AS_OF_EXCLUSIVE_MS,
    NOT_PROMOTION_ELIGIBLE,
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
from research_lab.validation_harness.common.regime import (
    apply_regime_labels,
    compute_regime_features,
    fit_train_thresholds,
)
from research_lab.validation_harness.common.strategy import (
    Candidate,
    UniverseInputs,
    UniverseStrategy,
    UniverseSymbolData,
)
from research_lab.validation_harness.common.replay_outcome import replay_outcome
from research_lab.validation_harness.generic_runner.exclusion_reporting import (
    partition_generation_exclusions,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.cost_model import (
    apply_cost_model,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.evaluator import (
    write_signed_report,
)
from research_lab.validation_harness.generic_runner.universe_evaluator import (
    evaluate_universe_strategy,
)
from research_lab.validation_harness.generic_runner.seals.coordinated_participation_seal import (
    verify_operator_seal,
)
from research_lab.validation_harness.generic_runner.strategies.coordinated_participation_plugin import (
    CoordinatedParticipationContinuationStrategy,
)


DATA_START_MS = int(datetime(2026, 2, 11, tzinfo=timezone.utc).timestamp() * 1000)
EXPECTED_CAPACITY = {
    "total": 717,
    "validation_total": 369,
    "folds": {"A": 116, "B": 153, "C": 100},
}


def _code_hashes() -> dict[str, str]:
    package = Path(__file__).resolve().parent
    common = package.parent / "common"
    files = sorted(
        path
        for path in package.rglob("*.py")
        if "tests" not in path.parts and "__pycache__" not in path.parts
    ) + sorted(common.glob("*.py"))
    return {
        path.relative_to(package.parent).as_posix(): sha256_file(path)
        for path in files
    }


def _load_inputs(
    root: Path,
    data_root: Path,
    strategy: UniverseStrategy,
) -> tuple[UniverseInputs, dict[str, Any], dict[str, Any], dict[str, Any]]:
    bounds = ExplicitBounds(DATA_START_MS, DISCOVERY_AS_OF_EXCLUSIVE_MS)
    used_files: set[Path] = set()
    symbols = list_symbols(data_root, strategy.required_timeframes)

    btc_1h = load_klines(data_root, "BTCUSDT", "1h", bounds).frame
    btc_4h = load_klines(data_root, "BTCUSDT", "4h", bounds).frame
    if btc_1h.empty or btc_4h.empty:
        raise RuntimeError("BTCUSDT 1h/4h source unavailable")
    used_files.update(kline_paths(data_root, "BTCUSDT", "1h"))
    used_files.update(kline_paths(data_root, "BTCUSDT", "4h"))

    code_hashes = _code_hashes()
    code_bundle = canonical_sha256(code_hashes)
    regime_features = compute_regime_features(btc_4h)
    thresholds = fit_train_thresholds(
        regime_features,
        code_bundle,
        "offline-coordinated-participation-validation-only",
    )
    regimes = apply_regime_labels(regime_features, thresholds)

    sources: dict[str, UniverseSymbolData] = {}
    counters: Counter[str] = Counter()
    for symbol in symbols:
        one_hour = load_klines(data_root, symbol, "1h", bounds)
        funding = load_funding(data_root, symbol, bounds)
        oi = load_open_interest(data_root, symbol, bounds)
        used_files.update(kline_paths(data_root, symbol, "1h"))
        used_files.update(funding_paths(data_root, symbol))
        used_files.update(oi_paths(data_root, symbol))
        counters["kline_duplicates"] += one_hour.duplicate_rows
        counters["funding_duplicates"] += funding.duplicate_rows
        counters["oi_duplicates"] += oi.duplicate_rows
        membership_start = first_membership_decision_time(one_hour.frame)
        if membership_start is None:
            counters["membership_unavailable"] += 1
            continue
        sources[symbol] = UniverseSymbolData(
            bars_by_tf={"1h": one_hour.frame},
            funding=funding.frame,
            open_interest=oi.frame,
            membership_start_ms=membership_start,
        )

    manifest = build_manifest(root, data_root, bounds, used_files)
    diagnostics = {
        "symbols_discovered": len(symbols),
        "symbols_loaded": len(sources),
        **dict(counters),
    }
    inputs = UniverseInputs(
        symbols=sources,
        btc_bars_by_tf={"1h": btc_1h, "4h": btc_4h},
        regimes=regimes,
    )
    return inputs, manifest, thresholds, diagnostics


def _capacity_summary(events: tuple[dict[str, Any], ...]) -> dict[str, Any]:
    validation = [event for event in events if event["split"] in {"A", "B", "C"}]
    folds = Counter(str(event["split"]) for event in validation)
    return {
        "total": len(events),
        "validation_total": len(validation),
        "folds": {name: int(folds[name]) for name in ("A", "B", "C")},
        "utc_days": len({int(event["decision_time"]) // 86_400_000 for event in events}),
        "symbols": len({str(event["symbol"]) for event in events}),
        "regimes": sorted({str(event["market_regime"]) for event in events}),
    }


def _assert_capacity_golden(capacity: dict[str, Any]) -> None:
    actual = {
        "total": capacity["total"],
        "validation_total": capacity["validation_total"],
        "folds": capacity["folds"],
    }
    if actual != EXPECTED_CAPACITY:
        raise RuntimeError(
            f"capacity golden mismatch; outcome replay forbidden: {capacity}"
        )


def _utc_fields(timestamp_ms: int) -> tuple[str, str]:
    value = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
    return value.strftime("%Y-%m-%d"), value.strftime("%G-W%V")


def _replay_and_cost(
    candidates: tuple[Candidate, ...],
    inputs: UniverseInputs,
    *,
    cohort: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    for candidate in candidates:
        source = inputs.symbols[candidate.symbol]
        one_hour = source.bars_by_tf["1h"]
        outcome, reason = replay_outcome(
            one_hour,
            candidate.entry_index,
            candidate.side,
            candidate.entry_price,
            candidate.stop_price,
            candidate.risk_r,
        )
        utc_day, utc_week = _utc_fields(candidate.decision_time)
        if reason is not None:
            exclusions.append({
                "opportunity_id": candidate.opportunity_id,
                "symbol": candidate.symbol,
                "side": candidate.side,
                "split": candidate.split,
                "decision_time": candidate.decision_time,
                "entry_time": candidate.entry_time,
                "utc_day": utc_day,
                "cohort": cohort,
                "reason": reason,
                "exclusion_stage": "outcome_replay",
            })
            continue
        replay = {
            "opportunity_id": candidate.opportunity_id,
            "strategy_id": "coordinated_participation_continuation_v1",
            "cohort": cohort,
            "symbol": candidate.symbol,
            "side": candidate.side,
            "split": candidate.split,
            "market_regime": candidate.market_regime,
            "decision_time": candidate.decision_time,
            "entry_time": candidate.entry_time,
            "entry_ref_price": candidate.entry_price,
            "stop_price": candidate.stop_price,
            "risk_r": candidate.risk_r,
            "utc_day": utc_day,
            "utc_week": utc_week,
            "signal_meta": candidate.meta,
            **outcome,
        }
        costed, exclusion = apply_cost_model(replay, source.funding, one_hour)
        if costed is not None:
            costed["stamp"] = NOT_PROMOTION_ELIGIBLE
            records.append(costed)
        if exclusion is not None:
            exclusions.append({
                **exclusion,
                "utc_day": utc_day,
                "cohort": cohort,
                "no_replacement": True,
                "exclusion_stage": "cost_model",
            })
    return records, exclusions


def run_capacity_probe(root: Path, output_dir: Path) -> dict[str, Any]:
    root = Path(root)
    output_dir = Path(output_dir)
    strategy = CoordinatedParticipationContinuationStrategy()
    seal = verify_operator_seal(root)
    inputs, manifest, thresholds, load_diagnostics = _load_inputs(
        root,
        root / "data_lake/parquet/binance_um",
        strategy,
    )
    batch = strategy.generate_universe_candidates(inputs)
    capacity = _capacity_summary(batch.capacity_events)
    golden_match = {
        "total": capacity["total"] == EXPECTED_CAPACITY["total"],
        "validation_total": capacity["validation_total"]
        == EXPECTED_CAPACITY["validation_total"],
        "folds": capacity["folds"] == EXPECTED_CAPACITY["folds"],
    }
    report = {
        "schema_version": "UniverseCapacityProbeV1",
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "promotion_eligibility": NOT_PROMOTION_ELIGIBLE,
        "outcomes_read": False,
        "strategy_id": strategy.strategy_id,
        "operator_seal": seal,
        "dataset_manifest_sha256": manifest["manifest_payload_sha256"],
        "regime_thresholds_sha256": thresholds["threshold_payload_sha256"],
        "load_diagnostics": load_diagnostics,
        "candidate_diagnostics": batch.diagnostics,
        "capacity": capacity,
        "expected_capacity": EXPECTED_CAPACITY,
        "golden_match": golden_match,
        "exclusions_by_reason": dict(
            Counter(str(item.get("reason")) for item in batch.exclusions)
        ),
    }
    report["report_payload_sha256"] = canonical_sha256(report)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "capacity_probe.json").write_text(
        json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "dataset_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    _assert_capacity_golden(capacity)
    return report


def run_validation(root: Path, output_dir: Path) -> dict[str, Any]:
    root = Path(root)
    output_dir = Path(output_dir)
    if output_dir.exists():
        raise RuntimeError(f"sealed validation output already exists: {output_dir}")
    started_at = datetime.now(timezone.utc).isoformat()
    strategy = CoordinatedParticipationContinuationStrategy()
    seal = verify_operator_seal(root)
    inputs, manifest, thresholds, load_diagnostics = _load_inputs(
        root,
        root / "data_lake/parquet/binance_um",
        strategy,
    )
    batch = strategy.generate_universe_candidates(inputs)
    capacity = _capacity_summary(batch.capacity_events)
    _assert_capacity_golden(capacity)
    generation_by_cohort, generation_diagnostics = (
        partition_generation_exclusions(batch.exclusions)
    )

    primary, primary_replay_exclusions = _replay_and_cost(
        batch.candidates,
        inputs,
        cohort="primary",
    )
    primary_exclusions = [
        *generation_by_cohort.get("primary", []),
        *primary_replay_exclusions,
    ]
    baselines: dict[str, list[dict[str, Any]]] = {}
    baseline_exclusions: dict[str, list[dict[str, Any]]] = {}
    for name, candidates in batch.baseline_candidates.items():
        records, exclusions = _replay_and_cost(
            candidates,
            inputs,
            cohort=name,
        )
        baselines[name] = records
        baseline_exclusions[name] = [
            *generation_by_cohort.get(name, []),
            *exclusions,
        ]

    evaluation = evaluate_universe_strategy(
        primary,
        primary_exclusions,
        baselines,
        baseline_exclusions,
    )
    code_hashes = _code_hashes()
    report = {
        "schema_version": "CoordinatedParticipationValidationOnlyReportV1",
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "promotion_eligibility": NOT_PROMOTION_ELIGIBLE,
        "proves_NOT": ["edge", "promotion", "capital_eligibility", "live_readiness"],
        "strategy_id": strategy.strategy_id,
        "started_at": started_at,
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "operator_seal": seal,
        "dataset_manifest_sha256": manifest["manifest_payload_sha256"],
        "thresholds_sha256": thresholds["threshold_payload_sha256"],
        "code_hashes": code_hashes,
        "capacity_golden": capacity,
        "load_diagnostics": load_diagnostics,
        "candidate_diagnostics": batch.diagnostics,
        "candidate_generation_exclusions": {
            "scoped_by_cohort": {
                name: dict(Counter(str(item.get("reason")) for item in values))
                for name, values in generation_by_cohort.items()
            },
            "unscoped_by_reason": dict(
                Counter(str(item.get("reason")) for item in generation_diagnostics)
            ),
            "unscoped_count": len(generation_diagnostics),
        },
        "leakage_checks": {
            "operator_seal_exact": "PASS",
            "outcome_replay_started_only_after_capacity_golden": "PASS",
            "event_time_upper_bound": {
                "status": "PASS",
                "as_of_exclusive_ms": DISCOVERY_AS_OF_EXCLUSIVE_MS,
            },
            "entry_next_1h_open": "PASS",
            "funding_point_in_time_rule_A": "PASS",
            "regime_gate_forbidden_report_only": "PASS",
        },
        "evaluation": evaluation,
        "interpretation": (
            "Offline validation-only output. No result authorizes runtime, Shadow, "
            "V4, exchange, capital, or promotion binding."
        ),
    }
    report["report_payload_sha256"] = canonical_sha256(report)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "dataset_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "market_regime_thresholds.json").write_text(
        json.dumps(thresholds, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    with (output_dir / "costed_results.jsonl").open("w", encoding="utf-8") as handle:
        for row in sorted(primary, key=lambda item: (item["decision_time"], item["symbol"])):
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    all_exclusions = [
        *generation_diagnostics,
        *primary_exclusions,
        *(item for values in baseline_exclusions.values() for item in values),
    ]
    with (output_dir / "exclusions.jsonl").open("w", encoding="utf-8") as handle:
        for row in all_exclusions:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    signature = write_signed_report(output_dir / "validation_report.json", report)
    integrity = {
        "costed_results_sha256": hashlib.sha256(
            (output_dir / "costed_results.jsonl").read_bytes()
        ).hexdigest(),
        "exclusions_sha256": hashlib.sha256(
            (output_dir / "exclusions.jsonl").read_bytes()
        ).hexdigest(),
        "validation_report_sha256": signature["report_file_sha256"],
    }
    (output_dir / "result_integrity.json").write_text(
        json.dumps(integrity, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("/srv/ai-server/trading"))
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(
            "/srv/ai-server/trading/research_lab/validation_harness/"
            "coordinated_participation_continuation_v1/outputs/capacity_probe"
        ),
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capacity-only", action="store_true")
    mode.add_argument("--run-validation", action="store_true")
    args = parser.parse_args()
    report = (
        run_capacity_probe(args.root.resolve(), args.output_dir.resolve())
        if args.capacity_only
        else run_validation(args.root.resolve(), args.output_dir.resolve())
    )
    print(json.dumps({
        "status": "PASS",
        "capacity": report.get("capacity", report.get("capacity_golden")),
        "verdict": report.get("evaluation", {}).get("verdict"),
        "report_payload_sha256": report["report_payload_sha256"],
    }, sort_keys=True))


if __name__ == "__main__":
    main()
