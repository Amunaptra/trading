from __future__ import annotations

import argparse
import calendar
import csv
import hashlib
import io
import json
import os
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .models import canonical_sha256


BASE_URL = "https://data.binance.vision/data/futures/um/monthly/fundingRate"
SCHEMA_VERSION = "OfficialFundingAcquisitionManifestV1"
EXPECTED_HEADER = ("calc_time", "funding_interval_hours", "last_funding_rate")
DEFAULT_SYMBOLS = (
    "ADAUSDT", "AVAXUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT",
    "ETHUSDT", "LINKUSDT", "SOLUSDT", "SUIUSDT", "XRPUSDT",
)


@dataclass(frozen=True)
class FundingZipAudit:
    csv_name: str
    row_count: int
    first_timestamp: int
    last_timestamp: int
    interval_hours: tuple[int, ...]


def month_range(start: str, end: str) -> list[str]:
    start_dt = datetime.strptime(start, "%Y-%m")
    end_dt = datetime.strptime(end, "%Y-%m")
    if end_dt < start_dt:
        raise ValueError("end month precedes start month")
    out: list[str] = []
    year, month = start_dt.year, start_dt.month
    while (year, month) <= (end_dt.year, end_dt.month):
        out.append(f"{year:04d}-{month:02d}")
        month = 1 if month == 12 else month + 1
        year = year + 1 if month == 1 else year
    return out


def archive_name(symbol: str, month: str) -> str:
    return f"{symbol}-fundingRate-{month}.zip"


def archive_url(symbol: str, month: str) -> str:
    return f"{BASE_URL}/{symbol}/{archive_name(symbol, month)}"


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def parse_checksum(payload: bytes, expected_name: str) -> str:
    text = payload.decode("utf-8").strip()
    parts = text.split()
    if len(parts) != 2 or parts[1].lstrip("*") != expected_name:
        raise ValueError(f"invalid checksum record for {expected_name}: {text!r}")
    digest = parts[0].lower()
    if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
        raise ValueError("checksum is not SHA-256")
    return digest


def _month_bounds_ms(month: str) -> tuple[int, int]:
    year, number = (int(value) for value in month.split("-"))
    start = datetime(year, number, 1, tzinfo=timezone.utc)
    last_day = calendar.monthrange(year, number)[1]
    end = datetime(year, number, last_day, 23, 59, 59, 999000, tzinfo=timezone.utc)
    return int(start.timestamp() * 1000), int(end.timestamp() * 1000)


def audit_funding_zip(payload: bytes, symbol: str, month: str) -> FundingZipAudit:
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        members = [item for item in archive.infolist() if not item.is_dir()]
        if len(members) != 1:
            raise ValueError(f"archive must contain exactly one CSV; found {len(members)}")
        member = members[0]
        expected_csv = archive_name(symbol, month).removesuffix(".zip") + ".csv"
        if member.filename != expected_csv or member.file_size <= 0:
            raise ValueError(f"unexpected or empty CSV member: {member.filename}")
        text = io.TextIOWrapper(archive.open(member), encoding="utf-8", newline="")
        reader = csv.DictReader(text)
        if tuple(reader.fieldnames or ()) != EXPECTED_HEADER:
            raise ValueError(f"unexpected funding header: {reader.fieldnames}")
        timestamps: list[int] = []
        intervals: set[int] = set()
        for row in reader:
            timestamp = int(row["calc_time"])
            interval = int(row["funding_interval_hours"])
            rate = float(row["last_funding_rate"])
            if interval not in {1, 2, 4, 8}:
                raise ValueError(f"unsupported funding interval: {interval}")
            if not (-0.10 < rate < 0.10):
                raise ValueError(f"implausible funding rate: {rate}")
            timestamps.append(timestamp)
            intervals.add(interval)
    if not timestamps:
        raise ValueError("funding CSV has no rows")
    if timestamps != sorted(timestamps) or len(timestamps) != len(set(timestamps)):
        raise ValueError("funding timestamps must be strictly ordered and unique")
    lower, upper = _month_bounds_ms(month)
    if timestamps[0] < lower or timestamps[-1] > upper:
        raise ValueError("funding timestamp falls outside archive month")
    return FundingZipAudit(
        csv_name=expected_csv,
        row_count=len(timestamps),
        first_timestamp=timestamps[0],
        last_timestamp=timestamps[-1],
        interval_hours=tuple(sorted(intervals)),
    )


def _request(
    url: str,
    *,
    method: str = "GET",
    timeout: float = 20.0,
    attempts: int = 4,
) -> tuple[int, bytes, dict[str, str]]:
    request = urllib.request.Request(url, method=method, headers={"User-Agent": "alpha-program-v1/1.0"})
    last_error = ""
    for attempt in range(1, max(1, attempts) + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                headers = {key.lower(): value for key, value in response.headers.items()}
                headers["x-attempts"] = str(attempt)
                return int(response.status), response.read(), headers
        except urllib.error.HTTPError as exc:
            headers = {key.lower(): value for key, value in exc.headers.items()}
            headers["x-attempts"] = str(attempt)
            if exc.code not in {408, 425, 429, 500, 502, 503, 504} or attempt >= attempts:
                return int(exc.code), b"", headers
            last_error = f"HTTP {exc.code}"
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = repr(exc)
            if attempt >= attempts:
                return 0, b"", {"x-attempts": str(attempt), "x-error": last_error}
        time.sleep(0.5 * (2 ** (attempt - 1)))
    return 0, b"", {"x-attempts": str(attempts), "x-error": last_error}


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".partial", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _acquire_one(raw_root: Path, symbol: str, month: str, execute: bool) -> dict[str, Any]:
    name = archive_name(symbol, month)
    url = archive_url(symbol, month)
    checksum_url = url + ".CHECKSUM"
    destination = raw_root / symbol / name
    entry: dict[str, Any] = {
        "symbol": symbol,
        "month": month,
        "url": url,
        "checksum_url": checksum_url,
        "relative_path": destination.relative_to(raw_root.parent.parent).as_posix(),
    }
    if not execute:
        status, _, headers = _request(url, method="HEAD")
        checksum_status, _, _ = _request(checksum_url, method="HEAD")
        entry.update(
            status="AVAILABLE" if status == 200 and checksum_status == 200 else "UNAVAILABLE",
            http_status=status,
            checksum_http_status=checksum_status,
            content_length=int(headers.get("content-length", "0") or 0),
            last_modified=headers.get("last-modified"),
        )
        return entry

    status, payload, headers = _request(url)
    checksum_status, checksum_payload, _ = _request(checksum_url)
    if status != 200 or checksum_status != 200:
        entry.update(status="DOWNLOAD_FAILED", http_status=status, checksum_http_status=checksum_status)
        return entry
    official_digest = parse_checksum(checksum_payload, name)
    actual_digest = sha256_bytes(payload)
    if actual_digest != official_digest:
        raise RuntimeError(f"official checksum mismatch for {name}")
    audit = audit_funding_zip(payload, symbol, month)
    if destination.exists():
        existing = destination.read_bytes()
        if sha256_bytes(existing) != actual_digest:
            raise RuntimeError(f"immutable destination hash mismatch: {destination}")
        write_status = "EXISTING_VERIFIED"
    else:
        _atomic_write(destination, payload)
        write_status = "DOWNLOADED"
    checksum_path = destination.with_name(destination.name + ".CHECKSUM")
    normalized_checksum = f"{official_digest}  {name}\n".encode("ascii")
    if checksum_path.exists() and checksum_path.read_bytes() != normalized_checksum:
        raise RuntimeError(f"immutable checksum file mismatch: {checksum_path}")
    if not checksum_path.exists():
        _atomic_write(checksum_path, normalized_checksum)
    entry.update(
        status=write_status,
        http_status=status,
        checksum_http_status=checksum_status,
        sha256=actual_digest,
        bytes=len(payload),
        last_modified=headers.get("last-modified"),
        row_count=audit.row_count,
        first_timestamp=audit.first_timestamp,
        last_timestamp=audit.last_timestamp,
        interval_hours=list(audit.interval_hours),
        csv_name=audit.csv_name,
    )
    return entry


def acquire(
    raw_root: Path,
    symbols: Iterable[str],
    months: Iterable[str],
    *,
    execute: bool,
    workers: int = 12,
) -> dict[str, Any]:
    started_at = datetime.now(timezone.utc).isoformat()
    tasks = [
        (symbol, month)
        for symbol in sorted(set(value.upper() for value in symbols))
        for month in months
    ]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        entries = list(pool.map(lambda task: _acquire_one(raw_root, task[0], task[1], execute), tasks))

    counts: dict[str, int] = {}
    for entry in entries:
        counts[entry["status"]] = counts.get(entry["status"], 0) + 1
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "mode": "execute" if execute else "dry_run",
        "started_at": started_at,
        "source": BASE_URL,
        "raw_root": str(raw_root),
        "entry_count": len(entries),
        "status_counts": dict(sorted(counts.items())),
        "entries": entries,
    }
    report["manifest_payload_sha256"] = canonical_sha256(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Acquire official Binance USD-M monthly funding archives")
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--start-month", default="2025-02")
    parser.add_argument("--end-month", default="2026-01")
    parser.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    symbols = [value.strip().upper() for value in args.symbols.split(",") if value.strip()]
    report = acquire(
        args.raw_root,
        symbols,
        month_range(args.start_month, args.end_month),
        execute=args.execute,
        workers=args.workers,
    )
    payload = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    _atomic_write(args.manifest, payload)
    print(json.dumps({
        "manifest": str(args.manifest),
        "mode": report["mode"],
        "entry_count": report["entry_count"],
        "status_counts": report["status_counts"],
        "manifest_payload_sha256": report["manifest_payload_sha256"],
    }, sort_keys=True))
    unavailable = report["status_counts"].get("UNAVAILABLE", 0) + report["status_counts"].get("DOWNLOAD_FAILED", 0)
    return 2 if unavailable else 0


if __name__ == "__main__":
    raise SystemExit(main())
