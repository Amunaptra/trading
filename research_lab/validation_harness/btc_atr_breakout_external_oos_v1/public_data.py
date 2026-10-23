from __future__ import annotations

import hashlib
import io
import urllib.error
import urllib.request
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pandas as pd


BASE = "https://data.binance.vision/data/futures/um"
COLUMNS = [
    "open_time", "open", "high", "low", "close", "volume", "close_time",
    "quote_volume", "trade_count", "taker_base", "taker_quote", "ignore",
]


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "trading-validation/1.0"})
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.read()


def _cache_archive(cache: Path, relative: str) -> tuple[Path, dict]:
    target = cache / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    url = f"{BASE}/{relative}"
    checksum_url = url + ".CHECKSUM"
    checksum_text = _download(checksum_url).decode("ascii").strip()
    expected = checksum_text.split()[0].lower()
    if len(expected) != 64:
        raise ValueError(f"invalid checksum for {url}: {checksum_text!r}")
    if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest() != expected:
        payload = _download(url)
        actual = hashlib.sha256(payload).hexdigest()
        if actual != expected:
            raise ValueError(f"checksum mismatch for {url}: {actual} != {expected}")
        target.write_bytes(payload)
    actual = hashlib.sha256(target.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f"cached checksum mismatch for {target}")
    return target, {"relative": relative, "sha256": actual, "bytes": target.stat().st_size}


def _month_iter(start: date, end: date):
    current = date(start.year, start.month, 1)
    while current < end:
        next_month = date(current.year + (current.month == 12), 1 if current.month == 12 else current.month + 1, 1)
        yield current, next_month
        current = next_month


def _archive_plan(timeframe: str, start: date, end: date) -> list[str]:
    plan: list[str] = []
    for month, next_month in _month_iter(start, end):
        covered_start = max(start, month)
        covered_end = min(end, next_month)
        if covered_start == month and covered_end == next_month:
            name = f"BTCUSDT-{timeframe}-{month:%Y-%m}.zip"
            plan.append(f"monthly/klines/BTCUSDT/{timeframe}/{name}")
        else:
            current = covered_start
            while current < covered_end:
                name = f"BTCUSDT-{timeframe}-{current:%Y-%m-%d}.zip"
                plan.append(f"daily/klines/BTCUSDT/{timeframe}/{name}")
                current += timedelta(days=1)
    return plan


def _read_archive(path: Path) -> pd.DataFrame:
    with zipfile.ZipFile(path) as archive:
        members = [name for name in archive.namelist() if name.endswith(".csv")]
        if len(members) != 1:
            raise ValueError(f"expected one CSV in {path}, got {members}")
        payload = archive.read(members[0])
    frame = pd.read_csv(io.BytesIO(payload), header=None, names=COLUMNS, low_memory=False)
    numeric_open = pd.to_numeric(frame["open_time"], errors="coerce")
    frame = frame.loc[numeric_open.notna()].copy()
    frame["open_time"] = numeric_open.loc[numeric_open.notna()].astype("int64")
    frame["close_time"] = pd.to_numeric(frame["close_time"], errors="raise").astype("int64")
    for col in ["open", "high", "low", "close", "volume"]:
        frame[col] = pd.to_numeric(frame[col], errors="raise").astype(float)
    return frame[["open_time", "close_time", "open", "high", "low", "close", "volume"]]


def load_public_oos(cache: Path, timeframe: str) -> tuple[pd.DataFrame, list[dict]]:
    start = date(2024, 8, 23)
    end = date(2026, 8, 2)
    frames: list[pd.DataFrame] = []
    manifest: list[dict] = []
    for relative in _archive_plan(timeframe, start, end):
        try:
            path, row = _cache_archive(cache, relative)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"required Binance Vision archive unavailable: {relative} ({exc.code})") from exc
        frames.append(_read_archive(path))
        manifest.append(row)
    frame = pd.concat(frames, ignore_index=True).sort_values("open_time").drop_duplicates("open_time", keep="last")
    start_ms = int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    end_ms = int(pd.Timestamp(end, tz="UTC").timestamp() * 1000)
    frame = frame.loc[(frame["open_time"] >= start_ms) & (frame["open_time"] < end_ms)].reset_index(drop=True)
    expected_step = 300_000 if timeframe == "5m" else 900_000
    gaps = frame["open_time"].diff().dropna()
    gap_count = int((gaps != expected_step).sum())
    if gap_count:
        raise ValueError(f"Binance Vision {timeframe} has {gap_count} timestamp gaps")
    frame.attrs.update({
        "timeframe": timeframe,
        "source_files": len(manifest),
        "gap_count": 0,
        "discarded_rows": 0,
        "gap_policy": "checksum_verified_contiguous_public_archive",
    })
    return frame, manifest
