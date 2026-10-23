"""One-shot Validation runner for the frozen B5 conditional LONG RSR champion."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from research_lab.alpha_program_v1.feature_engine import build_causal_features
from research_lab.alpha_program_v1.historical_dataset import load_monthly_1h, load_monthly_funding

from .partitions import partition_plan
from .run_long_rsr_context_atlas_v1 import _attach_context
from .run_long_rsr_discovery_surface_v1 import Trial, build_cost_views_indexed, replay_trial
from .spec_b1 import CORE_10_SYMBOLS
from .spec_b5 import build_spec

FROZEN_TRIAL = Trial(3.5, 20.0, 1.0, 24)


def verify_spec(path: Path) -> dict[str, Any]:
    sealed = json.loads(path.read_text(encoding="utf-8"))
    claimed = sealed.pop("spec_payload_sha256")
    actual = hashlib.sha256(json.dumps(sealed, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    sealed["spec_payload_sha256"] = claimed
    if actual != claimed or sealed != build_spec():
        raise RuntimeError("B5 spec seal mismatch")
    return sealed


def _load(root: Path, symbol: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    validation = partition_plan()["validation"]
    validation_start = pd.Timestamp(validation["start_inclusive"])
    warmup_start = (validation_start - timedelta(days=10)).isoformat()
    bars = load_monthly_1h(
        root,
        symbol,
        start_inclusive=warmup_start,
        end_exclusive=validation["end_exclusive"],
    )
    funding = load_monthly_funding(
        root,
        symbol,
        start_inclusive=validation["start_inclusive"],
        end_exclusive=validation["end_exclusive"],
    )
    return build_causal_features(bars, "1h"), funding


def _eligible_context(campaign: dict[str, Any]) -> bool:
    context = campaign["contexts"]
    return (
        context["pre_trend_score"] == "[0,0.75)"
        or context["decision_momentum_decay"] == "[2,inf)"
    )


def _evidence_grade(campaigns: int, observed_months: int) -> str:
    if campaigns >= 80 and observed_months >= 6:
        return "MODERATE"
    return "LOW"


def _validation_summary(campaigns: list[dict[str, Any]]) -> dict[str, Any]:
    validation = partition_plan()["validation"]
    edges = pd.date_range(
        pd.Timestamp(validation["start_inclusive"]),
        pd.Timestamp(validation["end_exclusive"]),
        periods=4,
    )

    def summarize(selected: list[dict[str, Any]]) -> dict[str, Any]:
        base = [float(c["cost_views"]["cost_model_v2_base"]["net_bps"]) for c in selected]
        stress = [float(c["cost_views"]["cost_model_v2_stress"]["net_bps"]) for c in selected]
        return {
            "campaigns": len(selected),
            "mean_base_net_bps": float(np.mean(base)) if base else None,
            "mean_stress_net_bps": float(np.mean(stress)) if stress else None,
            "hit_rate_base": float(np.mean(np.asarray(base) > 0)) if base else None,
        }

    folds = []
    for index in range(3):
        left = int(edges[index].timestamp() * 1000)
        right = int(edges[index + 1].timestamp() * 1000)
        folds.append(
            {
                "fold": index + 1,
                **summarize([c for c in campaigns if left <= int(c["entry_time"]) < right]),
            }
        )
    by_symbol = {
        symbol: summarize([c for c in campaigns if c["symbol"] == symbol])
        for symbol in CORE_10_SYMBOLS
    }
    months = sorted({pd.Timestamp(c["entry_time"], unit="ms", tz="UTC").strftime("%Y-%m") for c in campaigns})
    by_month = {
        month: summarize(
            [c for c in campaigns if pd.Timestamp(c["entry_time"], unit="ms", tz="UTC").strftime("%Y-%m") == month]
        )
        for month in months
    }
    result = summarize(campaigns)
    result.update(
        {
            "folds": folds,
            "positive_folds": sum(1 for row in folds if (row["mean_base_net_bps"] or 0.0) > 0),
            "symbols": by_symbol,
            "months": by_month,
            "positive_months": sum(1 for row in by_month.values() if (row["mean_base_net_bps"] or 0.0) > 0),
            "observed_months": len(by_month),
        }
    )
    return result


def build_report(root: Path, spec: dict[str, Any]) -> dict[str, Any]:
    data = {symbol: _load(root, symbol) for symbol in CORE_10_SYMBOLS}
    btc = data["BTCUSDT"][0]
    validation = partition_plan()["validation"]
    start_ms = int(pd.Timestamp(validation["start_inclusive"]).timestamp() * 1000)
    end_ms = int(pd.Timestamp(validation["end_exclusive"]).timestamp() * 1000)
    campaigns: list[dict[str, Any]] = []
    for symbol, (bars, funding) in data.items():
        current = replay_trial(
            symbol,
            bars,
            FROZEN_TRIAL,
            decision_start_time_ms=start_ms,
            decision_end_time_ms=end_ms,
        )
        for campaign in current:
            campaign["cost_views"] = build_cost_views_indexed(campaign, funding, bars)
            _attach_context(campaign, bars, btc)
        campaigns.extend(c for c in current if _eligible_context(c))
    metrics = _validation_summary(campaigns)
    gross = np.asarray([float(c["gross_bps"]) for c in campaigns], dtype=float)
    mean_gross = float(gross.mean()) if len(gross) else None
    base = metrics["mean_base_net_bps"]
    stress = metrics["mean_stress_net_bps"]
    if mean_gross is None:
        outcome = "NO_VALIDATION_EVENTS"
    elif mean_gross <= 0:
        outcome = "NEGATIVE_OOS"
    elif base is not None and stress is not None and base > 0 and stress > 0:
        outcome = "POSITIVE_OOS"
    else:
        outcome = "MIXED_OOS"
    report: dict[str, Any] = {
        "schema_version": "ConditionalLongRsrB5ValidationReportV1",
        "status": outcome,
        "evidence_grade": _evidence_grade(len(campaigns), metrics["observed_months"]),
        "runtime_authority": "NONE",
        "spec_payload_sha256": spec["spec_payload_sha256"],
        "scope": {
            "partition": partition_plan()["validation"],
            "validation_read": True,
            "validation_read_count": 1,
            "holdout_read": False,
            "symbols": list(CORE_10_SYMBOLS),
        },
        "mean_gross_bps": mean_gross,
        "metrics": metrics,
        "interpretation": {
            "positive_is_not_live_authority": True,
            "low_sample_is_uncertainty_not_mechanism_failure": True,
            "no_validation_retuning": True,
        },
    }
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    report["report_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run one-shot B5 Validation")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = verify_spec(args.spec)
    if args.output.exists():
        raise RuntimeError(f"one-shot Validation output already exists: {args.output}")
    report = build_report(args.root, spec)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "status": report["status"], "evidence_grade": report["evidence_grade"], "campaigns": report["metrics"]["campaigns"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
