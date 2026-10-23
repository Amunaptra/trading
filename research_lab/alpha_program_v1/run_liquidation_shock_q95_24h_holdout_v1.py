"""One-shot Holdout evaluation for the unchanged q95/24h liquidation-shock rule."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd

from .evaluate_liquidation_shock_development_surface_v1 import (
    _sha256,
    _summary,
    evaluate_event,
    load_5m,
)
from .historical_dataset import load_monthly_funding
from .spec_liquidation_shock_q95_24h_holdout_v1 import build_spec


def verify_spec(path: Path) -> dict[str, Any]:
    sealed = json.loads(path.read_text(encoding="utf-8"))
    claimed = sealed.pop("spec_payload_sha256")
    actual = hashlib.sha256(
        json.dumps(sealed, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    sealed["spec_payload_sha256"] = claimed
    if actual != claimed or sealed != build_spec():
        raise RuntimeError("q95/24h Holdout spec seal mismatch")
    return sealed


def build_report(root: Path, spec: dict[str, Any]) -> dict[str, Any]:
    event_path = root / spec["source_event_path"]
    if _sha256(event_path) != spec["source_event_sha256"]:
        raise RuntimeError("event source hash mismatch")
    payload = json.loads(event_path.read_text(encoding="utf-8"))
    start_ms = int(pd.Timestamp(spec["holdout"]["start_inclusive"]).timestamp() * 1000)
    end_ms = int(pd.Timestamp(spec["holdout"]["end_exclusive"]).timestamp() * 1000)
    data = {}
    for asset in spec["universe"]:
        symbol = f"{asset}USDT"
        data[asset] = (
            load_5m(root, symbol, start_ms - 3_600_000, end_ms),
            load_monthly_funding(
                root,
                symbol,
                start_inclusive=spec["holdout"]["start_inclusive"],
                end_exclusive=spec["holdout"]["end_exclusive"],
            ),
        )
    events = [
        event
        for event in payload["events"]
        if event.get("split") == "HOLDOUT"
        and event.get("eligible_after_split_purge") is True
        and event.get("trigger_percentile") == spec["trigger_percentile"]
    ]
    records = []
    for event in events:
        bars, funding = data[event["asset"]]
        records.extend(evaluate_event(event, bars, funding, [1440]))
    overall = _summary(records)
    base = overall.get("mean_base_net_bps")
    stress = overall.get("mean_stress_net_bps")
    gross = overall.get("mean_gross_bps")
    if not records:
        status = "NO_HOLDOUT_EVENTS"
    elif gross is not None and gross <= 0:
        status = "NEGATIVE_HOLDOUT"
    elif base is not None and stress is not None and base > 0 and stress > 0:
        status = "POSITIVE_HOLDOUT_LOW_EVIDENCE"
    else:
        status = "MIXED_HOLDOUT_LOW_EVIDENCE"
    report: dict[str, Any] = {
        "schema_version": "LiquidationShockQ95H24HoldoutReportV1",
        "status": status,
        "evidence_grade": "LOW",
        "runtime_authority": "NONE",
        "spec_payload_sha256": spec["spec_payload_sha256"],
        "scope": {"validation_read_count": 1, "holdout_read": True, "holdout_read_count": 1},
        "overall": overall,
        "assets": {
            asset: _summary([record for record in records if record["asset"] == asset])
            for asset in spec["universe"]
        },
        "records": records,
        "interpretation": {
            "no_holdout_retuning": True,
            "positive_is_not_live_authority": True,
            "next_if_positive": "DEMO_CANARY_ONLY",
        },
    }
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    report["report_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise RuntimeError(f"one-shot output already exists: {args.output}")
    report = build_report(args.root, verify_spec(args.spec))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "output": str(args.output),
                "status": report["status"],
                "events": report["overall"]["events"],
                "sha256": report["report_payload_sha256"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
