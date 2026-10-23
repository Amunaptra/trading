from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any, Iterable


STAMP = "NOT_PROMOTION_ELIGIBLE"
SYMBOLS = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT")


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalize_timestamp_ms(value: int) -> int:
    timestamp = int(value)
    if timestamp >= 100_000_000_000_000_000:
        return timestamp // 1_000_000
    if timestamp >= 100_000_000_000_000:
        return timestamp // 1_000
    return timestamp


def match_cadence_hours(
    observed_hours: float,
    allowed_hours: Iterable[float],
    tolerance_minutes: float,
) -> float | None:
    tolerance_hours = tolerance_minutes / 60.0
    matches = [
        float(value)
        for value in allowed_hours
        if abs(observed_hours - float(value)) <= tolerance_hours
    ]
    if len(matches) > 1:
        raise ValueError(f"ambiguous cadence match: {observed_hours} -> {matches}")
    return matches[0] if matches else None


def frozen_cost_fraction(contract: dict[str, Any]) -> dict[str, float]:
    model = contract["cost_and_legging_bound"]
    fees = model["fee_rates_fraction_of_notional"]
    adverse = model["adverse_spread_slippage_each_fill"]
    fee_only = 2.0 * float(fees["spot_taker_each_fill"]) + 2.0 * float(
        fees["perpetual_taker_each_fill"]
    )
    adverse_total = 2.0 * float(adverse["spot"]) + 2.0 * float(
        adverse["perpetual"]
    )
    return {
        "fee_only": fee_only,
        "adverse_spread_slippage": adverse_total,
        "full_base": fee_only + adverse_total,
    }


def _quantile(values: list[float], probability: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * probability
    lower = math.floor(index)
    upper = math.ceil(index)
    if lower == upper:
        return ordered[lower]
    weight = index - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def evaluate_events(
    symbol: str,
    events: list[tuple[int, float]],
    *,
    allowed_cadence_hours: tuple[float, ...],
    tolerance_minutes: float,
    horizon_hours: int,
    full_cost_fraction: float,
    fee_only_fraction: float,
) -> dict[str, Any]:
    windows: list[dict[str, Any]] = []
    cadence_unmatched = 0
    for index in range(2, len(events)):
        window = events[index - 2 : index + 1]
        if not all(rate > 0.0 for _, rate in window):
            continue
        observed_cadence = median(
            (window[offset][0] - window[offset - 1][0]) / 3_600_000.0
            for offset in (1, 2)
        )
        cadence = match_cadence_hours(
            observed_cadence,
            allowed_cadence_hours,
            tolerance_minutes,
        )
        if cadence is None:
            cadence_unmatched += 1
            continue
        projected_event_count = math.floor(horizon_hours / cadence)
        projected_gross = median(rate for _, rate in window) * projected_event_count
        windows.append({
            "symbol": symbol,
            "decision_time": window[-1][0],
            "decision_time_utc": datetime.fromtimestamp(
                window[-1][0] / 1000.0,
                tz=timezone.utc,
            ).isoformat(),
            "rates": [rate for _, rate in window],
            "cadence_hours": cadence,
            "projected_event_count": projected_event_count,
            "projected_gross_funding_fraction": projected_gross,
            "fee_only_pass": projected_gross >= fee_only_fraction,
            "full_cost_pass": projected_gross >= full_cost_fraction,
        })

    full_pass = [row for row in windows if row["full_cost_pass"]]
    independent: list[dict[str, Any]] = []
    last_decision: int | None = None
    horizon_ms = horizon_hours * 3_600_000
    for row in full_pass:
        decision_time = int(row["decision_time"])
        if last_decision is not None and decision_time < last_decision + horizon_ms:
            continue
        independent.append(row)
        last_decision = decision_time

    gross_values = [float(row["projected_gross_funding_fraction"]) for row in windows]
    maximum = max(gross_values, default=0.0)
    return {
        "symbol": symbol,
        "funding_events": len(events),
        "three_positive_windows": len(windows),
        "cadence_unmatched_after_three_positive": cadence_unmatched,
        "fee_only_pass_windows": sum(bool(row["fee_only_pass"]) for row in windows),
        "full_cost_pass_windows": len(full_pass),
        "independent_full_cost_pass_windows": len(independent),
        "projected_gross_quantiles": {
            "p50": _quantile(gross_values, 0.50),
            "p95": _quantile(gross_values, 0.95),
            "max": maximum,
        },
        "max_full_cost_coverage_ratio": (
            maximum / full_cost_fraction if full_cost_fraction else None
        ),
        "top_windows": sorted(
            windows,
            key=lambda row: float(row["projected_gross_funding_fraction"]),
            reverse=True,
        )[:10],
        "independent_candidates": independent,
    }


def load_funding_events(root: Path, symbol: str) -> tuple[list[tuple[int, float]], list[dict[str, Any]]]:
    import pyarrow.parquet as pq

    paths = sorted(
        (root / "data_lake/parquet/binance_um/funding").glob(
            f"symbol={symbol}/**/*.parquet"
        )
    )
    if not paths:
        raise FileNotFoundError(f"no funding parquet for {symbol}")
    events: dict[int, float] = {}
    manifest: list[dict[str, Any]] = []
    for path in paths:
        table = pq.ParquetFile(path).read(columns=["timestamp", "funding_rate"])
        for raw_timestamp, raw_rate in zip(
            table["timestamp"].to_pylist(),
            table["funding_rate"].to_pylist(),
        ):
            timestamp = normalize_timestamp_ms(int(raw_timestamp))
            rate = float(raw_rate)
            previous = events.get(timestamp)
            if previous is not None and previous != rate:
                raise ValueError(f"conflicting funding duplicate: {symbol} {timestamp}")
            events[timestamp] = rate
        manifest.append({
            "path": str(path.relative_to(root)),
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
            "rows": table.num_rows,
        })
    return sorted(events.items()), manifest


def run(root: Path, output_dir: Path) -> dict[str, Any]:
    import yaml

    contract_path = root / "docs/arch/contracts/FundingCarryMeasurementContractV1.yaml"
    spec_path = root / "docs/arch/hypotheses/funding_carry_v1/HypothesisSpecV1.yaml"
    seal_path = root / "docs/arch/hypotheses/funding_carry_v1/MEASUREMENT_BUILD_SEAL.json"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    spec = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    seal = json.loads(seal_path.read_text(encoding="utf-8"))
    if sha256_file(contract_path) != seal["contract_sha256"]:
        raise RuntimeError("measurement contract hash does not match operator seal")
    if sha256_file(spec_path) != seal["spec_sha256"]:
        raise RuntimeError("hypothesis spec hash does not match operator seal")

    costs = frozen_cost_fraction(contract)
    signal = spec["signal_frozen"]
    horizon = int(spec["exit"]["horizon_hours"])
    allowed = tuple(float(value) for value in signal["cadence_allowed_hours"])
    tolerance = float(signal["cadence_matching_tolerance_minutes"])
    by_symbol: dict[str, Any] = {}
    source_manifest: list[dict[str, Any]] = []
    for symbol in spec["universe"]:
        events, files = load_funding_events(root, str(symbol))
        source_manifest.extend(files)
        by_symbol[str(symbol)] = evaluate_events(
            str(symbol),
            events,
            allowed_cadence_hours=allowed,
            tolerance_minutes=tolerance,
            horizon_hours=horizon,
            full_cost_fraction=costs["full_base"],
            fee_only_fraction=costs["fee_only"],
        )

    all_top = sorted(
        (row for result in by_symbol.values() for row in result["top_windows"]),
        key=lambda row: float(row["projected_gross_funding_fraction"]),
        reverse=True,
    )[:20]
    totals = {
        "funding_events": sum(row["funding_events"] for row in by_symbol.values()),
        "three_positive_windows": sum(
            row["three_positive_windows"] for row in by_symbol.values()
        ),
        "fee_only_pass_windows": sum(
            row["fee_only_pass_windows"] for row in by_symbol.values()
        ),
        "full_cost_pass_windows": sum(
            row["full_cost_pass_windows"] for row in by_symbol.values()
        ),
        "independent_full_cost_pass_windows": sum(
            row["independent_full_cost_pass_windows"] for row in by_symbol.values()
        ),
    }
    maximum = max(
        (float(row["projected_gross_funding_fraction"]) for row in all_top),
        default=0.0,
    )
    verdict = (
        "REJECT_PREBUILD_ECONOMICS_NO_ENTRY_ELIGIBLE"
        if totals["full_cost_pass_windows"] == 0
        else "PASS_TO_BOUNDED_DATA_INGESTION"
    )
    report = {
        "schema_version": "FundingCarryPrebuildGateReportV1",
        "stamp": STAMP,
        "promotion_eligibility": STAMP,
        "authority": "MEASUREMENT_BUILD_ONLY",
        "outcomes_read": False,
        "spot_or_aggtrades_downloaded": False,
        "v4_or_exchange_touched": False,
        "contract_sha256": sha256_file(contract_path),
        "spec_sha256": sha256_file(spec_path),
        "operator_seal_sha256": sha256_file(seal_path),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "cost_fractions": costs,
        "horizon_hours": horizon,
        "cadence_allowed_hours": allowed,
        "cadence_matching_tolerance_minutes": tolerance,
        "source_manifest": source_manifest,
        "by_symbol": by_symbol,
        "totals": totals,
        "global_max_projected_gross_funding_fraction": maximum,
        "global_max_full_cost_coverage_ratio": (
            maximum / costs["full_base"] if costs["full_base"] else None
        ),
        "global_top_windows": all_top,
        "verdict": verdict,
        "interpretation": (
            "The frozen entry hurdle is not met by any observed funding-only window; "
            "downloading Spot/USD-M 1m and aggTrades cannot create an eligible entry."
            if totals["full_cost_pass_windows"] == 0
            else "Eligible funding-only entries exist; bounded market-data ingestion may proceed."
        ),
    }
    report["report_payload_sha256"] = hashlib.sha256(canonical_bytes(report)).hexdigest()
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "prebuild_gate_report.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    signature = {
        "schema_version": "FundingCarryPrebuildGateSignatureV1",
        "report_file_sha256": sha256_file(report_path),
        "report_payload_sha256": report["report_payload_sha256"],
        "signed_by": "Codex (OpenAI)",
        "signed_at": datetime.now(timezone.utc).isoformat(),
        "stamp": STAMP,
    }
    (output_dir / "PREBUILD_GATE_SIGNATURE.json").write_text(
        json.dumps(signature, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("/srv/ai-server/trading"))
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(
            "/srv/ai-server/trading/research_lab/validation_harness/"
            "funding_carry_v1/measurement_build"
        ),
    )
    args = parser.parse_args()
    report = run(args.root.resolve(), args.output_dir.resolve())
    print(json.dumps({
        "status": "PASS",
        "verdict": report["verdict"],
        "totals": report["totals"],
        "max_cost_coverage_ratio": report["global_max_full_cost_coverage_ratio"],
        "report_payload_sha256": report["report_payload_sha256"],
    }, sort_keys=True))


if __name__ == "__main__":
    main()
