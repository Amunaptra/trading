"""Frozen Holdout contract for the unchanged q95/24h liquidation-shock rule."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def build_spec() -> dict[str, Any]:
    spec: dict[str, Any] = {
        "schema_version": "LiquidationShockQ95H24HoldoutSpecV1",
        "hypothesis_id": "HYP-HL-LIQUIDATION-SHOCK-REVERSAL-0001-V0",
        "status": "FROZEN_BEFORE_HOLDOUT",
        "runtime_authority": "NONE",
        "origin": {
            "validation_spec_sha256": "41430509fd1711fdb3c8f70fc759beb0246038159593b5744f01f878de441c499",
            "validation_report_payload_sha256": "8f147c6ca50fd653a96354fb4457af0d1040fe710126ad3a3ae7a275a4a18e6a",
            "validation_status": "POSITIVE_OOS_LOW_EVIDENCE",
            "validation_metrics": {
                "events": 7,
                "mean_base_net_bps": 51.98240396354858,
                "mean_stress_net_bps": 43.98240396354858,
                "base_hit_rate": 0.7142857142857143,
                "worst_leave_one_out_stress_mean_bps": 14.972710081319201,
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
        "holdout": {
            "start_inclusive": "2025-10-06T00:00:00Z",
            "end_exclusive": "2025-10-09T00:00:00Z",
            "read": "ONE_SHOT",
            "outcome": "POSITIVE_HOLDOUT only when BASE and STRESS means are both >0; otherwise MIXED_HOLDOUT or NEGATIVE_HOLDOUT",
            "low_sample": "LOW_EVIDENCE, not automatic promotion or mechanism falsification",
            "no_retuning": True,
        },
        "validation_read_count": 1,
        "holdout_read": "ONE_SHOT_ONLY",
        "prohibited": [
            "asset filtering after outcome",
            "Holdout retuning",
            "additional Holdout reads under changed parameters",
            "V4 or exchange mutation",
        ],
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
