from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
import pyarrow.parquet as pq

from research_lab.validation_harness.trend_continuation_pullback_v1.dataset_manifest import (
    _manifest_file,
    canonical_sha256,
    is_stablecoin_pair,
    list_symbols as list_kline_symbols,
    load_funding as load_reused_funding,
    load_klines as load_reused_klines,
    sha256_file,
    utc_iso,
)

from . import HARNESS_VERSION, NOT_PROMOTION_ELIGIBLE, STRATEGY_ID


def _ms(value: str) -> int:
    return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)


# The sealed theta/capacity measurement used this fixed lookback floor. It
# still provides >2160 closed 1h bars before the first eligible OI decision.
MEMBERSHIP_START_MS = _ms("2025-12-01T00:00:00Z")
REGIME_START_MS = _ms("2026-02-11T00:00:00Z")
TRAIN_START_MS = _ms("2026-04-16T00:00:00Z")
TRAIN_END_MS = _ms("2026-06-05T00:00:00Z")
VALIDATION_START_MS = TRAIN_END_MS
VALIDATION_END_MS = _ms("2026-06-25T00:00:00Z")
AUDIT_START_MS = _ms("2026-06-28T00:00:00Z")
AUDIT_END_MS = _ms("2026-07-26T00:00:00Z")

# The seal was applied on 2026-07-26. This upper bound admits already-observed
# outcome/funding data while excluding anything accumulated after the sealed run.
DATA_AS_OF_EXCLUSIVE_MS = _ms("2026-07-26T14:00:00Z")

EXPECTED_HASHES = {
    "specv1": "87a57c73f3c9e9f6058c1e5453cc8cb7db525a53083560782f3a07cada3b1ca5",
    "cardv1_pre_seal": "5d580c442ea5650a63d37352f63411d10596b1e5e74869137cf9d36dc8a05480",
    "cardv1_post_seal": "21694852f2a520cd173a8ad03a4c00b8fe75052b912ae004ef415cf6dc45e2fd",
    "seal_record": "3ee170b51e0840ae4f1d38a1e95bf642a82e6e5cdbe2fcaab43751c41340b12b",
    "marketregimev1": "767e61360ff2a7eaca4cb2a5c338ce75f10bd824017dd0f58c845659b7c4c2af",
    "costmodelv1": "27c971b8dafff3580082eab0a89c1cf5f4bd84f888c266c58167b36e09d81359",
}

CONTRACT_PATHS = {
    "specv1": "docs/arch/hypotheses/oi_positioning_fade_v1/HypothesisSpecV1.yaml",
    "cardv1": "docs/arch/hypotheses/oi_positioning_fade_v1/FalsifiabilityCardV1.yaml",
    "seal_record": "docs/arch/hypotheses/oi_positioning_fade_v1/SEAL_RECORD.json",
    "marketregimev1": "docs/arch/contracts/MarketRegimeV1.yaml",
    "costmodelv1": "docs/arch/contracts/CostModelV1.yaml",
}

FUNDING_COMPARATOR = (
    "research_lab/reports/funding_extreme_mean_reversion_v1_validation/"
    "runs/20260726T152359Z/costed_results.jsonl"
)


def verify_operator_seal(root: Path) -> dict[str, Any]:
    paths = {key: root / value for key, value in CONTRACT_PATHS.items()}
    actual = {
        "specv1": sha256_file(paths["specv1"]),
        "cardv1_post_seal": sha256_file(paths["cardv1"]),
        "seal_record": sha256_file(paths["seal_record"]),
        "marketregimev1": sha256_file(paths["marketregimev1"]),
        "costmodelv1": sha256_file(paths["costmodelv1"]),
    }
    expected_actual = {
        key: EXPECTED_HASHES[key]
        for key in (
            "specv1",
            "cardv1_post_seal",
            "seal_record",
            "marketregimev1",
            "costmodelv1",
        )
    }
    hash_mismatches = {
        key: {"expected": expected_actual[key], "actual": actual[key]}
        for key in expected_actual
        if actual[key] != expected_actual[key]
    }
    seal = json.loads(paths["seal_record"].read_text(encoding="utf-8"))
    expected_seal = {
        "hypothesis_id": STRATEGY_ID,
        "authority": "VALIDATION_ONLY",
        "verdict": "PASS_CONSERVATIVE_BOUND",
        "funding_rule_frozen": "rule_A_exclude_FIXED_HORIZON",
        "spec_sha256": EXPECTED_HASHES["specv1"],
        "card_preseal_sha256": EXPECTED_HASHES["cardv1_pre_seal"],
        "card_postseal_sha256": EXPECTED_HASHES["cardv1_post_seal"],
    }
    seal_mismatches = {
        key: {"expected": value, "actual": seal.get(key)}
        for key, value in expected_seal.items()
        if seal.get(key) != value
    }
    reused = seal.get("reused_sealed_contracts") or {}
    reused_expected = {
        "MarketRegimeV1": EXPECTED_HASHES["marketregimev1"],
        "CostModelV1": EXPECTED_HASHES["costmodelv1"],
    }
    reused_mismatches = {
        key: {"expected": value, "actual": reused.get(key)}
        for key, value in reused_expected.items()
        if reused.get(key) != value
    }
    card_text = paths["cardv1"].read_text(encoding="utf-8")
    required_tokens = [
        "NOT_PROMOTION_ELIGIBLE",
        "pristine",
        "V4/Shadow/sermaye YOK",
        "rule_A_exclude_FIXED_HORIZON",
    ]
    missing_tokens = [token for token in required_tokens if token not in card_text]
    if (
        hash_mismatches
        or seal_mismatches
        or reused_mismatches
        or missing_tokens
        or not seal.get("signature")
    ):
        raise RuntimeError(
            "operator seal verification failed: "
            f"hashes={hash_mismatches}, seal={seal_mismatches}, "
            f"reused={reused_mismatches}, missing={missing_tokens}"
        )
    return {
        "status": "PASS",
        "actual_contract_hashes": actual,
        "sealed": seal,
        "required_tokens": required_tokens,
        "stamp": NOT_PROMOTION_ELIGIBLE,
    }


def oi_paths(data_root: Path, symbol: str) -> list[Path]:
    return sorted(
        (data_root / "open_interest" / f"symbol={symbol}").glob(
            "year=*/month=*/data.parquet"
        )
    )


def _read_parquet_files(paths: Iterable[Path], columns: list[str]) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for path in paths:
        available = set(pq.ParquetFile(path).schema_arrow.names)
        selected = [name for name in columns if name in available]
        frames.append(pq.ParquetFile(path).read(columns=selected).to_pandas())
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=columns)


def load_open_interest(data_root: Path, symbol: str) -> pd.DataFrame:
    frame = _read_parquet_files(
        oi_paths(data_root, symbol),
        ["timestamp", "open_interest", "open_interest_value", "symbol"],
    )
    if frame.empty:
        return pd.DataFrame(columns=["timestamp", "open_interest", "symbol"])
    frame["timestamp"] = pd.to_numeric(frame["timestamp"], errors="coerce")
    frame["open_interest"] = pd.to_numeric(frame["open_interest"], errors="coerce")
    frame = frame.dropna(subset=["timestamp", "open_interest"])
    frame = frame[frame["open_interest"] > 0].copy()
    frame["timestamp"] = frame["timestamp"].astype("int64")
    frame["open_interest"] = frame["open_interest"].astype("float64")
    frame["symbol"] = frame.get("symbol", symbol).astype(str)
    frame = frame[frame["timestamp"] < AUDIT_END_MS]
    return (
        frame.sort_values("timestamp")
        .drop_duplicates(["symbol", "timestamp"], keep="last")
        .reset_index(drop=True)
    )


def load_klines(data_root: Path, symbol: str, timeframe: str) -> pd.DataFrame:
    start = REGIME_START_MS if timeframe == "4h" else MEMBERSHIP_START_MS
    return load_reused_klines(
        data_root,
        symbol,
        timeframe,
        start_ms=start,
        end_exclusive_ms=DATA_AS_OF_EXCLUSIVE_MS,
    )


def load_funding(data_root: Path, symbol: str) -> pd.DataFrame:
    return load_reused_funding(
        data_root,
        symbol,
        end_exclusive_ms=DATA_AS_OF_EXCLUSIVE_MS,
    )


def list_symbols(data_root: Path) -> list[str]:
    oi_symbols = {
        path.name.split("=", 1)[-1]
        for path in (data_root / "open_interest").glob("symbol=*")
        if oi_paths(data_root, path.name.split("=", 1)[-1])
    }
    return sorted(set(list_kline_symbols(data_root)) & oi_symbols)


def split_for_time(decision_time_ms: int) -> str | None:
    if TRAIN_START_MS <= decision_time_ms < TRAIN_END_MS:
        return "train"
    if VALIDATION_START_MS <= decision_time_ms < VALIDATION_END_MS:
        return "validation"
    if AUDIT_START_MS <= decision_time_ms < AUDIT_END_MS:
        return "capacity_audit_only"
    return None


def build_dataset_manifest(
    root: Path,
    data_root: Path,
    seal: dict[str, Any],
    *,
    workers: int = 8,
) -> dict[str, Any]:
    files: list[Path] = []
    for timeframe in ("1h", "4h"):
        files.extend(
            (data_root / "klines").glob(
                f"symbol=*/timeframe={timeframe}/year=*/month=*/data.parquet"
            )
        )
    files.extend((data_root / "funding").glob("symbol=*/year=*/month=*/data.parquet"))
    files.extend(
        (data_root / "open_interest").glob("symbol=*/year=*/month=*/data.parquet")
    )
    comparator = root / FUNDING_COMPARATOR
    if not comparator.exists():
        raise RuntimeError(f"sealed funding comparator unavailable: {comparator}")
    files.append(comparator)
    files = sorted(set(files))
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        entries = list(pool.map(lambda path: _manifest_file(path, root), files))
    manifest = {
        "schema_version": "OIValidationDatasetManifestV1",
        "harness_version": HARNESS_VERSION,
        "strategy_id": STRATEGY_ID,
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "source": "data_lake/parquet/binance_um",
        "data_as_of_exclusive": utc_iso(DATA_AS_OF_EXCLUSIVE_MS),
        "candidate_window_end_exclusive": utc_iso(AUDIT_END_MS),
        "event_time_filter": (
            "OI period-end timestamp < candidate_window_end; "
            "kline close_time/funding timestamp < data_as_of_exclusive"
        ),
        "splits": {
            "train": [utc_iso(TRAIN_START_MS), utc_iso(TRAIN_END_MS)],
            "validation": [utc_iso(VALIDATION_START_MS), utc_iso(VALIDATION_END_MS)],
            "capacity_audit_only": [utc_iso(AUDIT_START_MS), utc_iso(AUDIT_END_MS)],
        },
        "normalization": {
            "OI": "open_interest qty float64; timestamp int64_ms; dedupe symbol+timestamp",
            "kline": "OHLCV float64; open/close_time int64_ms; dedupe symbol+timeframe+open_time",
            "funding": "funding_rate float64; timestamp int64_ms; dedupe symbol+timestamp",
        },
        "membership": ">=2160 distinct closed 1h bars at decision_time",
        "operator_seal": seal,
        "funding_comparator": {
            "path": FUNDING_COMPARATOR,
            "sha256": sha256_file(comparator),
        },
        "files": entries,
        "file_count": len(entries),
        "total_bytes": sum(item["size"] for item in entries),
    }
    manifest["manifest_payload_sha256"] = canonical_sha256(manifest)
    return manifest
