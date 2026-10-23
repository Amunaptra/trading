"""Frozen q95/24h liquidation-shock candidate selected from Development."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def build_spec() -> dict[str, Any]:
    spec: dict[str, Any] = {
        "schema_version": "LiquidationShockQ95H24ValidationSpecV1",
        "hypothesis_id": "HYP-HL-LIQUIDATION-SHOCK-REVERSAL-0001-V0",
        "status": "FROZEN_BEFORE_VALIDATION",
        "runtime_authority": "NONE",
        "origin": {
            "development_surface_spec_sha256": "12f2b0f827a4ad1a53e0ea51482ab84b24a92665585eeefd8bf3251afb97415c6",
            "development_surface_report_payload_sha256": "3a1f3acca0d39d2b6b74bd566eb0e07c70cb07f3c76b82a0b8f07726ff114f44f",
            "tested_cells": 12,
            "selected_metrics": {
                "events": 25,
                "mean_base_net_bps": 40.80,
                "mean_stress_net_bps": 32.69,
                "median_stress_net_bps": 25.98,
                "positive_days": "5/8",
                "worst_leave_one_out_stress_mean_bps": 18.03,
            },
        },
        "source_event_path": "research_lab/artifacts/liquidation_shock_oi_free_v1/liquidation_shock_preoutcome_events.json",
        "source_event_sha256": "2412b2992e211041b302738d42666ea04cc00ecf209841ff90377490380f8dc7",
        "universe": ["BTC", "ETH"],
        "trigger_percentile": "0.95",
        "side": "LONG",
        "entry": "Binance 5m open at first Hyperliquid trigger-bin close (t+15m)",
        "exit": "Binance 5m open exactly 1440 minutes after entry",
        "costs": "18bp BASE / 26bp STRESS round-trip plus PIT Binance funding",
        "validation": {
            "start_inclusive": "2025-10-03T00:00:00Z",
            "end_exclusive": "2025-10-06T00:00:00Z",
            "read": "ONE_SHOT",
            "outcome": "POSITIVE_OOS only when BASE and STRESS means are both >0; otherwise MIXED_OOS or NEGATIVE_OOS",
            "low_sample": "LOW_EVIDENCE, not automatic mechanism falsification",
            "no_retuning": True,
        },
        "holdout_read": False,
        "prohibited": ["asset filtering after outcome", "Validation retuning", "V4 or exchange mutation"],
    }
    canonical = json.dumps(spec, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    spec["spec_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return spec


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = build_spec()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "spec_payload_sha256": spec["spec_payload_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
