from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .acquire_official_funding import DEFAULT_SYMBOLS, _atomic_write
from .development_replay import DEVELOPMENT_END, FEE, PRICE_ADVERSE, START, STRESS_MULTIPLIER
from .models import canonical_sha256
from .range_reversion_v0 import HYPOTHESIS_ID, PRIMARY_TRIAL_ID, trials


DATASET_SEAL = "c522f9b7ff340cbc0c6601c6af0b4459ef5277aaa07a7163bbabee5f1af0efe1"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = {
        "schema_version": "RangeReversionV0ExperimentLedgerV1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "immutable_after_first_run": True,
        "hypothesis_id": HYPOTHESIS_ID,
        "economic_thesis": "Ranging-normal markets can revert from causal EMA/ATR and RSI extremes after measured recovery.",
        "dataset_seal_payload_sha256": DATASET_SEAL,
        "scope": {"start": START, "development_end_exclusive": DEVELOPMENT_END, "symbols": list(DEFAULT_SYMBOLS)},
        "context": {"version": "MarketContextV0.1.0", "trendiness": "RANGING", "volatility": "NORMAL", "shock": False},
        "setup": {"ttl_closed_1h_bars": 12, "recovery": "RSI threshold cross toward neutral AND absolute EMA/ATR distance contracts"},
        "entry": "next executable 1h open with adverse taker research fill",
        "invalidation": "previous-168 range boundary plus trial ATR buffer",
        "exit": {"center": "closed 1h reaches EMA48 then next open", "max_hold_hours": 48, "context_break": ["TRENDING", "SHOCK"]},
        "cooldown_hours": {"protective_stop": 12, "other": 4},
        "cost_model": {"fee_per_side": FEE, "price_adverse_per_side": PRICE_ADVERSE, "stress_multiplier": STRESS_MULTIPLIER},
        "allocator": "same frozen Trend V0 event-time portfolio/risk/correlation contract",
        "trials": [asdict(trial) for trial in trials()],
        "primary_trial_id": PRIMARY_TRIAL_ID,
        "falsification": "No Development gate pass => RETIRED; no tuning and no Validation/Holdout read.",
    }
    payload["ledger_payload_sha256"] = canonical_sha256(payload)
    _atomic_write(args.output, json.dumps(payload, indent=2, sort_keys=True).encode() + b"\n")
    print(json.dumps({"output": str(args.output), "trial_count": len(payload["trials"]), "primary": PRIMARY_TRIAL_ID, "ledger_payload_sha256": payload["ledger_payload_sha256"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

