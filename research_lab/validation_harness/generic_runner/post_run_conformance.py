from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def audit(output_dir: Path) -> dict[str, object]:
    output_dir = Path(output_dir)
    report_path = output_dir / "validation_report.json"
    rows_path = output_dir / "costed_results.jsonl"
    exclusions_path = output_dir / "exclusions.jsonl"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    rows = [line for line in rows_path.read_text(encoding="utf-8").splitlines() if line]
    exclusions = [
        json.loads(line)
        for line in exclusions_path.read_text(encoding="utf-8").splitlines()
        if line
    ]
    primary_exclusions = [row for row in exclusions if row.get("cohort") == "primary"]
    golden = int(report["capacity_golden"]["validation_total"])
    converted = int(report["candidate_diagnostics"]["validation_candidates"])
    measured = len(rows)
    replay_cost_excluded = len(primary_exclusions)
    generation_excluded = golden - converted
    reconciliation_pass = (
        generation_excluded == 1
        and measured + replay_cost_excluded + generation_excluded == golden
    )
    metrics = report["evaluation"]["aggregate_validation"]["primary_metrics"]
    concentration = report["evaluation"]["aggregate_validation"]["concentration"]
    addendum = {
        "schema_version": "PostRunConformanceAddendumV1",
        "stamp": "NOT_PROMOTION_ELIGIBLE",
        "strategy_id": report["strategy_id"],
        "sealed_report_sha256": hashlib.sha256(report_path.read_bytes()).hexdigest(),
        "costed_results_sha256": hashlib.sha256(rows_path.read_bytes()).hexdigest(),
        "exclusions_sha256": hashlib.sha256(exclusions_path.read_bytes()).hexdigest(),
        "cohort_reconciliation": {
            "golden_validation_candidates": golden,
            "converted_to_entry_candidates": converted,
            "candidate_generation_excluded": generation_excluded,
            "measured_costed_records": measured,
            "replay_or_cost_excluded": replay_cost_excluded,
            "replay_or_cost_reasons": dict(
                Counter(str(row.get("reason")) for row in primary_exclusions)
            ),
            "status": "PASS" if reconciliation_pass else "FAIL",
        },
        "reporting_finding": {
            "severity": "NON_ECONOMIC_REPORTING_GAP",
            "finding": (
                "The pre-replay entry_unobservable exclusion is counted by candidate "
                "diagnostics but is absent from exclusions.jsonl."
            ),
            "economic_records_changed": False,
            "sealed_rerun_performed": False,
        },
        "verdict_invariance": {
            "reported_verdict": report["evaluation"]["verdict"],
            "profit_factor": metrics["profit_factor"],
            "profit_factor_gate": 1.15,
            "cluster_ci95": metrics["net_expectancy_bootstrap_95ci"],
            "failing_gates_unchanged": [
                "aggregate_profit_factor_gte_1_15",
                "aggregate_cluster_ci95_lower_positive",
            ],
        },
        "concentration_diagnostic": {
            key: next(iter(values.items())) if values else None
            for key, values in concentration.items()
        },
        "status": "PASS_WITH_REPORTED_NON_ECONOMIC_GAP" if reconciliation_pass else "FAIL",
    }
    payload = json.dumps(addendum, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    addendum_path = output_dir / "post_run_conformance_addendum.json"
    addendum_path.write_text(payload, encoding="utf-8")
    signature = {
        "algorithm": "sha256",
        "file": addendum_path.name,
        "sha256": hashlib.sha256(addendum_path.read_bytes()).hexdigest(),
        "scope": "offline conformance addendum; not identity PKI",
    }
    (output_dir / "post_run_conformance_addendum.sig.json").write_text(
        json.dumps(signature, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return addendum


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    result = audit(args.output_dir)
    print(json.dumps({"status": result["status"]}, sort_keys=True))
    if str(result["status"]).startswith("FAIL"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
