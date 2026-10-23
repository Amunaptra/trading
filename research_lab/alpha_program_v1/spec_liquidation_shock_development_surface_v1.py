"""Frozen Development-only executable surface for Hyperliquid liquidation shocks."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def build_spec() -> dict[str, Any]:
    spec: dict[str, Any] = {
        "schema_version": "LiquidationShockDevelopmentSurfaceSpecV1",
        "status": "FROZEN_BEFORE_DEVELOPMENT_OUTCOME_JOIN",
        "runtime_authority": "NONE",
        "promotion_eligible": False,
        "source": {
            "event_path": "research_lab/artifacts/liquidation_shock_oi_free_v1/liquidation_shock_preoutcome_events.json",
            "event_sha256": "2412b2992e211041b302738d42666ea04cc00ecf209841ff90377490380f8dc7",
            "event_contract": "LIQUIDATION_SHOCK_OI_FREE_AUXILIARY_CONTRACT_V1_FROZEN",
            "signal_venue": "Hyperliquid",
            "execution_price_venue": "Binance USD-M futures",
            "assets": ["BTC", "ETH"],
        },
        "partition": {
            "name": "DEVELOPMENT",
            "start_inclusive": "2025-09-23T00:00:00Z",
            "end_exclusive": "2025-10-03T00:00:00Z",
            "validation_read": False,
            "holdout_read": False,
        },
        "event": {
            "cohorts": ["q95", "q99"],
            "q95_role": "exploratory sensitivity; cannot rewrite the sealed q99 parent result",
            "causal_trigger": "first trigger 15m bin only",
            "cluster_total_notional_used_for_entry": False,
            "side": "LONG after liquidated-user sell flow",
        },
        "entry": {
            "knowledge_time": "first_trigger_bin_start + 15 minutes",
            "price": "Binance 5m bar open exactly at knowledge_time",
            "missing_exact_bar": "event invalid; no interpolation",
        },
        "time_exits": {
            "minutes_after_entry": [15, 30, 60, 120, 360, 1440],
            "price": "Binance 5m bar open exactly at entry_time + horizon",
            "partition_boundary": "exit_time must be strictly before or equal to Development end",
        },
        "costs": {
            "base_round_trip_bps_ex_funding": 18.0,
            "stress_round_trip_bps_ex_funding": 26.0,
            "base_funding": "signed realized Binance PIT funding for LONG",
            "stress_funding": "adverse-only realized Binance PIT funding for LONG",
        },
        "reporting": {
            "all_cohort_horizon_cells": True,
            "metrics": [
                "events",
                "mean and median gross/base/stress bps",
                "base hit rate and profit factor",
                "MFE and MAE",
                "BTC/ETH decomposition",
                "event-level records",
            ],
            "sample_semantics": "low sample lowers evidence; it is not automatic mechanism falsification",
            "no_composite_pass_score": True,
        },
        "prohibited": [
            "Validation or Holdout access",
            "using later cluster members at first-trigger entry",
            "threshold or horizon selection hidden from the report",
            "signal, TradeIntent, V4, exchange or capital mutation",
        ],
    }
    canonical = json.dumps(spec, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    spec["spec_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return spec


def main() -> int:
    parser = argparse.ArgumentParser(description="Seal liquidation-shock Development surface spec")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = build_spec()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "spec_payload_sha256": spec["spec_payload_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
