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
from .acquire_official_klines import BASE_URL, EXPECTED_HEADER, archive_name
from .models import canonical_sha256


TIMEFRAME = "15m"
INTERVAL_MS = 900_000


def audit_15m_zip(payload: bytes, symbol: str, month: str) -> dict[str, Any]:
    name = archive_name(symbol, TIMEFRAME, month)
    expected_csv = name.removesuffix(".zip") + ".csv"
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        members = [item for item in archive.infolist() if not item.is_dir()]
        if len(members) != 1 or members[0].filename != expected_csv or members[0].file_size <= 0:
            raise ValueError("15m archive must contain exactly its non-empty canonical CSV")
        reader = csv.DictReader(io.TextIOWrapper(archive.open(members[0]), encoding="utf-8", newline=""))
        if tuple(reader.fieldnames or ()) != EXPECTED_HEADER:
            raise ValueError(f"unexpected 15m header: {reader.fieldnames}")
        opens: list[int] = []
        closes: list[int] = []
        for row in reader:
            open_time = int(row["open_time"])
            close_time = int(row["close_time"])
            prices = [float(row[key]) for key in ("open", "high", "low", "close")]
            quote_volume = float(row["quote_volume"])
            taker_buy_quote = float(row["taker_buy_quote_volume"])
            count = int(row["count"])
            if min(prices) <= 0.0 or prices[2] > prices[1]:
                raise ValueError("invalid 15m OHLC")
            if quote_volume < 0.0 or taker_buy_quote < 0.0 or taker_buy_quote > quote_volume or count < 0:
                raise ValueError("invalid 15m flow proxy fields")
            if close_time != open_time + INTERVAL_MS - 1:
                raise ValueError("invalid 15m close_time")
            opens.append(open_time)
            closes.append(close_time)
    year, number = (int(value) for value in month.split("-"))
    expected_rows = calendar.monthrange(year, number)[1] * 24 * 4
    if len(opens) != expected_rows:
        raise ValueError(f"incomplete 15m calendar month: {len(opens)} != {expected_rows}")
    if any(right - left != INTERVAL_MS for left, right in zip(opens, opens[1:])):
        raise ValueError("non-contiguous or unordered 15m archive")
    first_expected = int(datetime(year, number, 1, tzinfo=timezone.utc).timestamp() * 1000)
    if opens[0] != first_expected:
        raise ValueError("15m archive does not start at UTC month boundary")
    return {
        "csv_name": expected_csv,
        "row_count": len(opens),
        "first_open_time": opens[0],
        "last_close_time": closes[-1],
        "flow_proxy_fields": ["quote_volume", "count", "taker_buy_volume", "taker_buy_quote_volume"],
    }


def _one(raw_root: Path, symbol: str, month: str, write_sidecars: bool) -> dict[str, Any]:
    name = archive_name(symbol, TIMEFRAME, month)
    path = raw_root / symbol / TIMEFRAME / name
    url = f"{BASE_URL}/{symbol}/{TIMEFRAME}/{name}"
    entry: dict[str, Any] = {
        "symbol": symbol,
        "timeframe": TIMEFRAME,
        "month": month,
        "path": path.as_posix(),
        "url": url,
        "checksum_url": url + ".CHECKSUM",
    }
    if not path.exists():
        return {**entry, "status": "MISSING_LOCAL_ARCHIVE"}
    checksum_status, checksum_payload, headers = _request(url + ".CHECKSUM")
    if checksum_status != 200:
        return {
            **entry,
            "status": "CHECKSUM_FETCH_FAILED",
            "checksum_http_status": checksum_status,
            "request_attempts": headers.get("x-attempts"),
        }
    official = parse_checksum(checksum_payload, name)
    payload = path.read_bytes()
    actual = sha256_bytes(payload)
    if actual != official:
        return {**entry, "status": "CHECKSUM_MISMATCH", "official_sha256": official, "actual_sha256": actual}
    audit = audit_15m_zip(payload, symbol, month)
    sidecar = path.with_name(path.name + ".CHECKSUM")
    normalized = f"{official}  {name}\n".encode("ascii")
    if sidecar.exists() and sidecar.read_bytes() != normalized:
        raise RuntimeError(f"immutable checksum sidecar mismatch: {sidecar}")
    sidecar_status = "EXISTING_VERIFIED"
    if not sidecar.exists():
        sidecar_status = "MISSING_NOT_WRITTEN"
        if write_sidecars:
            _atomic_write(sidecar, normalized)
            sidecar_status = "WRITTEN"
    return {
        **entry,
        "status": "VERIFIED",
        "checksum_http_status": checksum_status,
        "request_attempts": headers.get("x-attempts"),
        "sha256": actual,
        "bytes": len(payload),
        "sidecar_status": sidecar_status,
        **audit,
    }


def audit_existing(
    raw_root: Path,
    symbols: Iterable[str],
    months: Iterable[str],
    *,
    write_sidecars: bool,
    workers: int = 10,
) -> dict[str, Any]:
    tasks = [(symbol, month) for symbol in sorted(set(symbols)) for month in months]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        entries = list(pool.map(lambda task: _one(raw_root, task[0], task[1], write_sidecars), tasks))
    counts: dict[str, int] = {}
    sidecars: dict[str, int] = {}
    for entry in entries:
        counts[entry["status"]] = counts.get(entry["status"], 0) + 1
        if "sidecar_status" in entry:
            sidecars[entry["sidecar_status"]] = sidecars.get(entry["sidecar_status"], 0) + 1
    report: dict[str, Any] = {
        "schema_version": "Official15mKlineExistingAuditV1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": f"{BASE_URL}/<symbol>/{TIMEFRAME}",
        "mode": "verify_and_write_sidecars" if write_sidecars else "verify_only",
        "runtime_authority": "NONE",
        "entry_count": len(entries),
        "status_counts": dict(sorted(counts.items())),
        "sidecar_status_counts": dict(sorted(sidecars.items())),
        "entries": entries,
    }
    report["manifest_payload_sha256"] = canonical_sha256(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify existing official core-10 USD-M 15m archives")
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--start-month", default="2025-02")
    parser.add_argument("--end-month", default="2025-12")
    parser.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--write-sidecars", action="store_true")
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    report = audit_existing(
        args.raw_root,
        [item.strip().upper() for item in args.symbols.split(",") if item.strip()],
        month_range(args.start_month, args.end_month),
        write_sidecars=args.write_sidecars,
        workers=args.workers,
    )
    _atomic_write(args.manifest, json.dumps(report, indent=2, sort_keys=True).encode() + b"\n")
    print(json.dumps({
        "manifest": str(args.manifest),
        "entry_count": report["entry_count"],
        "status_counts": report["status_counts"],
        "sidecar_status_counts": report["sidecar_status_counts"],
        "manifest_payload_sha256": report["manifest_payload_sha256"],
    }, sort_keys=True))
    return 0 if report["status_counts"] == {"VERIFIED": report["entry_count"]} else 2


if __name__ == "__main__":
    raise SystemExit(main())
