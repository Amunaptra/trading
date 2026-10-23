from __future__ import annotations

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from . import HARNESS_VERSION, NOT_PROMOTION_ELIGIBLE


EXPECTED_HASHES = {
    "specv2": "c3d0fdd3f2066046163c712b7a3bfa6518254b462a66b6b6a42de7a064753e97",
    "marketregimev1": "767e61360ff2a7eaca4cb2a5c338ce75f10bd824017dd0f58c845659b7c4c2af",
    "costmodelv1": "27c971b8dafff3580082eab0a89c1cf5f4bd84f888c266c58167b36e09d81359",
    "cardv2_pre_seal": "b54b4e86d72e7c61a5d24de93e82965784a0352e405271cc115db09cea1a8a7f",
}

CONTRACT_PATHS = {
    "specv2": "docs/arch/hypotheses/trend_continuation_pullback_v1/HypothesisSpecV2.yaml",
    "marketregimev1": "docs/arch/contracts/MarketRegimeV1.yaml",
    "costmodelv1": "docs/arch/contracts/CostModelV1.yaml",
    "cardv2": "docs/arch/hypotheses/trend_continuation_pullback_v1/FalsifiabilityCardV2.yaml",
}

DATA_START_MS = int(datetime(2026, 2, 11, tzinfo=timezone.utc).timestamp() * 1000)
AS_OF_EXCLUSIVE_MS = int(datetime(2026, 7, 24, tzinfo=timezone.utc).timestamp() * 1000)
TRAIN_START_MS = DATA_START_MS
TRAIN_END_MS = int(datetime(2026, 5, 20, tzinfo=timezone.utc).timestamp() * 1000)
VALIDATION_START_MS = TRAIN_END_MS
VALIDATION_END_MS = int(datetime(2026, 6, 17, tzinfo=timezone.utc).timestamp() * 1000)
AUDIT_START_MS = int(datetime(2026, 6, 20, tzinfo=timezone.utc).timestamp() * 1000)
AUDIT_END_MS = AS_OF_EXCLUSIVE_MS

KLINE_COLUMNS = [
    "open_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "close_time",
    "symbol",
    "timeframe",
]

STABLE_BASES = {
    "BUSD",
    "DAI",
    "FDUSD",
    "TUSD",
    "USDC",
    "USDD",
    "USDE",
    "USD1",
    "USDP",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def utc_iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def _sealed_value(card_text: str, key: str) -> str | None:
    match = re.search(rf"^\s*{re.escape(key)}:\s*([^\s#]+)", card_text, flags=re.MULTILINE)
    return match.group(1).strip("\"'") if match else None


def verify_operator_seal(root: Path) -> dict[str, Any]:
    actual = {
        key: sha256_file(root / rel)
        for key, rel in CONTRACT_PATHS.items()
        if key != "cardv2"
    }
    mismatches = {
        key: {"expected": EXPECTED_HASHES[key], "actual": actual[key]}
        for key in actual
        if actual[key] != EXPECTED_HASHES[key]
    }
    card_path = root / CONTRACT_PATHS["cardv2"]
    card_text = card_path.read_text(encoding="utf-8")
    sealed = {
        "specv2": _sealed_value(card_text, "specv2_sha256"),
        "marketregimev1": _sealed_value(card_text, "marketregimev1_sha256"),
        "costmodelv1": _sealed_value(card_text, "costmodelv1_sha256"),
        "cardv2_pre_seal": _sealed_value(card_text, "cardv2_sha256"),
        "funding_rule": _sealed_value(card_text, "funding_rule_frozen"),
        "signature": _sealed_value(card_text, "signature"),
    }
    expected_seal = {
        **EXPECTED_HASHES,
        "funding_rule": "rule_A_exclude_FIXED_HORIZON",
    }
    seal_mismatches = {
        key: {"expected": value, "actual": sealed.get(key)}
        for key, value in expected_seal.items()
        if sealed.get(key) != value
    }
    required_tokens = [
        "verdict: PASS_VALIDATION_ONLY",
        "promotion_eligibility: NOT_PROMOTION_ELIGIBLE",
        "validation_only_measurement_harness",
        "V4/shadow/sermaye YOK",
    ]
    missing_tokens = [token for token in required_tokens if token not in card_text]
    ok = not mismatches and not seal_mismatches and not missing_tokens and bool(sealed["signature"])
    if not ok:
        raise RuntimeError(
            f"operator seal verification failed: hashes={mismatches}, "
            f"seal={seal_mismatches}, missing={missing_tokens}"
        )
    return {
        "status": "PASS",
        "actual_contract_hashes": actual,
        "actual_card_sha256": sha256_file(card_path),
        "sealed": sealed,
        "required_tokens": required_tokens,
        "stamp": NOT_PROMOTION_ELIGIBLE,
    }


def is_stablecoin_pair(symbol: str) -> bool:
    if not symbol.endswith("USDT"):
        return True
    return symbol[:-4] in STABLE_BASES


def symbol_paths(data_root: Path, symbol: str, timeframe: str) -> list[Path]:
    base = data_root / "klines" / f"symbol={symbol}" / f"timeframe={timeframe}"
    return sorted(base.glob("year=*/month=*/data.parquet"))


def funding_paths(data_root: Path, symbol: str) -> list[Path]:
    return sorted((data_root / "funding" / f"symbol={symbol}").glob("year=*/month=*/data.parquet"))


def list_symbols(data_root: Path) -> list[str]:
    symbols = []
    for path in (data_root / "klines").glob("symbol=*"):
        symbol = path.name.split("=", 1)[-1]
        if symbol_paths(data_root, symbol, "1h") and symbol_paths(data_root, symbol, "4h"):
            symbols.append(symbol)
    return sorted(symbols)


def _read_parquet_files(paths: Iterable[Path], columns: list[str]) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for path in paths:
        available = set(pq.ParquetFile(path).schema_arrow.names)
        selected = [name for name in columns if name in available]
        frame = pq.ParquetFile(path).read(columns=selected).to_pandas()
        frames.append(frame)
    if not frames:
        return pd.DataFrame(columns=columns)
    return pd.concat(frames, ignore_index=True)


def load_klines(
    data_root: Path,
    symbol: str,
    timeframe: str,
    *,
    start_ms: int = DATA_START_MS,
    end_exclusive_ms: int = AS_OF_EXCLUSIVE_MS,
) -> pd.DataFrame:
    frame = _read_parquet_files(symbol_paths(data_root, symbol, timeframe), KLINE_COLUMNS)
    if frame.empty:
        return frame
    for name in ["open", "high", "low", "close", "volume"]:
        frame[name] = pd.to_numeric(frame[name], errors="coerce").astype("float64")
    for name in ["open_time", "close_time"]:
        frame[name] = pd.to_numeric(frame[name], errors="coerce").astype("int64")
    frame["symbol"] = frame.get("symbol", symbol).astype(str)
    frame["timeframe"] = frame.get("timeframe", timeframe).astype(str)
    frame = frame[
        (frame["open_time"] >= start_ms)
        & (frame["open_time"] < end_exclusive_ms)
        & (frame["close_time"] < end_exclusive_ms)
    ]
    frame = frame.sort_values(["open_time", "close_time"]).drop_duplicates(
        ["symbol", "timeframe", "open_time"], keep="last"
    )
    return frame.reset_index(drop=True)


def load_funding(
    data_root: Path,
    symbol: str,
    *,
    end_exclusive_ms: int = AS_OF_EXCLUSIVE_MS,
) -> pd.DataFrame:
    frame = _read_parquet_files(
        funding_paths(data_root, symbol),
        ["timestamp", "funding_rate", "symbol"],
    )
    if frame.empty:
        return pd.DataFrame(columns=["timestamp", "funding_rate", "symbol"])
    frame["timestamp"] = pd.to_numeric(frame["timestamp"], errors="coerce").astype("int64")
    frame["funding_rate"] = pd.to_numeric(frame["funding_rate"], errors="coerce").astype("float64")
    frame["symbol"] = frame.get("symbol", symbol).astype(str)
    frame = frame[frame["timestamp"] < end_exclusive_ms]
    return (
        frame.sort_values("timestamp")
        .drop_duplicates(["symbol", "timestamp"], keep="last")
        .reset_index(drop=True)
    )


def has_regular_bars(open_times: np.ndarray, expected_step_ms: int) -> bool:
    if len(open_times) < 2:
        return True
    return bool(np.all(np.diff(open_times.astype("int64")) == expected_step_ms))


def split_for_time(open_time_ms: int) -> str | None:
    if VALIDATION_START_MS <= open_time_ms < VALIDATION_END_MS:
        return "validation"
    if AUDIT_START_MS <= open_time_ms < AUDIT_END_MS:
        return "capacity_audit_only"
    return None


def _manifest_file(path: Path, root: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "path": path.relative_to(root).as_posix(),
        "size": stat.st_size,
        "sha256": sha256_file(path),
    }


def build_dataset_manifest(
    root: Path,
    data_root: Path,
    seal: dict[str, Any],
    *,
    workers: int = 8,
    harness_version: str = HARNESS_VERSION,
    strategy_id: str | None = None,
) -> dict[str, Any]:
    files: list[Path] = []
    for timeframe in ("1h", "4h"):
        files.extend((data_root / "klines").glob(f"symbol=*/timeframe={timeframe}/year=2026/month=*/data.parquet"))
    files.extend((data_root / "funding").glob("symbol=*/year=2026/month=*/data.parquet"))
    files = sorted(set(files))
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        entries = list(pool.map(lambda path: _manifest_file(path, root), files))
    manifest = {
        "schema_version": "ValidationDatasetManifestV1",
        "harness_version": harness_version,
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "source": "data_lake/parquet/binance_um",
        "as_of_exclusive": utc_iso(AS_OF_EXCLUSIVE_MS),
        "event_time_filter": "kline close_time < as_of_exclusive; funding timestamp < as_of_exclusive",
        "normalization": {
            "open_time": "int64_ms",
            "close_time": "int64_ms",
            "ohlcv": "float64",
            "dedupe_key": ["symbol", "timeframe", "open_time"],
        },
        "membership": ">=2160 distinct closed 1h bars at decision_time",
        "operator_seal": seal,
        "files": entries,
        "file_count": len(entries),
        "total_bytes": sum(item["size"] for item in entries),
    }
    if strategy_id is not None:
        manifest["strategy_id"] = strategy_id
    manifest["manifest_payload_sha256"] = canonical_sha256(manifest)
    return manifest
