"""Development-only B2 report runner. Fails closed on Validation/Holdout.

This does not select, tune or exclude anything based on what it observes: it
replays the frozen spec, sealed before this script ever ran, and reports
whatever comes out. Data access is delegated entirely to
``dataset.load_symbol_development_bars`` / ``load_symbol_development_funding``
(unmodified, shared with B1), which only ever resolve the Development window
from ``partitions.partition_plan()`` -- there is no parameter on this runner,
or on the functions it calls, that can request Validation or Holdout data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from . import HARNESS_VERSION, NOT_PROMOTION_ELIGIBLE, RUNTIME_AUTHORITY
from .cost_views import build_cost_views, summarize_cost_views
from .dataset import core_10_symbols, load_symbol_development_bars, load_symbol_development_funding
from .engine_b2 import replay_symbol
from .partitions import partition_plan
from .spec_b2 import STRATEGY_ID, VARIANTS, build_spec


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_spec_seal(spec_path: Path) -> dict[str, Any]:
    sealed = json.loads(spec_path.read_text(encoding="utf-8"))
    claimed = sealed["spec_payload_sha256"]
    recomputed = dict(sealed)
    recomputed.pop("spec_payload_sha256")
    canonical = json.dumps(recomputed, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    actual = hashlib.sha256(canonical).hexdigest()
    if actual != claimed:
        raise RuntimeError(f"B2 spec seal mismatch: file claims {claimed}, recomputed {actual}")
    fresh = build_spec()
    fresh.pop("spec_payload_sha256")
    fresh_canonical = json.dumps(fresh, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    fresh_hash = hashlib.sha256(fresh_canonical).hexdigest()
    if fresh_hash != actual:
        raise RuntimeError(
            "sealed spec on disk no longer matches spec_b2.build_spec(); the frozen rule has drifted from the seal"
        )
    return sealed


def run_variant(root: Path, symbol: str, variant: str) -> list[dict[str, Any]]:
    bars = load_symbol_development_bars(root, symbol, with_market_context_features=(variant == "TREND"))
    funding = load_symbol_development_funding(root, symbol)
    campaigns = replay_symbol(symbol, bars, variant=variant)
    for campaign in campaigns:
        campaign["cost_views"] = build_cost_views(campaign, funding, bars)
    return campaigns


def _exit_reason_counts(campaigns: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for campaign in campaigns:
        reason = campaign["exit_reason"]
        counts[reason] = counts.get(reason, 0) + 1
    return counts


def build_report(root: Path, spec: dict[str, Any]) -> dict[str, Any]:
    plan = partition_plan()
    results: dict[str, Any] = {}
    for variant in VARIANTS:
        all_campaigns: list[dict[str, Any]] = []
        per_symbol: dict[str, Any] = {}
        for symbol in core_10_symbols():
            campaigns = run_variant(root, symbol, variant)
            all_campaigns.extend(campaigns)
            per_symbol[symbol] = {
                "campaign_count": len(campaigns),
                "exit_reason_counts": _exit_reason_counts(campaigns),
                "cost_summary": summarize_cost_views(campaigns),
            }
        results[variant] = {
            "per_symbol": per_symbol,
            "exit_reason_counts": _exit_reason_counts(all_campaigns),
            "portfolio_cost_summary": summarize_cost_views(all_campaigns),
            "campaigns": all_campaigns,
        }
    report: dict[str, Any] = {
        "schema_version": "SimpleIndicatorBenchmarkB2DevelopmentReportV1",
        "harness_version": HARNESS_VERSION,
        "runtime_authority": RUNTIME_AUTHORITY,
        "status": "DEVELOPMENT_MEASUREMENT_NOT_PROMOTION_ELIGIBLE",
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "decision": "NO_PROMOTION_DECISION_THIS_REPORT_IS_A_DEVELOPMENT_MEASUREMENT_ONLY",
        "strategy_id": STRATEGY_ID,
        "spec_payload_sha256": spec["spec_payload_sha256"],
        "scope": {
            "partition": "DEVELOPMENT_ONLY",
            "start": plan["development"]["start_inclusive"],
            "end_exclusive": plan["development"]["end_exclusive"],
            "symbols": list(core_10_symbols()),
            "validation_read": False,
            "holdout_read": False,
        },
        "results": results,
    }
    canonical = json.dumps(report, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    report["report_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Development-only B2 Vortex14+EMA200 report runner")
    parser.add_argument("--root", type=Path, required=True, help="repo root containing data_lake/")
    parser.add_argument("--spec", type=Path, required=True, help="path to the sealed B2 spec JSON")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    spec = verify_spec_seal(args.spec)
    report = build_report(args.root, spec)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(args.output),
        "report_payload_sha256": report["report_payload_sha256"],
        "raw_campaigns": len(report["results"]["RAW"]["campaigns"]),
        "trend_campaigns": len(report["results"]["TREND"]["campaigns"]),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
