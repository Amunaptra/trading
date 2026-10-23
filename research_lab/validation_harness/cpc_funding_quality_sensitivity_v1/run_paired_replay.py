"""Historical paired sensitivity runner; never writes into sealed V1 output."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from research_lab.validation_harness.alpha_discovery_v1.feature_panel import (
    build_cross_section_panel,
    build_symbol_features,
)
from .paired_panel import annotate_symbol_frame_with_funding_quality, select_paired_panel


STAMP = "RETROSPECTIVE_SENSITIVITY_ONLY"
SCHEMA_VERSION = "CPCFundingQualityPairedReplayV1"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify_experiment_seal(root: Path) -> dict[str, Any]:
    seal_path = root / (
        "docs/arch/experiments/cpc_funding_quality_sensitivity_v1/"
        "OperatorExperimentSealV1.json"
    )
    seal = json.loads(seal_path.read_text(encoding="utf-8"))
    if seal.get("authority") != "RESEARCH_ONLY" or seal.get("runtime_authority") != "NONE":
        raise RuntimeError("experiment seal authority mismatch")
    for relative, expected in seal.get("sealed_files_sha256", {}).items():
        actual = _sha256(root / relative)
        if actual != expected:
            raise RuntimeError(f"experiment seal hash mismatch: {relative}")
    return seal


def _verify_snapshot_seal(
    root: Path, manifest: dict[str, Any], capacity: dict[str, Any]
) -> dict[str, Any]:
    path = root / (
        "docs/arch/experiments/cpc_funding_quality_sensitivity_v1/"
        "DatasetSnapshotSealV1.json"
    )
    seal = json.loads(path.read_text(encoding="utf-8"))
    if manifest["manifest_payload_sha256"] != seal["dataset_manifest_sha256"]:
        raise RuntimeError("experiment dataset manifest mismatch; outcome replay forbidden")
    expected = seal["baseline_capacity_before_outcome"]
    actual = {
        "total": capacity["total"],
        "validation_total": capacity["validation_total"],
        "folds": capacity["folds"],
        "utc_days": capacity["utc_days"],
        "symbols": capacity["symbols"],
        "regimes": capacity["regimes"],
    }
    if actual != expected:
        raise RuntimeError(
            f"experiment snapshot capacity mismatch; outcome replay forbidden: {actual}"
        )
    return seal


def _daily_net(records: list[dict[str, Any]]) -> dict[str, float]:
    result: dict[str, float] = {}
    for row in records:
        day = str(row["utc_day"])
        result[day] = result.get(day, 0.0) + float(row["cost"]["net_usdt"])
    return result


def _paired_daily_delta(
    baseline: list[dict[str, Any]], treatment: list[dict[str, Any]], *, seed: int = 20260920
) -> dict[str, Any]:
    baseline_by_day = _daily_net(baseline)
    treatment_by_day = _daily_net(treatment)
    days = sorted(set(baseline_by_day) | set(treatment_by_day))
    deltas = [treatment_by_day.get(day, 0.0) - baseline_by_day.get(day, 0.0) for day in days]
    if not deltas:
        return {"utc_days": 0, "mean_daily_delta": None, "sum_delta": 0.0,
                "bootstrap_95ci": {"low_95": None, "high_95": None}, "seed": seed}
    rng = random.Random(seed)
    means = []
    for _ in range(10_000):
        sample = [deltas[rng.randrange(len(deltas))] for _ in deltas]
        means.append(sum(sample) / len(sample))
    means.sort()
    return {
        "utc_days": len(days),
        "mean_daily_delta": sum(deltas) / len(deltas),
        "sum_delta": sum(deltas),
        "bootstrap_95ci": {
            "low_95": means[int(0.025 * len(means))],
            "high_95": means[int(0.975 * len(means)) - 1],
        },
        "seed": seed,
        "resamples": len(means),
        "unit": "UTC_day_total_normalized_net_usdt_treatment_minus_baseline",
    }


def _assert_safe_output(root: Path, output_dir: Path) -> None:
    root = root.resolve()
    output_dir = output_dir.resolve()
    if output_dir.exists():
        raise RuntimeError(f"paired replay output already exists: {output_dir}")
    allowed = (
        root
        / "research_lab/validation_harness/cpc_funding_quality_sensitivity_v1/outputs"
    ).resolve()
    if output_dir == allowed or allowed not in output_dir.parents:
        raise RuntimeError(f"output must be a new child of experiment outputs: {allowed}")
    sealed = (
        root
        / "research_lab/validation_harness/coordinated_participation_continuation_v1/outputs"
    ).resolve()
    if output_dir == sealed or sealed in output_dir.parents:
        raise RuntimeError("writing to sealed V1 output namespace is forbidden")


def _materialize_panel(inputs: Any) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    btc_1h = inputs.btc_bars_by_tf["1h"]
    frames: dict[str, pd.DataFrame] = {}
    for symbol, source in inputs.symbols.items():
        frame = build_symbol_features(
            symbol,
            "1h",
            source.bars_by_tf["1h"],
            btc_1h,
            source.open_interest,
            source.funding,
            source.membership_start_ms,
        )
        frames[symbol] = annotate_symbol_frame_with_funding_quality(frame, source.funding)
    panel, _, capacity_exclusions = build_cross_section_panel(frames)
    return panel, capacity_exclusions


def _capacity_events(
    rows: pd.DataFrame,
    inputs: Any,
    split_for_time: Any,
    asof_regime: Any,
) -> tuple[dict[str, Any], ...]:
    return tuple({
        "symbol": str(row["symbol"]),
        "side": "long" if float(row["side_sign"]) > 0.0 else "short",
        "decision_time": int(row["decision_time"]),
        "split": split_for_time(int(row["decision_time"])),
        "market_regime": asof_regime(inputs.regimes, int(row["decision_time"])),
        "selector_score": float(row["selector_score"]),
    } for _, row in rows.iterrows())


def _enrich_candidates(candidates: list[Any], rows: pd.DataFrame) -> tuple[Any, ...]:
    evidence = {
        (int(row["decision_time"]), str(row["symbol"])): row
        for _, row in rows.iterrows()
    }
    enriched: list[Any] = []
    for candidate in candidates:
        row = evidence[(candidate.decision_time, candidate.symbol)]
        meta = dict(candidate.meta)
        meta.update({
            "funding_quality": str(row["funding_quality"]),
            "raw_funding_z30": (
                float(row["funding_z30"]) if pd.notna(row["funding_z30"]) else None
            ),
            "decision_funding_signal": (
                float(row["funding_decision_signal"])
                if pd.notna(row["funding_decision_signal"])
                else None
            ),
            "absolute_funding_rate": (
                float(row["funding_absolute_rate"])
                if pd.notna(row["funding_absolute_rate"])
                else None
            ),
            "absolute_funding_authority": "TELEMETRY_ONLY",
        })
        enriched.append(replace(candidate, meta=meta))
    return tuple(enriched)


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def run_paired_replay(root: Path, data_root: Path, output_dir: Path) -> dict[str, Any]:
    root, data_root, output_dir = Path(root), Path(data_root), Path(output_dir)
    _assert_safe_output(root, output_dir)

    # Reuse the frozen loader, seal verifier, outcome replay and cost model.
    # Imports stay local so pure selection/unit tests need no historical IO stack.
    from research_lab.validation_harness.generic_runner.run_universe_backtest import (
        _capacity_summary,
        _load_inputs,
        _replay_and_cost,
    )
    from research_lab.validation_harness.generic_runner.seals.coordinated_participation_seal import (
        verify_operator_seal,
    )
    from research_lab.validation_harness.generic_runner.strategies.coordinated_participation_plugin import (
        CoordinatedParticipationContinuationStrategy,
        _rows_to_candidates,
        split_for_time,
    )
    from research_lab.validation_harness.common.regime import asof_regime
    from research_lab.validation_harness.generic_runner.universe_evaluator import (
        evaluate_universe_strategy,
    )
    from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import canonical_sha256

    started_at = datetime.now(timezone.utc).isoformat()
    seal = verify_operator_seal(root)
    experiment_seal = _verify_experiment_seal(root)
    strategy = CoordinatedParticipationContinuationStrategy()
    inputs, manifest, thresholds, load_diagnostics = _load_inputs(root, data_root, strategy)
    panel, capacity_exclusions = _materialize_panel(inputs)
    paired = select_paired_panel(panel)

    baseline_capacity = _capacity_summary(
        _capacity_events(paired["baseline_selected"], inputs, split_for_time, asof_regime)
    )
    snapshot_seal = _verify_snapshot_seal(root, manifest, baseline_capacity)
    treatment_capacity = _capacity_summary(
        _capacity_events(paired["treatment_selected"], inputs, split_for_time, asof_regime)
    )

    baseline_raw, baseline_conversion = _rows_to_candidates(
        paired["baseline_selected"], inputs, namespace="primary"
    )
    treatment_raw, treatment_conversion = _rows_to_candidates(
        paired["treatment_selected"], inputs, namespace="funding_quality_treatment_v1"
    )
    baseline_candidates = _enrich_candidates(baseline_raw, paired["baseline_selected"])
    treatment_candidates = _enrich_candidates(treatment_raw, paired["treatment_selected"])
    baseline_records, baseline_replay_exclusions = _replay_and_cost(
        baseline_candidates, inputs, cohort="primary"
    )
    treatment_records, treatment_replay_exclusions = _replay_and_cost(
        treatment_candidates, inputs, cohort="funding_quality_treatment_v1"
    )
    baseline_exclusions = [*capacity_exclusions, *paired["baseline_exclusions"],
                           *baseline_conversion, *baseline_replay_exclusions]
    treatment_exclusions = [*capacity_exclusions, *paired["treatment_exclusions"],
                            *treatment_conversion, *treatment_replay_exclusions]
    baseline_evaluation = evaluate_universe_strategy(
        baseline_records, baseline_exclusions, {}, {}
    )
    treatment_evaluation = evaluate_universe_strategy(
        treatment_records, treatment_exclusions, {}, {}
    )

    report = {
        "schema_version": SCHEMA_VERSION,
        "stamp": STAMP,
        "promotion_eligibility": "NOT_PROMOTION_ELIGIBLE",
        "runtime_authority": "NONE",
        "proves_NOT": ["edge", "promotion", "capital_eligibility", "live_readiness"],
        "started_at": started_at,
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "operator_v1_seal": seal,
        "operator_experiment_seal": experiment_seal,
        "dataset_snapshot_seal": snapshot_seal,
        "dataset_manifest_sha256": manifest["manifest_payload_sha256"],
        "regime_thresholds_sha256": thresholds["threshold_payload_sha256"],
        "load_diagnostics": load_diagnostics,
        "baseline_capacity": baseline_capacity,
        "baseline_expected_capacity": snapshot_seal["baseline_capacity_before_outcome"],
        "treatment_capacity": treatment_capacity,
        "quality_counts": dict(Counter(str(value) for value in panel["funding_quality"])),
        "lineage": paired["lineage"],
        "baseline_evaluation": baseline_evaluation,
        "treatment_evaluation": treatment_evaluation,
        "paired_daily_delta": _paired_daily_delta(
            baseline_records, treatment_records
        ),
        "baseline_semantics": (
            "Exact frozen V1 selector on the separately sealed current dataset snapshot; "
            "not a reproduction of the older 608e15 dataset snapshot."
        ),
        "absolute_funding_authority": "TELEMETRY_ONLY",
        "interpretation": (
            "Retrospective paired sensitivity only; this output cannot alter the "
            "sealed V1 verdict or authorize runtime, Demo execution, or capital."
        ),
    }
    report["report_payload_sha256"] = canonical_sha256(report)

    output_dir.mkdir(parents=True, exist_ok=False)
    (output_dir / "dataset_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "paired_report.json").write_text(
        json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    _write_jsonl(output_dir / "baseline_costed_results.jsonl", baseline_records)
    _write_jsonl(output_dir / "treatment_costed_results.jsonl", treatment_records)
    _write_jsonl(output_dir / "baseline_exclusions.jsonl", baseline_exclusions)
    _write_jsonl(output_dir / "treatment_exclusions.jsonl", treatment_exclusions)
    integrity = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(output_dir.iterdir())
        if path.is_file()
    }
    (output_dir / "result_integrity.json").write_text(
        json.dumps(integrity, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    report = run_paired_replay(args.root, args.data_root, args.output_dir)
    print(json.dumps({
        "status": "PASS",
        "stamp": report["stamp"],
        "lineage_counts": report["lineage"]["counts"],
        "report_payload_sha256": report["report_payload_sha256"],
    }, sort_keys=True))


if __name__ == "__main__":
    main()
