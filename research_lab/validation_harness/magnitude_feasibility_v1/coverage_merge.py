from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import shutil
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
    ExplicitBounds,
    build_manifest,
    canonical_sha256,
    funding_paths,
    kline_paths,
    load_funding,
    load_klines,
    sha256_file,
)

from . import AS_OF_EXCLUSIVE_MS, DATA_START_MS, STAMP
from .integrity import (
    verify_implementation_seal,
    verify_manifest,
)


CONTRACT_REL = Path(
    "docs/arch/magnitude_feasibility_v1/DataCoverageRepairContractV1.yaml"
)
SYMBOL_SET_REL = Path(
    "docs/arch/magnitude_feasibility_v1/BackfillSymbolSetV1.json"
)
OHLC_QUANTUM = Decimal("0.000000000001")
FUNDING_QUANTUM = Decimal("0.000000000001")
INPUT_MANIFEST_REL = Path(
    "docs/arch/magnitude_feasibility_v1/InputSnapshotManifestV1.json"
)


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_decimal(value: Any, quantum: Decimal) -> Decimal:
    return Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_EVEN)


def _same_decimal(left: Any, right: Any, quantum: Decimal) -> bool:
    return canonical_decimal(left, quantum) == canonical_decimal(right, quantum)


def _read_ledger(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise RuntimeError(f"ledger line {line_number} is not an object")
            rows.append(row)
    return rows


def _assert_ledger_covers_markers(
    ledger: list[dict[str, Any]], markers: dict[str, dict[str, Any]]
) -> None:
    successful_rows: dict[str, list[dict[str, Any]]] = {}
    for row in ledger:
        if (
            row.get("outcome") in {"committed", "resumed_verified"}
            and int(row.get("http_status", 0)) == 200
        ):
            successful_rows.setdefault(str(row.get("request_id")), []).append(row)
    successful_ids = set(successful_rows)
    marker_ids = set(markers)
    if successful_ids != marker_ids:
        missing = sorted(marker_ids - successful_ids)[:5]
        stale = sorted(successful_ids - marker_ids)[:5]
        raise RuntimeError(
            f"ledger/marker reconciliation failed: missing={missing} stale={stale}"
        )
    for request_id, marker in markers.items():
        request = marker["request"]
        expected = {
            "endpoint": request["endpoint"],
            "symbol": request["symbol"],
            "timeframe": request.get("timeframe"),
            "startTime": request["startTime"],
            "endTime": request["endTime"],
            "limit": request["limit"],
            "http_status": marker["http_status"],
            "final_url_host": marker["final_url_host"],
            "response_sha256": marker["response_sha256"],
            "raw_path": marker["raw_path"],
            "row_count": marker["row_count"],
        }
        for row in successful_rows[request_id]:
            actual = {key: row.get(key) for key in expected}
            if actual != expected:
                raise RuntimeError(
                    f"ledger/marker field mismatch: {request_id}"
                )


def _committed_pages(
    fetch_root: Path,
) -> dict[tuple[str, str, str | None], list[dict[str, Any]]]:
    grouped: dict[tuple[str, str, str | None], list[dict[str, Any]]] = {}
    seen_request_ids: set[str] = set()
    marker_paths = sorted((fetch_root / "markers").rglob("*.complete.json"))
    for marker_path in marker_paths:
        row = _load_json(marker_path)
        request_id = str(row.get("request_id", ""))
        if request_id in seen_request_ids:
            raise RuntimeError(f"duplicate committed request_id: {request_id}")
        seen_request_ids.add(request_id)
        request = row.get("request")
        if not isinstance(request, dict):
            raise RuntimeError(f"missing committed request payload: {request_id}")
        if canonical_sha256(request) != request_id:
            raise RuntimeError(f"committed request identity drift: {request_id}")
        if int(row.get("http_status", 0)) != 200:
            raise RuntimeError(f"committed marker is not HTTP 200: {request_id}")
        if row.get("final_url_host") != "demo-fapi.binance.com":
            raise RuntimeError(f"committed marker source authority drift: {request_id}")
        raw_rel = Path(str(row.get("raw_path", "")))
        if raw_rel.is_absolute() or ".." in raw_rel.parts:
            raise RuntimeError(f"raw response path escapes fetch root: {request_id}")
        raw_path = (fetch_root / raw_rel).resolve()
        try:
            raw_path.relative_to(fetch_root)
        except ValueError as exc:
            raise RuntimeError(
                f"raw response path escapes fetch root: {request_id}"
            ) from exc
        raw = gzip.decompress(raw_path.read_bytes())
        actual = hashlib.sha256(raw).hexdigest()
        if actual != str(row["response_sha256"]):
            raise RuntimeError(f"raw response hash drift: {request_id}")
        payload = json.loads(raw)
        if not isinstance(payload, list):
            raise RuntimeError(f"raw response is not an array: {request_id}")
        committed = {**row, **request, "_payload": payload}
        key = (
            str(request["endpoint"]),
            str(request["symbol"]),
            str(request.get("timeframe")) if request.get("timeframe") else None,
        )
        grouped.setdefault(key, []).append(committed)
    return grouped


def _kline_rows(pages: Iterable[dict[str, Any]], symbol: str, timeframe: str) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for page in pages:
        for raw in page["_payload"]:
            if len(raw) < 11:
                raise RuntimeError(f"short kline row: {symbol} {timeframe}")
            rows.append(
                {
                    "open_time": int(raw[0]),
                    "open": float(raw[1]),
                    "high": float(raw[2]),
                    "low": float(raw[3]),
                    "close": float(raw[4]),
                    "_open_decimal": canonical_decimal(raw[1], OHLC_QUANTUM),
                    "_high_decimal": canonical_decimal(raw[2], OHLC_QUANTUM),
                    "_low_decimal": canonical_decimal(raw[3], OHLC_QUANTUM),
                    "_close_decimal": canonical_decimal(raw[4], OHLC_QUANTUM),
                    "volume": float(raw[5]),
                    "close_time": int(raw[6]),
                    "quote_volume": float(raw[7]),
                    "trade_count": int(raw[8]),
                    "taker_buy_base": float(raw[9]),
                    "taker_buy_quote": float(raw[10]),
                    "symbol": symbol,
                    "timeframe": timeframe,
                }
            )
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows).sort_values("open_time")
    duplicate = frame.duplicated("open_time", keep=False)
    for _, group in frame[duplicate].groupby("open_time"):
        first = group.iloc[0]
        for _, other in group.iloc[1:].iterrows():
            for column in ("open", "high", "low", "close"):
                if first[f"_{column}_decimal"] != other[f"_{column}_decimal"]:
                    raise RuntimeError(
                        f"conflicting REST duplicate {symbol} {timeframe} "
                        f"{int(first['open_time'])} {column}"
                    )
            if int(first["close_time"]) != int(other["close_time"]):
                raise RuntimeError("conflicting REST duplicate close_time")
    return frame.drop_duplicates("open_time", keep="last").reset_index(drop=True)


def _funding_rows(pages: Iterable[dict[str, Any]], symbol: str) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for page in pages:
        for raw in page["_payload"]:
            rows.append(
                {
                    "timestamp": int(raw["fundingTime"]),
                    "funding_rate": float(raw["fundingRate"]),
                    "_funding_rate_decimal": canonical_decimal(
                        raw["fundingRate"], FUNDING_QUANTUM
                    ),
                    "symbol": symbol,
                }
            )
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows).sort_values("timestamp")
    duplicate = frame.duplicated("timestamp", keep=False)
    for _, group in frame[duplicate].groupby("timestamp"):
        first = group.iloc[0]
        for _, other in group.iloc[1:].iterrows():
            if (
                first["_funding_rate_decimal"]
                != other["_funding_rate_decimal"]
            ):
                raise RuntimeError(
                    f"conflicting REST funding duplicate {symbol} "
                    f"{int(first['timestamp'])}"
                )
    return frame.drop_duplicates("timestamp", keep="last").reset_index(drop=True)


def _merge_klines(
    existing: pd.DataFrame,
    fetched: pd.DataFrame,
    symbol: str,
    timeframe: str,
) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    if fetched.empty:
        return existing.copy(), fetched.copy(), 0
    existing_by_key = existing.set_index("open_time", drop=False)
    conflicts = 0
    additions: list[dict[str, Any]] = []
    for row in fetched.to_dict("records"):
        key = int(row["open_time"])
        if key not in existing_by_key.index:
            additions.append(row)
            continue
        current = existing_by_key.loc[key]
        if isinstance(current, pd.DataFrame):
            raise RuntimeError(f"existing kline duplicate: {symbol} {timeframe} {key}")
        for column in ("open", "high", "low", "close"):
            if canonical_decimal(
                current[column], OHLC_QUANTUM
            ) != row[f"_{column}_decimal"]:
                conflicts += 1
        if int(current["close_time"]) != int(row["close_time"]):
            conflicts += 1
    overlay = pd.DataFrame(additions, columns=fetched.columns)
    hidden = [column for column in overlay.columns if column.startswith("_")]
    overlay = overlay.drop(columns=hidden)
    merged = pd.concat([existing, overlay], ignore_index=True)
    merged = merged.sort_values("open_time").drop_duplicates(
        "open_time", keep="first"
    )
    return merged.reset_index(drop=True), overlay.reset_index(drop=True), conflicts


def _merge_funding(
    existing: pd.DataFrame,
    fetched: pd.DataFrame,
    symbol: str,
) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    if fetched.empty:
        return existing.copy(), fetched.copy(), 0
    existing_by_key = existing.set_index("timestamp", drop=False)
    conflicts = 0
    additions: list[dict[str, Any]] = []
    for row in fetched.to_dict("records"):
        key = int(row["timestamp"])
        if key not in existing_by_key.index:
            additions.append(row)
            continue
        current = existing_by_key.loc[key]
        if isinstance(current, pd.DataFrame):
            raise RuntimeError(f"existing funding duplicate: {symbol} {key}")
        if canonical_decimal(
            current["funding_rate"], FUNDING_QUANTUM
        ) != row["_funding_rate_decimal"]:
            conflicts += 1
    overlay = pd.DataFrame(additions, columns=fetched.columns)
    hidden = [column for column in overlay.columns if column.startswith("_")]
    overlay = overlay.drop(columns=hidden)
    merged = pd.concat([existing, overlay], ignore_index=True)
    merged = merged.sort_values("timestamp").drop_duplicates(
        "timestamp", keep="first"
    )
    return merged.reset_index(drop=True), overlay.reset_index(drop=True), conflicts


def _assert_existing_kline_duplicates_consistent(
    paths: list[Path], symbol: str, timeframe: str, bounds: ExplicitBounds
) -> None:
    if not paths:
        return
    frame = pd.concat(
        [
            pd.read_parquet(
                path,
                columns=["open_time", "open", "high", "low", "close", "close_time"],
            )
            for path in paths
        ],
        ignore_index=True,
    )
    frame = frame[
        (frame["open_time"] >= bounds.start_ms)
        & (frame["open_time"] < bounds.end_exclusive_ms)
        & (frame["close_time"] < bounds.end_exclusive_ms)
    ]
    duplicate = frame.duplicated("open_time", keep=False)
    for open_time, group in frame[duplicate].groupby("open_time"):
        first = group.iloc[0]
        for _, other in group.iloc[1:].iterrows():
            for column in ("open", "high", "low", "close"):
                if not _same_decimal(first[column], other[column], OHLC_QUANTUM):
                    raise RuntimeError(
                        f"conflicting existing duplicate {symbol} {timeframe} "
                        f"{int(open_time)} {column}"
                    )
            if int(first["close_time"]) != int(other["close_time"]):
                raise RuntimeError(
                    f"conflicting existing duplicate {symbol} {timeframe} "
                    f"{int(open_time)} close_time"
                )


def _assert_existing_funding_duplicates_consistent(
    paths: list[Path], symbol: str, bounds: ExplicitBounds
) -> None:
    if not paths:
        return
    frame = pd.concat(
        [
            pd.read_parquet(path, columns=["timestamp", "funding_rate"])
            for path in paths
        ],
        ignore_index=True,
    )
    frame = frame[
        (frame["timestamp"] >= bounds.start_ms)
        & (frame["timestamp"] < bounds.end_exclusive_ms)
    ]
    duplicate = frame.duplicated("timestamp", keep=False)
    for timestamp, group in frame[duplicate].groupby("timestamp"):
        first = group.iloc[0]
        for _, other in group.iloc[1:].iterrows():
            if not _same_decimal(
                first["funding_rate"], other["funding_rate"], FUNDING_QUANTUM
            ):
                raise RuntimeError(
                    f"conflicting existing funding duplicate {symbol} "
                    f"{int(timestamp)}"
                )


def _write_partitioned(
    frame: pd.DataFrame,
    root: Path,
    kind: str,
    symbol: str,
    timeframe: str | None = None,
) -> list[Path]:
    if frame.empty:
        return []
    time_column = "open_time" if kind == "klines" else "timestamp"
    timestamp = pd.to_datetime(frame[time_column], unit="ms", utc=True)
    working = frame.copy()
    working["_year"] = timestamp.dt.year
    working["_month"] = timestamp.dt.month
    written: list[Path] = []
    for (year, month), partition in working.groupby(["_year", "_month"]):
        base = root / kind / f"symbol={symbol}"
        if timeframe is not None:
            base = base / f"timeframe={timeframe}"
        path = base / f"year={int(year):04d}" / f"month={int(month):02d}" / "data.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        partition.drop(columns=["_year", "_month"]).to_parquet(path, index=False)
        written.append(path)
    return written


def _rewrite_manifest_prefix(
    manifest: dict[str, Any],
    old_prefix: str,
    new_prefix: str,
) -> None:
    old = old_prefix.rstrip("/") + "/"
    new = new_prefix.rstrip("/") + "/"
    for entry in manifest["files"]:
        path = str(entry["path"])
        if not path.startswith(old):
            raise RuntimeError(f"manifest path outside expected temp prefix: {path}")
        entry["path"] = new + path[len(old) :]


def build(
    *,
    root: Path,
    contract_sha256: str,
    implementation_seal_sha256: str,
    fetch_root: Path,
) -> dict[str, Any]:
    root = root.resolve()
    contract_path = root / CONTRACT_REL
    if sha256_file(contract_path) != contract_sha256:
        raise RuntimeError("DataCoverageRepair contract hash drift")
    contract = _load_json(contract_path)
    verify_implementation_seal(root, implementation_seal_sha256)
    symbol_set_path = root / SYMBOL_SET_REL
    if sha256_file(symbol_set_path) != contract["frozen_inputs"][
        "symbol_set_file_sha256"
    ]:
        raise RuntimeError("backfill symbol set drift")
    symbols = _load_json(symbol_set_path)["symbols"]
    fetch_root = fetch_root.resolve()
    run_meta = _load_json(fetch_root / "run_meta.json")
    if run_meta["contract_sha256"] != contract_sha256:
        raise RuntimeError("fetch run_meta contract drift")
    if run_meta["implementation_seal_sha256"] != implementation_seal_sha256:
        raise RuntimeError("fetch run_meta implementation drift")
    series = _load_json(fetch_root / "series_report.json")
    series_payload = dict(series)
    expected_series_payload_sha = str(
        series_payload.pop("report_payload_sha256", "")
    )
    if canonical_sha256(series_payload) != expected_series_payload_sha:
        raise RuntimeError("fetch series report payload hash drift")
    if series.get("schema_version") != "DataCoverageRepairSeriesReportV1":
        raise RuntimeError("fetch series report schema drift")
    if series.get("stamp") != "NOT_PROMOTION_ELIGIBLE":
        raise RuntimeError("fetch series report promotion stamp drift")
    if series.get("contract_sha256") != contract_sha256:
        raise RuntimeError("fetch series report contract drift")
    if series.get("implementation_seal_sha256") != implementation_seal_sha256:
        raise RuntimeError("fetch series report implementation drift")
    if int(series["unresolved_series_failures"]) != 0:
        raise RuntimeError("fetch has unresolved series failures")
    expected_series = len(symbols) * 3
    if int(series["completed_series"]) != expected_series:
        raise RuntimeError(
            f"incomplete fetch series: expected={expected_series} "
            f"actual={series['completed_series']}"
        )
    expected_identity = {
        ("/fapi/v1/klines", symbol, timeframe)
        for symbol in symbols
        for timeframe in ("15m", "1h")
    } | {
        ("/fapi/v1/fundingRate", symbol, None)
        for symbol in symbols
    }
    actual_identity = {
        (
            str(row["endpoint"]),
            str(row["symbol"]),
            str(row["timeframe"]) if row.get("timeframe") else None,
        )
        for row in series.get("series", [])
    }
    if len(series.get("series", [])) != len(actual_identity):
        raise RuntimeError("duplicate series identity in fetch report")
    if actual_identity != expected_identity:
        raise RuntimeError("fetch series identity set mismatch")
    ledger = _read_ledger(fetch_root / "request_ledger.jsonl")
    if not ledger:
        raise RuntimeError("fetch request ledger is empty")
    pages = _committed_pages(fetch_root)
    markers = {
        str(marker["request_id"]): marker
        for marker in (
            _load_json(path)
            for path in (fetch_root / "markers").rglob("*.complete.json")
        )
    }
    _assert_ledger_covers_markers(ledger, markers)

    source_root = root / contract["boundaries"]["source_snapshot"]
    overlay_root = root / contract["boundaries"]["overlay_root"]
    merged_root = root / contract["boundaries"]["merged_snapshot_root"]
    overlay_parquet = overlay_root / "parquet"
    overlay_temp = overlay_root / "parquet.tmp"
    merged_temp = merged_root.with_name(merged_root.name + ".tmp")
    if overlay_parquet.exists() or overlay_temp.exists():
        raise RuntimeError("overlay parquet output already exists")
    if merged_root.exists() or merged_temp.exists():
        raise RuntimeError("merged snapshot output already exists")
    bounds = ExplicitBounds(DATA_START_MS, AS_OF_EXCLUSIVE_MS)
    verify_manifest(
        root,
        root / INPUT_MANIFEST_REL,
        contract["frozen_inputs"]["input_snapshot_manifest_sha256"],
        allowed_root=source_root,
    )
    stats = {
        "schema_version": "DataCoverageRepairBuildReportV1",
        "stamp": STAMP,
        "symbols": len(symbols),
        "series_expected": expected_series,
        "series_completed": int(series["completed_series"]),
        "kline_existing": 0,
        "kline_fetched": 0,
        "kline_added": 0,
        "funding_existing": 0,
        "funding_fetched": 0,
        "funding_added": 0,
        "conflicts": 0,
    }
    try:
        for symbol in symbols:
            for timeframe in ("15m", "1h"):
                existing_loaded = load_klines(
                    source_root, symbol, timeframe, bounds
                )
                if existing_loaded.duplicate_rows:
                    _assert_existing_kline_duplicates_consistent(
                        kline_paths(source_root, symbol, timeframe),
                        symbol,
                        timeframe,
                        bounds,
                    )
                existing = existing_loaded.frame
                fetched = _kline_rows(
                    pages.get(("/fapi/v1/klines", symbol, timeframe), []),
                    symbol,
                    timeframe,
                )
                merged, overlay, conflicts = _merge_klines(
                    existing, fetched, symbol, timeframe
                )
                stats["kline_existing"] += len(existing)
                stats["kline_fetched"] += len(fetched)
                stats["kline_added"] += len(overlay)
                stats["conflicts"] += conflicts
                _write_partitioned(
                    overlay, overlay_temp, "klines", symbol, timeframe
                )
                _write_partitioned(
                    merged, merged_temp, "klines", symbol, timeframe
                )
            existing_funding_loaded = load_funding(
                source_root, symbol, bounds
            )
            if existing_funding_loaded.duplicate_rows:
                _assert_existing_funding_duplicates_consistent(
                    funding_paths(source_root, symbol), symbol, bounds
                )
            existing_funding = existing_funding_loaded.frame
            fetched_funding = _funding_rows(
                pages.get(("/fapi/v1/fundingRate", symbol, None), []),
                symbol,
            )
            merged_funding, overlay_funding, conflicts = _merge_funding(
                existing_funding, fetched_funding, symbol
            )
            stats["funding_existing"] += len(existing_funding)
            stats["funding_fetched"] += len(fetched_funding)
            stats["funding_added"] += len(overlay_funding)
            stats["conflicts"] += conflicts
            _write_partitioned(
                overlay_funding, overlay_temp, "funding", symbol
            )
            _write_partitioned(
                merged_funding, merged_temp, "funding", symbol
            )
        if stats["conflicts"]:
            conflict_report = {
                "schema_version": "DataCoverageConflictReportV1",
                "stamp": STAMP,
                "contract_sha256": contract_sha256,
                "conflict_count": stats["conflicts"],
                "action": "MERGE_ABORTED",
            }
            (overlay_root / "conflict_report.json").parent.mkdir(
                parents=True, exist_ok=True
            )
            (overlay_root / "conflict_report.json").write_text(
                json.dumps(conflict_report, indent=2, sort_keys=True),
                encoding="utf-8",
            )
            raise RuntimeError(f"source conflicts found: {stats['conflicts']}")

        overlay_files = sorted(overlay_temp.rglob("*.parquet"))
        merged_files = sorted(merged_temp.rglob("*.parquet"))
        overlay_manifest = build_manifest(
            root, overlay_temp, bounds, overlay_files
        )
        overlay_manifest["schema_version"] = "DataCoverageOverlayManifestV1"
        overlay_manifest["source"] = contract["boundaries"]["source_base_url"]
        overlay_manifest["contract_sha256"] = contract_sha256
        _rewrite_manifest_prefix(
            overlay_manifest,
            overlay_temp.relative_to(root).as_posix(),
            overlay_parquet.relative_to(root).as_posix(),
        )
        overlay_manifest.pop("manifest_payload_sha256", None)
        overlay_manifest["manifest_payload_sha256"] = canonical_sha256(
            overlay_manifest
        )
        merged_manifest = build_manifest(
            root, merged_temp, bounds, merged_files
        )
        merged_manifest["schema_version"] = "DataCoverageMergedManifestV1"
        merged_manifest["source"] = (
            f"{contract['boundaries']['source_snapshot']} + "
            f"{contract['boundaries']['overlay_root']}"
        )
        merged_manifest["contract_sha256"] = contract_sha256
        _rewrite_manifest_prefix(
            merged_manifest,
            merged_temp.relative_to(root).as_posix(),
            merged_root.relative_to(root).as_posix(),
        )
        merged_manifest.pop("manifest_payload_sha256", None)
        merged_manifest["manifest_payload_sha256"] = canonical_sha256(
            merged_manifest
        )
        overlay_manifest_path = overlay_root / "overlay_manifest.json"
        merged_manifest_path = merged_temp / "merged_manifest.json"
        overlay_manifest_path.parent.mkdir(parents=True, exist_ok=True)
        overlay_manifest_path.write_text(
            json.dumps(overlay_manifest, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        merged_manifest_path.write_text(
            json.dumps(merged_manifest, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        stats["overlay_manifest_sha256"] = sha256_file(overlay_manifest_path)
        stats["merged_manifest_sha256"] = sha256_file(merged_manifest_path)
        stats["build_report_payload_sha256"] = canonical_sha256(stats)
        (overlay_root / "build_report.json").write_text(
            json.dumps(stats, indent=2, sort_keys=True), encoding="utf-8"
        )
        overlay_temp.rename(overlay_parquet)
        merged_temp.rename(merged_root)
    except Exception:
        shutil.rmtree(overlay_temp, ignore_errors=True)
        shutil.rmtree(merged_temp, ignore_errors=True)
        raise
    return stats


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--contract-sha256", required=True)
    parser.add_argument("--implementation-seal-sha256", required=True)
    parser.add_argument("--fetch-root", type=Path, required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            build(
                root=args.root,
                contract_sha256=args.contract_sha256,
                implementation_seal_sha256=args.implementation_seal_sha256,
                fetch_root=args.fetch_root,
            ),
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
