from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .core import Variant, load_klines, run_walk_forward, summarize


ROOT = Path(__file__).resolve().parents[3]
CONTRACT = ROOT / "docs/arch/strategy_acquisition_v1/EMAWalkForwardBenchmarkContractV1.yaml"
FAST = [5, 7, 10, 15, 20, 30]
SLOW = [40, 50, 100, 150, 200]
VARIANTS = [Variant("train7_test28", 7, 28), Variant("train14_test10", 14, 10)]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, default=ROOT / "data_lake/parquet/binance_um/klines")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--as-of-ms", type=int)
    args = parser.parse_args()

    report = {
        "schema": "EMAWalkForwardReferenceReportV1",
        "authority": "VALIDATION_ONLY",
        "promotion_eligible": False,
        "stamp": "NOT_PROMOTION_ELIGIBLE",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "contract_sha256": sha256(CONTRACT),
        "source": "arXiv:2602.10785",
        "adaptation": "current Binance USD-M futures 1h external validation; not source-period reproduction",
        "known_gaps": [
            "paper signal/return lag is ambiguous; benchmark uses next-bar return",
            "funding is not modeled",
            "source used spot data while validation uses futures candles",
        ],
        "results": [],
    }
    for symbol in ["BTCUSDT", "ETHUSDT", "BNBUSDT"]:
        frame = load_klines(args.data_root, symbol, args.as_of_ms)
        for variant in VARIANTS:
            result, decisions = run_walk_forward(frame, variant, FAST, SLOW, 0.001)
            report["results"].append({
                "symbol": symbol,
                "variant": variant.name,
                "input_bars": len(frame),
                "input_start_ms": int(frame["open_time"].iloc[0]),
                "input_end_ms": int(frame["close_time"].iloc[-1]),
                "dataset_hygiene": dict(frame.attrs),
                "metrics": summarize(result),
                "decisions": decisions,
            })

    canonical = json.dumps(report, sort_keys=True, separators=(",", ":")).encode()
    report["report_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "payload_sha256": report["report_payload_sha256"], "results": len(report["results"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
