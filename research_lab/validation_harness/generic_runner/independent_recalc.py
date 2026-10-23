from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any


def _metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    net = [float(row["cost"]["net_usdt"]) for row in rows]
    gross = [float(row["cost"]["directional_pnl_usdt"]) for row in rows]
    fees = [float(row["cost"]["fee_total_usdt"]) for row in rows]
    funding = [float(row["cost"]["funding_usdt"]) for row in rows]
    wins = sum(value for value in net if value > 0.0)
    losses = -sum(value for value in net if value < 0.0)
    return {
        "n": len(rows),
        "net_sum_normalized_usdt": sum(net),
        "net_expectancy_per_1usdt_notional": sum(net) / len(net) if net else None,
        "gross_sum_normalized_usdt": sum(gross),
        "fee_sum_normalized_usdt": sum(fees),
        "funding_sum_normalized_usdt": sum(funding),
        "profit_factor": wins / losses if losses else ("INF" if wins else None),
    }


def _matches(actual: Any, expected: Any) -> bool:
    if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        return math.isclose(float(actual), float(expected), rel_tol=0.0, abs_tol=1e-15)
    return actual == expected


def recalculate(output_dir: Path) -> dict[str, Any]:
    output_dir = Path(output_dir)
    rows = [
        json.loads(line)
        for line in (output_dir / "costed_results.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    ]
    report = json.loads((output_dir / "validation_report.json").read_text(encoding="utf-8"))
    signature = json.loads(
        (output_dir / "validation_report.sig.json").read_text(encoding="utf-8")
    )
    calculated = {
        "aggregate_validation": _metrics(rows),
        "folds": {
            fold: _metrics([row for row in rows if row["split"] == fold])
            for fold in ("A", "B", "C")
        },
    }
    comparisons: dict[str, bool] = {}
    report_aggregate = report["evaluation"]["aggregate_validation"]["primary_metrics"]
    for key, value in calculated["aggregate_validation"].items():
        comparisons[f"aggregate.{key}"] = _matches(value, report_aggregate[key])
    for fold, values in calculated["folds"].items():
        expected = report["evaluation"]["folds"][fold]["primary_metrics"]
        for key, value in values.items():
            comparisons[f"fold.{fold}.{key}"] = _matches(value, expected[key])
    report_file_sha = hashlib.sha256(
        (output_dir / "validation_report.json").read_bytes()
    ).hexdigest()
    comparisons["signature.report_file_sha256"] = (
        report_file_sha == signature["report_file_sha256"]
    )
    result = {
        "schema_version": "IndependentRecalculationV1",
        "implementation": "standalone_arithmetic_no_evaluator_import",
        "stamp": "NOT_PROMOTION_ELIGIBLE",
        "calculated": calculated,
        "comparisons": comparisons,
        "status": "PASS" if all(comparisons.values()) else "FAIL",
    }
    payload = json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    (output_dir / "independent_recalc.json").write_text(payload, encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    result = recalculate(args.output_dir)
    print(json.dumps({"status": result["status"], "checks": len(result["comparisons"])}))
    if result["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
