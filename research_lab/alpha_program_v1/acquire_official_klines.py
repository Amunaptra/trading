from __future__ import annotations

import argparse
import calendar
import csv
import io
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .acquire_official_funding import (
    DEFAULT_SYMBOLS,
    _atomic_write,
    _request,
    month_range,
    parse_checksum,
    sha256_bytes,
)
from .models import canonical_sha256


BASE_URL = "https://data.binance.vision/data/futures/um/monthly/klines"
EXPECTED_HEADER = (
    "open_time", "open", "high", "low", "close", "volume", "close_time",
    "quote_volume", "count", "taker_buy_volume", "taker_buy_quote_volume", "ignore",
)


def archive_name(symbol: str, timeframe: str, month: str) -> str:
    return f"{symbol}-{timeframe}-{month}.zip"


def audit_kline_zip(payload: bytes, symbol: str, timeframe: str, month: str) -> dict[str, Any]:
    if timeframe != "1h":
        raise ValueError("Alpha Program V1 monthly acquisition currently owns only 1h")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        members = [item for item in archive.infolist() if not item.is_dir()]
        if len(members) != 1:
            raise ValueError("kline archive must contain exactly one CSV")
        expected_csv = archive_name(symbol, timeframe, month).removesuffix(".zip") + ".csv"
        if members[0].filename != expected_csv or members[0].file_size <= 0:
            raise ValueError(f"unexpected or empty kline CSV: {members[0].filename}")
        text = io.TextIOWrapper(archive.open(members[0]), encoding="utf-8", newline="")
        reader = csv.DictReader(text)
        if tuple(reader.fieldnames or ()) != EXPECTED_HEADER:
            raise ValueError(f"unexpected kline header: {reader.fieldnames}")
        opens: list[int] = []
        closes: list[int] = []
        for row in reader:
            open_time = int(row["open_time"])
            close_time = int(row["close_time"])
            prices = [float(row[name]) for name in ("open", "high", "low", "close")]
            if min(prices) <= 0 or prices[2] > prices[1]:
                raise ValueError("invalid OHLC")
            if close_time != open_time + 3_600_000 - 1:
                raise ValueError("invalid 1h close_time")
            opens.append(open_time)
            closes.append(close_time)
    year, number = (int(value) for value in month.split("-"))
    expected_rows = calendar.monthrange(year, number)[1] * 24
    if len(opens) != expected_rows:
        raise ValueError(f"incomplete calendar month: {len(opens)} != {expected_rows}")
    if any(right - left != 3_600_000 for left, right in zip(opens, opens[1:])):
        raise ValueError("non-contiguous or unordered 1h kline archive")
    month_start = int(datetime(year, number, 1, tzinfo=timezone.utc).timestamp() * 1000)
    if opens[0] != month_start:
        raise ValueError("monthly kline does not start at month boundary")
    return {
        "csv_name": expected_csv,
        "row_count": len(opens),
        "first_open_time": opens[0],
        "last_close_time": closes[-1],
    }


def _one(raw_root: Path, symbol: str, timeframe: str, month: str, execute: bool) -> dict[str, Any]:
    name = archive_name(symbol, timeframe, month)
    url = f"{BASE_URL}/{symbol}/{timeframe}/{name}"
    destination = raw_root / symbol / timeframe / name
    entry: dict[str, Any] = {
        "symbol": symbol,
        "timeframe": timeframe,
        "month": month,
        "url": url,
        "checksum_url": url + ".CHECKSUM",
        "relative_path": destination.relative_to(raw_root.parent.parent).as_posix(),
    }
    if not execute:
        status, _, headers = _request(url, method="HEAD")
        checksum_status, _, _ = _request(url + ".CHECKSUM", method="HEAD")
        entry.update(
            status="AVAILABLE" if status == 200 and checksum_status == 200 else "UNAVAILABLE",
            http_status=status,
            checksum_http_status=checksum_status,
            content_length=int(headers.get("content-length", "0") or 0),
            last_modified=headers.get("last-modified"),
        )
        return entry
    status, payload, headers = _request(url)
    checksum_status, checksum_payload, _ = _request(url + ".CHECKSUM")
    if status != 200 or checksum_status != 200:
        entry.update(status="DOWNLOAD_FAILED", http_status=status, checksum_http_status=checksum_status)
        return entry
    official = parse_checksum(checksum_payload, name)
    actual = sha256_bytes(payload)
    if actual != official:
        raise RuntimeError(f"official checksum mismatch: {name}")
    audit = audit_kline_zip(payload, symbol, timeframe, month)
    if destination.exists():
        if sha256_bytes(destination.read_bytes()) != actual:
            raise RuntimeError(f"immutable destination mismatch: {destination}")
        write_status = "EXISTING_VERIFIED"
    else:
        _atomic_write(destination, payload)
        write_status = "DOWNLOADED"
    checksum = destination.with_name(destination.name + ".CHECKSUM")
    normalized = f"{official}  {name}\n".encode("ascii")
    if checksum.exists() and checksum.read_bytes() != normalized:
        raise RuntimeError(f"immutable checksum mismatch: {checksum}")
    if not checksum.exists():
        _atomic_write(checksum, normalized)
    entry.update(
        status=write_status,
        http_status=status,
        checksum_http_status=checksum_status,
        sha256=actual,
        bytes=len(payload),
        last_modified=headers.get("last-modified"),
        **audit,
    )
    return entry


def acquire(
    raw_root: Path,
    symbols: Iterable[str],
    months: Iterable[str],
    *,
    execute: bool,
    workers: int = 10,
) -> dict[str, Any]:
    tasks = [(symbol, month) for symbol in sorted(set(symbols)) for month in months]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        entries = list(pool.map(lambda task: _one(raw_root, task[0], "1h", task[1], execute), tasks))
    counts: dict[str, int] = {}
    for entry in entries:
        counts[entry["status"]] = counts.get(entry["status"], 0) + 1
    report: dict[str, Any] = {
        "schema_version": "OfficialKlineAcquisitionManifestV1",
        "mode": "execute" if execute else "dry_run",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "source": BASE_URL,
        "entry_count": len(entries),
        "status_counts": dict(sorted(counts.items())),
        "entries": entries,
    }
    report["manifest_payload_sha256"] = canonical_sha256(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--start-month", default="2026-02")
    parser.add_argument("--end-month", default="2026-02")
    parser.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    report = acquire(
        args.raw_root,
        [item.strip().upper() for item in args.symbols.split(",") if item.strip()],
        month_range(args.start_month, args.end_month),
        execute=args.execute,
        workers=args.workers,
    )
    _atomic_write(args.manifest, json.dumps(report, indent=2, sort_keys=True).encode() + b"\n")
    print(json.dumps({
        "manifest": str(args.manifest),
        "entry_count": report["entry_count"],
        "status_counts": report["status_counts"],
        "manifest_payload_sha256": report["manifest_payload_sha256"],
    }, sort_keys=True))
    return 2 if report["status_counts"].get("UNAVAILABLE", 0) or report["status_counts"].get("DOWNLOAD_FAILED", 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
