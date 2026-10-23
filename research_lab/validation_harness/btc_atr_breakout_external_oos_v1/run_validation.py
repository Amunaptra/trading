from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from . import HARNESS_VERSION, STAMP
from .core import load_klines, simulate, summarize
from .public_data import load_public_oos


ROOT = Path(__file__).resolve().parents[3]
CONTRACT = ROOT / "docs/arch/strategy_acquisition_v1/BTCATRBreakoutExternalOOSContractV1.yaml"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, default=ROOT / "data_lake/parquet/binance_um/klines")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--as-of-ms", type=int)
    parser.add_argument("--public-cache", type=Path)
    args = parser.parse_args()

    archive_manifest = None
    if args.public_cache:
        bars15, manifest15 = load_public_oos(args.public_cache, "15m")
        bars5, manifest5 = load_public_oos(args.public_cache, "5m")
        archive_manifest = {"15m": manifest15, "5m": manifest5}
    else:
        bars15 = load_klines(args.data_root, "BTCUSDT", "15m", args.as_of_ms)
        bars5 = load_klines(args.data_root, "BTCUSDT", "5m", args.as_of_ms)
    trades, counts = simulate(bars15, bars5)
    metrics = {name: summarize(trades, name) for name in ["gross_return", "source_cost_return", "conservative_return"]}
    conservative = metrics["conservative_return"]
    gates = {
        "min_20_closed_trades": conservative["closed_trades"] >= 20,
        "profit_factor_gte_1_15": conservative["profit_factor"] >= 1.15,
        "expectancy_gt_zero": conservative["expectancy"] > 0,
        "return_gt_zero": conservative["compounded_return"] > 0,
    }
    report = {
        "schema": "BTCATRBreakoutExternalOOSReportV1",
        "authority": "VALIDATION_ONLY",
        "promotion_eligible": False,
        "stamp": STAMP,
        "harness_version": HARNESS_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "contract_sha256": sha256(CONTRACT),
        "source_commit": "69db1aa69ae13942585ede0fd3d1316228df053f",
        "adaptation": "post-publication Binance USD-M futures external OOS; no source-period reuse",
        "dataset": {
            "decision": {"rows": len(bars15), "start_ms": int(bars15.open_time.iloc[0]), "end_ms": int(bars15.close_time.iloc[-1]), **dict(bars15.attrs)},
            "protection": {"rows": len(bars5), "start_ms": int(bars5.open_time.iloc[0]), "end_ms": int(bars5.close_time.iloc[-1]), **dict(bars5.attrs)},
        },
        "archive_manifest": archive_manifest,
        "counts": counts,
        "metrics": metrics,
        "gates": gates,
        "verdict": "PASS_EXTERNAL_OOS_CANDIDATE" if all(gates.values()) else "FAIL_EXTERNAL_OOS",
        "known_limits": [
            "funding is not modeled",
            "source used spot while validation uses USD-M futures",
            "parameters may have been optimized on the source claim period",
            "trailing-stop same-bar ordering is conservative",
        ],
        "trades": trades,
    }
    payload = json.dumps(report, sort_keys=True, separators=(",", ":")).encode()
    report["report_payload_sha256"] = hashlib.sha256(payload).hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "verdict": report["verdict"], "trades": len(trades), "payload_sha256": report["report_payload_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
