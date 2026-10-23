from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
import pyarrow.parquet as pq

from . import (
    DISCOVERY_AS_OF_EXCLUSIVE_MS,
    HARNESS_VERSION,
    MIN_MEMBERSHIP_1H_BARS,
    NOT_PROMOTION_ELIGIBLE,
    TIMEFRAMES,
    utc_iso,
)


KLINE_COLUMNS = [
    "open_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "close_time",
    "quote_volume",
    "trade_count",
    "taker_buy_quote",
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


@dataclass(frozen=True)
class ExplicitBounds:
    start_ms: int
    end_exclusive_ms: int

    def __post_init__(self) -> None:
        if self.start_ms >= self.end_exclusive_ms:
            raise ValueError("start_ms must be before end_exclusive_ms")
        if self.end_exclusive_ms > DISCOVERY_AS_OF_EXCLUSIVE_MS:
            raise ValueError("discovery read crosses the quarantined forward reserve")


@dataclass
class LoadedFrame:
    frame: pd.DataFrame
    input_rows: int
    duplicate_rows: int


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


def is_stablecoin_pair(symbol: str) -> bool:
    return not symbol.endswith("USDT") or symbol[:-4] in STABLE_BASES


def kline_paths(data_root: Path, symbol: str, timeframe: str) -> list[Path]:
    if timeframe not in TIMEFRAMES:
        raise ValueError(f"unsupported timeframe: {timeframe}")
    return sorted(
        (data_root / "klines" / f"symbol={symbol}" / f"timeframe={timeframe}").glob(
            "year=*/month=*/data.parquet"
        )
    )


def funding_paths(data_root: Path, symbol: str) -> list[Path]:
    return sorted(
        (data_root / "funding" / f"symbol={symbol}").glob(
            "year=*/month=*/data.parquet"
        )
    )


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
        selected = [column for column in columns if column in available]
        frames.append(pq.ParquetFile(path).read(columns=selected).to_pandas())
    if not frames:
        return pd.DataFrame(columns=columns)
    return pd.concat(frames, ignore_index=True)


def load_klines(
    data_root: Path,
    symbol: str,
    timeframe: str,
    bounds: ExplicitBounds,
) -> LoadedFrame:
    frame = _read_parquet_files(
        kline_paths(data_root, symbol, timeframe),
        KLINE_COLUMNS,
    )
    input_rows = len(frame)
    if frame.empty:
        return LoadedFrame(frame, input_rows, 0)
    for column in (
        "open",
        "high",
        "low",
        "close",
        "volume",
        "quote_volume",
        "trade_count",
        "taker_buy_quote",
    ):
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype("float64")
    frame["open_time"] = pd.to_numeric(frame["open_time"], errors="coerce").astype("int64")
    frame["close_time"] = pd.to_numeric(frame["close_time"], errors="coerce").astype("int64")
    frame["symbol"] = frame.get("symbol", symbol).astype(str)
    frame["timeframe"] = frame.get("timeframe", timeframe).astype(str)
    frame = frame[
        (frame["open_time"] >= bounds.start_ms)
        & (frame["open_time"] < bounds.end_exclusive_ms)
        & (frame["close_time"] < bounds.end_exclusive_ms)
    ].sort_values(["open_time", "close_time"])
    duplicate_rows = int(frame.duplicated(["symbol", "timeframe", "open_time"]).sum())
    frame = frame.drop_duplicates(
        ["symbol", "timeframe", "open_time"], keep="last"
    ).reset_index(drop=True)
    return LoadedFrame(frame, input_rows, duplicate_rows)


def load_funding(
    data_root: Path,
    symbol: str,
    bounds: ExplicitBounds,
) -> LoadedFrame:
    frame = _read_parquet_files(
        funding_paths(data_root, symbol),
        ["timestamp", "funding_rate", "symbol"],
    )
    input_rows = len(frame)
    if frame.empty:
        return LoadedFrame(frame, input_rows, 0)
    frame["timestamp"] = pd.to_numeric(frame["timestamp"], errors="coerce")
    frame["funding_rate"] = pd.to_numeric(frame["funding_rate"], errors="coerce")
    frame = frame.dropna(subset=["timestamp", "funding_rate"]).copy()
    frame["timestamp"] = frame["timestamp"].astype("int64")
    frame["funding_rate"] = frame["funding_rate"].astype("float64")
    frame["symbol"] = frame.get("symbol", symbol).astype(str)
    frame = frame[
        (frame["timestamp"] >= bounds.start_ms)
        & (frame["timestamp"] < bounds.end_exclusive_ms)
    ].sort_values("timestamp")
    duplicate_rows = int(frame.duplicated(["symbol", "timestamp"]).sum())
    frame = frame.drop_duplicates(["symbol", "timestamp"], keep="last").reset_index(
        drop=True
    )
    return LoadedFrame(frame, input_rows, duplicate_rows)


def load_open_interest(
    data_root: Path,
    symbol: str,
    bounds: ExplicitBounds,
) -> LoadedFrame:
    frame = _read_parquet_files(
        oi_paths(data_root, symbol),
        ["timestamp", "open_interest", "open_interest_value", "symbol"],
    )
    input_rows = len(frame)
    if frame.empty:
        return LoadedFrame(frame, input_rows, 0)
    frame["timestamp"] = pd.to_numeric(frame["timestamp"], errors="coerce")
    frame["open_interest"] = pd.to_numeric(frame["open_interest"], errors="coerce")
    frame = frame.dropna(subset=["timestamp", "open_interest"])
    frame = frame[frame["open_interest"] > 0].copy()
    frame["timestamp"] = frame["timestamp"].astype("int64")
    frame["open_interest"] = frame["open_interest"].astype("float64")
    frame["symbol"] = frame.get("symbol", symbol).astype(str)
    frame = frame[
        (frame["timestamp"] >= bounds.start_ms)
        & (frame["timestamp"] < bounds.end_exclusive_ms)
    ].sort_values("timestamp")
    duplicate_rows = int(frame.duplicated(["symbol", "timestamp"]).sum())
    frame = frame.drop_duplicates(["symbol", "timestamp"], keep="last").reset_index(
        drop=True
    )
    return LoadedFrame(frame, input_rows, duplicate_rows)


def list_symbols(data_root: Path, required_timeframes: tuple[str, ...]) -> list[str]:
    symbols: list[str] = []
    for path in (data_root / "klines").glob("symbol=*"):
        symbol = path.name.split("=", 1)[-1]
        if is_stablecoin_pair(symbol):
            continue
        if all(kline_paths(data_root, symbol, timeframe) for timeframe in required_timeframes):
            symbols.append(symbol)
    return sorted(symbols)


def first_membership_decision_time(one_hour: pd.DataFrame) -> int | None:
    if len(one_hour) < MIN_MEMBERSHIP_1H_BARS:
        return None
    ordered = one_hour.sort_values("close_time").drop_duplicates("open_time")
    if len(ordered) < MIN_MEMBERSHIP_1H_BARS:
        return None
    return int(ordered.iloc[MIN_MEMBERSHIP_1H_BARS - 1]["close_time"])


def build_manifest(
    root: Path,
    data_root: Path,
    bounds: ExplicitBounds,
    files: Iterable[Path],
) -> dict[str, Any]:
    entries = []
    for path in sorted(set(files)):
        stat = path.stat()
        entries.append(
            {
                "path": path.relative_to(root).as_posix(),
                "size": stat.st_size,
                "sha256": sha256_file(path),
            }
        )
    manifest = {
        "schema_version": "AlphaDiscoveryDatasetManifestV1",
        "harness_version": HARNESS_VERSION,
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "source": "data_lake/parquet/binance_um",
        "start": utc_iso(bounds.start_ms),
        "as_of_exclusive": utc_iso(bounds.end_exclusive_ms),
        "forward_reserve_start": utc_iso(DISCOVERY_AS_OF_EXCLUSIVE_MS),
        "explicit_bounds_required": True,
        "files": entries,
        "file_count": len(entries),
        "total_bytes": sum(entry["size"] for entry in entries),
    }
    manifest["manifest_payload_sha256"] = canonical_sha256(manifest)
    return manifest
