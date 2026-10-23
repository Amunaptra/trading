from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .acquire_official_funding import DEFAULT_SYMBOLS, _atomic_write
from .models import canonical_sha256


START = datetime(2025, 2, 1, tzinfo=timezone.utc)
END_EXCLUSIVE = datetime(2026, 8, 1, tzinfo=timezone.utc)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def partition_plan(start: datetime = START, end_exclusive: datetime = END_EXCLUSIVE) -> dict[str, Any]:
    total_days = (end_exclusive - start).days
    development_days = round(total_days * 0.60)
    validation_days = round(total_days * 0.20)
    holdout_days = total_days - development_days - validation_days
    development_end = start + timedelta(days=development_days)
    validation_end = development_end + timedelta(days=validation_days)
    return {
        "total_days": total_days,
        "development": {
            "start_inclusive": start.isoformat(),
            "end_exclusive": development_end.isoformat(),
            "days": development_days,
            "state": "OPEN_FOR_WALK_FORWARD",
        },
        "validation": {
            "start_inclusive": development_end.isoformat(),
            "end_exclusive": validation_end.isoformat(),
            "days": validation_days,
            "state": "CLOSED_UNTIL_SINGLE_CHAMPION",
        },
        "holdout": {
            "start_inclusive": validation_end.isoformat(),
            "end_exclusive": end_exclusive.isoformat(),
            "days": holdout_days,
            "state": "UNTOUCHED_CLOSED",
        },
    }


def _month_list() -> list[str]:
    months: list[str] = []
    year, month = 2025, 2
    while (year, month) <= (2026, 7):
        months.append(f"{year:04d}-{month:02d}")
        month = 1 if month == 12 else month + 1
        year = year + 1 if month == 1 else year
    return months


def _official_file_entry(path: Path, root: Path) -> dict[str, Any]:
    checksum_path = path.with_name(path.name + ".CHECKSUM")
    if not checksum_path.exists():
        raise RuntimeError(f"official checksum missing: {checksum_path}")
    parts = checksum_path.read_text(encoding="utf-8").split()
    if len(parts) != 2 or parts[1].lstrip("*") != path.name:
        raise RuntimeError(f"invalid checksum record: {checksum_path}")
    actual = sha256_file(path)
    if actual != parts[0].lower():
        raise RuntimeError(f"checksum mismatch: {path}")
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": actual,
        "official_checksum_path": checksum_path.relative_to(root).as_posix(),
        "official_checksum_sha256": sha256_file(checksum_path),
    }


def build_seal(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    symbols = list(DEFAULT_SYMBOLS)
    months = _month_list()
    kline_root = root / "data_lake/raw/binance_um/monthly/klines"
    funding_root = root / "data_lake/raw/binance_um/monthly/fundingRate"
    files: list[dict[str, Any]] = []
    for symbol in symbols:
        for month in months:
            kline = kline_root / symbol / "1h" / f"{symbol}-1h-{month}.zip"
            funding = funding_root / symbol / f"{symbol}-fundingRate-{month}.zip"
            if not kline.exists() or not funding.exists():
                raise RuntimeError(f"dataset file missing: {symbol} {month}")
            files.append({"kind": "kline_1h", "symbol": symbol, "month": month, **_official_file_entry(kline, root)})
            files.append({"kind": "funding", "symbol": symbol, "month": month, **_official_file_entry(funding, root)})

    contracts = {}
    for relative in (
        "docs/arch/alpha_program_v1/ADR-057-alpha-program-v1-reset.md",
        "docs/arch/alpha_program_v1/ResearchProtocolV1.md",
        "docs/arch/alpha_program_v1/FeatureEngineContractV1.md",
        "docs/arch/alpha_program_v1/TrendV0ExpertContractV1.md",
        "docs/arch/contracts/CostModelV1.yaml",
    ):
        path = root / relative
        contracts[relative] = sha256_file(path)

    partitions = partition_plan()
    holdout_file_refs = [
        {"path": item["path"], "sha256": item["sha256"]}
        for item in files
        if item["month"] >= "2026-04"
    ]
    seal: dict[str, Any] = {
        "schema_version": "TrendV0DatasetSealV1",
        "hypothesis_id": "HYP-TREND-TSMOM-0001-V0",
        "status": "SEALED_RESEARCH_ONLY",
        "promotion_eligibility": "BLOCKED_POINT_IN_TIME_UNIVERSE",
        "universe": {
            "symbols": symbols,
            "label": "FIXED_CURRENT_ARCHIVE_CORE_10_NOT_SURVIVORSHIP_FREE",
            "point_in_time_membership_complete": False,
        },
        "time_range": {
            "start_inclusive": START.isoformat(),
            "end_exclusive": END_EXCLUSIVE.isoformat(),
        },
        "partitions": partitions,
        "holdout_lock": {
            "state": "UNTOUCHED_CLOSED",
            "file_reference_sha256": canonical_sha256(holdout_file_refs),
            "outcome_metrics_read": False,
        },
        "contracts": contracts,
        "files": files,
        "file_count": len(files),
        "total_bytes": sum(item["bytes"] for item in files),
    }
    seal["seal_payload_sha256"] = canonical_sha256(seal)

    trials = []
    for horizon_id, horizons in (("H1", [24, 72, 168]), ("H2", [12, 48, 168])):
        for threshold in (0.25, 0.40, 0.60):
            for atr_multiple in (2.5, 3.5):
                trials.append({
                    "trial_id": f"{horizon_id}_T{threshold:.2f}_ATR{atr_multiple:.1f}",
                    "horizons_1h": horizons,
                    "entry_threshold": threshold,
                    "atr_stop_trail_multiple": atr_multiple,
                    "primary": horizon_id == "H1" and threshold == 0.40 and atr_multiple == 2.5,
                })
    ledger: dict[str, Any] = {
        "schema_version": "TrendV0ExperimentLedgerV1",
        "hypothesis_id": "HYP-TREND-TSMOM-0001-V0",
        "dataset_seal_sha256": seal["seal_payload_sha256"],
        "effective_trials": len(trials),
        "trials": trials,
        "fixed_semantics": {
            "decision_timeframe": "1h_closed",
            "context_timeframe": "last_closed_4h_soft",
            "exit": "score_zero_cross_or_336h_max_hold_or_protective_stop",
            "cooldown": "6h_after_stop_else_1h",
            "cost_model": "CostModelV1_conservative",
            "development_only_until_champion": True,
        },
    }
    ledger["ledger_payload_sha256"] = canonical_sha256(ledger)
    return seal, ledger


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--seal-output", type=Path, required=True)
    parser.add_argument("--ledger-output", type=Path, required=True)
    args = parser.parse_args()
    seal, ledger = build_seal(args.root)
    _atomic_write(args.seal_output, json.dumps(seal, indent=2, sort_keys=True).encode() + b"\n")
    _atomic_write(args.ledger_output, json.dumps(ledger, indent=2, sort_keys=True).encode() + b"\n")
    print(json.dumps({
        "file_count": seal["file_count"],
        "seal_payload_sha256": seal["seal_payload_sha256"],
        "ledger_payload_sha256": ledger["ledger_payload_sha256"],
        "partitions": seal["partitions"],
        "trial_count": ledger["effective_trials"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
