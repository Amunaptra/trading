from __future__ import annotations

import argparse
import gzip
import json
import shutil
from collections import Counter
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path
from typing import Any, Iterable, Mapping

import pandas as pd

from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
    ExplicitBounds,
    build_manifest,
    funding_paths,
    kline_paths,
    load_funding,
    load_klines,
)

from . import AS_OF_EXCLUSIVE_MS, DATA_START_MS
from .coverage_merge import (
    _assert_existing_funding_duplicates_consistent,
    _assert_existing_kline_duplicates_consistent,
    _merge_funding,
    _merge_klines,
    _rewrite_manifest_prefix,
    _write_partitioned,
)
from .integrity import verify_manifest
from .production_public_common_v2 import (
    FETCH_ROOT_REL,
    INPUT_MANIFEST_REL,
    INPUT_SNAPSHOT_REL,
    MERGED_ROOT_REL,
    STAMP,
    ResponseContractViolation,
    ResumeValidationError,
    canonical_sha256,
    load_frozen_contract,
    load_json,
    parse_utc_ms,
    sha256_bytes,
    sha256_file,
    verify_implementation_seal,
)
from .production_public_fetch_v2 import (
    DayUnit,
    parse_published_checksum,
    parse_vision_archive,
    validate_funding_page,
    validate_rest_kline,
)


QUANTUM = Decimal("0.000000000001")


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    from .production_public_fetch_v2 import _atomic_write

    payload = json.dumps(
        dict(value), indent=2, sort_keys=True
    ).encode("utf-8") + b"\n"
    if path.exists():
        if path.read_bytes() != payload:
            raise ResumeValidationError(f"artifact conflicts: {path}")
    else:
        _atomic_write(path, payload)


def _verify_payload_hash(
    value: Mapping[str, Any], hash_field: str, label: str
) -> None:
    payload = dict(value)
    expected = str(payload.pop(hash_field, ""))
    if canonical_sha256(payload) != expected:
        raise ResponseContractViolation(f"{label} payload hash drift")


def _load_http_marker(
    fetch_root: Path, request_id: str
) -> tuple[dict[str, Any], bytes]:
    marker_path = fetch_root / "markers" / "http" / f"{request_id}.complete.json"
    marker = load_json(marker_path)
    request = marker.get("request")
    if not isinstance(request, dict) or canonical_sha256(request) != request_id:
        raise ResumeValidationError(f"HTTP marker identity drift: {request_id}")
    raw_rel = Path(str(marker.get("raw_path", "")))
    if raw_rel.is_absolute() or ".." in raw_rel.parts:
        raise ResumeValidationError(f"HTTP raw path escapes: {request_id}")
    raw_path = (fetch_root / raw_rel).resolve()
    try:
        raw_path.relative_to(fetch_root.resolve())
    except ValueError as exc:
        raise ResumeValidationError(f"HTTP raw path escapes: {request_id}") from exc
    stored = raw_path.read_bytes()
    if marker.get("kind") == "vision_archive":
        body = stored
    else:
        try:
            body = gzip.decompress(stored)
        except (OSError, EOFError, gzip.BadGzipFile) as exc:
            raise ResumeValidationError(
                f"HTTP raw artifact corrupt: {request_id}"
            ) from exc
    if sha256_bytes(body) != marker.get("response_sha256"):
        raise ResumeValidationError(f"HTTP raw hash drift: {request_id}")
    return marker, body


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ResponseContractViolation(
                    f"ledger line is not an object: {line_number}"
                )
            rows.append(row)
    return rows


def build_raw_manifest(fetch_root: Path) -> tuple[Path, str]:
    fetch_root = fetch_root.resolve()
    manifest_path = fetch_root / "raw_manifest_before_merge.json"
    included: list[Path] = []
    for path in sorted(fetch_root.rglob("*")):
        if not path.is_file() or path == manifest_path:
            continue
        relative = path.relative_to(fetch_root)
        if relative.parts[0] in {"parquet", "parquet.tmp"}:
            continue
        if path.name in {
            "build_report.json",
            "conflict_report.json",
            "overlay_manifest.json",
        }:
            continue
        included.append(path)
    files = [
        {
            "path": path.relative_to(fetch_root).as_posix(),
            "size": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        for path in included
    ]
    manifest = {
        "schema_version": "ProductionPublicRawManifestBeforeMergeV2",
        "stamp": STAMP,
        "root": FETCH_ROOT_REL.as_posix(),
        "file_count": len(files),
        "total_bytes": sum(int(row["size"]) for row in files),
        "files": files,
    }
    manifest["manifest_payload_sha256"] = canonical_sha256(manifest)
    _atomic_json(manifest_path, manifest)
    return manifest_path, sha256_file(manifest_path)


def verify_fetch(
    root: Path,
    *,
    implementation_seal_sha256: str,
) -> tuple[dict[str, Any], dict[str, Any], Path, str]:
    root = root.resolve()
    contract = load_frozen_contract(root)
    verify_implementation_seal(root, implementation_seal_sha256)
    fetch_root = (root / FETCH_ROOT_REL).resolve()
    run_meta = load_json(fetch_root / "run_meta.json")
    if run_meta.get("implementation_seal_sha256") != implementation_seal_sha256:
        raise ResumeValidationError("fetch run_meta implementation drift")
    plan = load_json(fetch_root / "fetch_plan.json")
    _verify_payload_hash(plan, "plan_payload_sha256", "fetch plan")
    report = load_json(fetch_root / "fetch_report.json")
    _verify_payload_hash(report, "report_payload_sha256", "fetch report")
    if report.get("stamp") != STAMP:
        raise ResponseContractViolation("fetch report stamp drift")
    if report.get("plan_payload_sha256") != plan["plan_payload_sha256"]:
        raise ResponseContractViolation("fetch report plan drift")
    if int(report.get("unresolved_series_failures", -1)) != 0:
        raise ResponseContractViolation("fetch has unresolved series failures")

    expected_units = {
        canonical_sha256(payload): payload for payload in plan["selection_units"]
    }
    day_paths = sorted((fetch_root / "markers" / "days").glob("*.complete.json"))
    if {path.stem.split(".")[0] for path in day_paths} != set(expected_units):
        raise ResponseContractViolation("day marker set differs from fetch plan")
    request_ids: set[str] = set()
    day_request_ids: set[str] = set()
    end_ms = parse_utc_ms(contract["window"]["end_exclusive"])
    maximum_rows = int(
        contract["rest_kline_day_validation"]["maximum_rows"]
    )
    for path in day_paths:
        marker = load_json(path)
        unit_payload = marker.get("unit")
        if canonical_sha256(unit_payload) != path.name.split(".")[0]:
            raise ResponseContractViolation("day marker unit drift")
        unit = DayUnit(**unit_payload)
        source = marker.get("source")
        if source not in {"rest", "vision", "path_gap"}:
            raise ResponseContractViolation("day marker source drift")
        for field in (
            "rest_request_id",
            "vision_request_id",
            "checksum_request_id",
        ):
            if marker.get(field):
                request_id = str(marker[field])
                request_ids.add(request_id)
                day_request_ids.add(request_id)
        rest_marker, rest_body = _load_http_marker(
            fetch_root, str(marker["rest_request_id"])
        )
        rest_artifact = type(
            "RestArtifact",
            (),
            {
                "status": int(rest_marker["http_status"]),
                "body": rest_body,
            },
        )()
        rest_rows, vision_eligible = validate_rest_kline(
            rest_artifact,
            unit,
            window_end_exclusive_ms=end_ms,
            maximum_rows=maximum_rows,
        )
        if source == "rest":
            if vision_eligible or int(marker["rows"]) != len(rest_rows):
                raise ResponseContractViolation(
                    "REST day marker disagrees with raw response"
                )
            if marker.get("vision_request_id") or marker.get(
                "checksum_request_id"
            ):
                raise ResponseContractViolation(
                    "REST authoritative day unexpectedly references Vision"
                )
            continue
        if not vision_eligible:
            raise ResponseContractViolation(
                "Vision day lacks REST eligibility evidence"
            )
        vision_marker, vision_body = _load_http_marker(
            fetch_root, str(marker["vision_request_id"])
        )
        if source == "path_gap":
            if (
                int(vision_marker["http_status"]) != 404
                or int(marker["rows"]) != 0
                or marker.get("checksum_request_id")
            ):
                raise ResponseContractViolation(
                    "path-gap day evidence is inconsistent"
                )
            continue
        if int(vision_marker["http_status"]) != 200:
            raise ResponseContractViolation("Vision day is not HTTP 200")
        checksum_marker, checksum_body = _load_http_marker(
            fetch_root, str(marker["checksum_request_id"])
        )
        if int(checksum_marker["http_status"]) != 200:
            raise ResponseContractViolation("Vision checksum is not HTTP 200")
        archive_name = Path(
            str(vision_marker["request"]["source_path"])
        ).name
        published = parse_published_checksum(checksum_body, archive_name)
        if (
            published != marker.get("published_checksum")
            or sha256_bytes(vision_body) != published
        ):
            raise ResponseContractViolation(
                "Vision day checksum evidence is inconsistent"
            )
        vision_rows = parse_vision_archive(
            vision_body,
            unit,
            window_end_exclusive_ms=end_ms,
            maximum_rows=maximum_rows,
        )
        if int(marker["rows"]) != len(vision_rows):
            raise ResponseContractViolation(
                "Vision day marker row count drift"
            )

    http_paths = sorted(
        (fetch_root / "markers" / "http").glob("*.complete.json")
    )
    http_ids = {path.name.split(".")[0] for path in http_paths}
    request_ids.update(http_ids)
    ledger = _read_jsonl(fetch_root / "request_ledger.jsonl")
    validated_ids = {
        str(row.get("request_id"))
        for row in ledger
        if str(row.get("outcome", "")).startswith("validated_")
        and row.get("row_count") is not None
    }
    if not http_ids.issubset(validated_ids):
        raise ResponseContractViolation(
            "HTTP marker lacks validated ledger evidence"
        )
    for request_id in http_ids:
        _load_http_marker(fetch_root, request_id)

    loaded_http_markers = [load_json(path) for path in http_paths]
    funding_markers = [
        marker
        for marker in loaded_http_markers
        if marker.get("kind") == "rest_funding"
    ]
    non_funding_ids = {
        str(marker["request_id"])
        for marker in loaded_http_markers
        if marker.get("kind") != "rest_funding"
    }
    if non_funding_ids != day_request_ids:
        raise ResponseContractViolation(
            "unreferenced or missing kline HTTP marker"
        )
    funding_symbols = {
        str(marker["request"]["request_params"]["symbol"])
        for marker in funding_markers
    }
    if funding_symbols != set(str(x) for x in plan["funding_symbols"]):
        raise ResponseContractViolation("funding symbol marker set incomplete")
    marker_pages_by_symbol = Counter(
        str(marker["request"]["request_params"]["symbol"])
        for marker in funding_markers
    )
    funding_report = report.get("funding_results", [])
    if len(funding_report) != len(plan["funding_symbols"]):
        raise ResponseContractViolation("funding report row count drift")
    report_symbols = [str(row.get("symbol")) for row in funding_report]
    if len(set(report_symbols)) != len(report_symbols):
        raise ResponseContractViolation("duplicate funding report symbol")
    if set(report_symbols) != set(str(x) for x in plan["funding_symbols"]):
        raise ResponseContractViolation("funding report symbol set drift")
    max_pages = int(
        contract["rest_funding_pagination"]["maximum_pages_per_symbol"]
    )
    allowed_terminals = {
        "end_bound_reached",
        "empty_response",
        "short_page_empty_probe",
    }
    for row in funding_report:
        if (
            int(row.get("rows", 0)) <= 0
            or int(row.get("page_requests", 0)) <= 0
            or int(row.get("page_requests", 0)) > max_pages
            or int(row.get("page_requests", 0))
            != marker_pages_by_symbol[str(row.get("symbol"))]
            or row.get("terminal") not in allowed_terminals
        ):
            raise ResponseContractViolation(
                f"funding report is incomplete: {row.get('symbol')}"
            )
    manifest_path, manifest_sha = build_raw_manifest(fetch_root)
    return contract, plan, manifest_path, manifest_sha


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_EVEN)


def _kline_frame(
    rows: Iterable[list[Any]], symbol: str, timeframe: str
) -> pd.DataFrame:
    normalized: list[dict[str, Any]] = []
    for raw in rows:
        normalized.append(
            {
                "open_time": int(raw[0]),
                "open": float(raw[1]),
                "high": float(raw[2]),
                "low": float(raw[3]),
                "close": float(raw[4]),
                "_open_decimal": _decimal(raw[1]),
                "_high_decimal": _decimal(raw[2]),
                "_low_decimal": _decimal(raw[3]),
                "_close_decimal": _decimal(raw[4]),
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
    if not normalized:
        return pd.DataFrame()
    frame = pd.DataFrame(normalized).sort_values("open_time")
    duplicate = frame.duplicated("open_time", keep=False)
    for open_time, group in frame[duplicate].groupby("open_time"):
        first = group.iloc[0]
        for _, other in group.iloc[1:].iterrows():
            for column in ("open", "high", "low", "close"):
                if first[f"_{column}_decimal"] != other[f"_{column}_decimal"]:
                    raise ResponseContractViolation(
                        f"fetched kline duplicate conflict: "
                        f"{symbol} {timeframe} {open_time} {column}"
                    )
            if int(first["close_time"]) != int(other["close_time"]):
                raise ResponseContractViolation(
                    "fetched kline duplicate close_time conflict"
                )
    return frame.drop_duplicates("open_time", keep="last").reset_index(drop=True)


def _funding_frame(
    rows: Iterable[dict[str, Any]], symbol: str
) -> pd.DataFrame:
    normalized = [
        {
            "timestamp": int(raw["fundingTime"]),
            "funding_rate": float(raw["fundingRate"]),
            "_funding_rate_decimal": _decimal(raw["fundingRate"]),
            "symbol": symbol,
        }
        for raw in rows
    ]
    if not normalized:
        return pd.DataFrame()
    frame = pd.DataFrame(normalized).sort_values("timestamp")
    duplicate = frame.duplicated("timestamp", keep=False)
    for timestamp, group in frame[duplicate].groupby("timestamp"):
        first = group.iloc[0]
        for _, other in group.iloc[1:].iterrows():
            if (
                first["_funding_rate_decimal"]
                != other["_funding_rate_decimal"]
            ):
                raise ResponseContractViolation(
                    f"fetched funding duplicate conflict: {symbol} {timestamp}"
                )
    return frame.drop_duplicates("timestamp", keep="last").reset_index(drop=True)


def _fetched_frames(
    root: Path,
    contract: Mapping[str, Any],
    plan: Mapping[str, Any],
) -> tuple[
    dict[tuple[str, str], pd.DataFrame],
    dict[str, pd.DataFrame],
    int,
]:
    fetch_root = root / FETCH_ROOT_REL
    end_ms = parse_utc_ms(contract["window"]["end_exclusive"])
    maximum_rows = int(
        contract["rest_kline_day_validation"]["maximum_rows"]
    )
    kline_rows: dict[tuple[str, str], list[list[Any]]] = {}
    path_gap_days = 0
    for path in sorted((fetch_root / "markers" / "days").glob("*.complete.json")):
        marker = load_json(path)
        unit = DayUnit(**marker["unit"])
        source = str(marker["source"])
        if source == "path_gap":
            path_gap_days += 1
            continue
        request_field = (
            "rest_request_id" if source == "rest" else "vision_request_id"
        )
        _, body = _load_http_marker(fetch_root, str(marker[request_field]))
        if source == "rest":
            rest_artifact = type(
                "RestArtifact",
                (),
                {
                    "status": 200,
                    "body": body,
                },
            )()
            rows, eligible = validate_rest_kline(
                rest_artifact,
                unit,
                window_end_exclusive_ms=end_ms,
                maximum_rows=maximum_rows,
            )
            if eligible:
                raise ResponseContractViolation(
                    "REST authoritative day became Vision-eligible"
                )
        else:
            rows = parse_vision_archive(
                body,
                unit,
                window_end_exclusive_ms=end_ms,
                maximum_rows=maximum_rows,
            )
        kline_rows.setdefault((unit.symbol, unit.timeframe), []).extend(rows)

    funding_rows: dict[str, list[dict[str, Any]]] = {}
    for path in sorted((fetch_root / "markers" / "http").glob("*.complete.json")):
        marker = load_json(path)
        if marker.get("kind") != "rest_funding":
            continue
        request = marker["request"]
        params = request["request_params"]
        symbol = str(params["symbol"])
        _, body = _load_http_marker(fetch_root, str(marker["request_id"]))
        artifact = type(
            "FundingArtifact",
            (),
            {
                "status": int(marker["http_status"]),
                "body": body,
            },
        )()
        rows, _ = validate_funding_page(
            artifact,
            start_ms=int(params["startTime"]),
            end_exclusive_ms=int(params["endTime"]) + 1,
        )
        funding_rows.setdefault(symbol, []).extend(rows)
    return (
        {
            key: _kline_frame(rows, key[0], key[1])
            for key, rows in kline_rows.items()
        },
        {
            symbol: _funding_frame(rows, symbol)
            for symbol, rows in funding_rows.items()
        },
        path_gap_days,
    )


def build(
    root: Path,
    *,
    implementation_seal_sha256: str,
) -> dict[str, Any]:
    root = root.resolve()
    contract, plan, raw_manifest_path, raw_manifest_sha = verify_fetch(
        root, implementation_seal_sha256=implementation_seal_sha256
    )
    source_root = root / INPUT_SNAPSHOT_REL
    fetch_root = root / FETCH_ROOT_REL
    overlay_root = fetch_root / "parquet"
    overlay_temp = fetch_root / "parquet.tmp"
    merged_root = root / MERGED_ROOT_REL
    merged_temp = merged_root.with_name(f"{merged_root.name}.tmp")
    if overlay_root.exists() or overlay_temp.exists():
        raise ResponseContractViolation("V2 overlay parquet already exists")
    if merged_root.exists() or merged_temp.exists():
        raise ResponseContractViolation("merged_snapshot_v2 already exists")
    bounds = ExplicitBounds(DATA_START_MS, AS_OF_EXCLUSIVE_MS)
    verify_manifest(
        root,
        root / INPUT_MANIFEST_REL,
        contract["frozen_inputs"]["input_snapshot_manifest_sha256"],
        allowed_root=source_root,
    )
    fetched_klines, fetched_funding, path_gap_days = _fetched_frames(
        root, contract, plan
    )
    symbols = sorted(str(value) for value in plan["funding_symbols"])
    stats = {
        "schema_version": "ProductionPublicCoverageBuildReportV2",
        "stamp": STAMP,
        "implementation_seal_sha256": implementation_seal_sha256,
        "raw_manifest_before_merge_sha256": raw_manifest_sha,
        "symbols": len(symbols),
        "selection_units": int(plan["selection_unit_count"]),
        "path_gap_days": path_gap_days,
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
                fetched = fetched_klines.get(
                    (symbol, timeframe), pd.DataFrame()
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

            existing_loaded = load_funding(source_root, symbol, bounds)
            if existing_loaded.duplicate_rows:
                _assert_existing_funding_duplicates_consistent(
                    funding_paths(source_root, symbol),
                    symbol,
                    bounds,
                )
            existing = existing_loaded.frame
            fetched = fetched_funding.get(symbol, pd.DataFrame())
            if fetched.empty:
                raise ResponseContractViolation(
                    f"funding series missing after fetch: {symbol}"
                )
            merged, overlay, conflicts = _merge_funding(
                existing, fetched, symbol
            )
            stats["funding_existing"] += len(existing)
            stats["funding_fetched"] += len(fetched)
            stats["funding_added"] += len(overlay)
            stats["conflicts"] += conflicts
            _write_partitioned(overlay, overlay_temp, "funding", symbol)
            _write_partitioned(merged, merged_temp, "funding", symbol)

        if stats["conflicts"]:
            conflict = {
                "schema_version": "ProductionPublicCoverageConflictReportV2",
                "stamp": STAMP,
                "conflict_count": stats["conflicts"],
                "action": "MERGE_ABORTED",
            }
            _atomic_json(fetch_root / "conflict_report.json", conflict)
            raise ResponseContractViolation(
                f"source conflicts found: {stats['conflicts']}"
            )

        overlay_files = sorted(overlay_temp.rglob("*.parquet"))
        merged_files = sorted(merged_temp.rglob("*.parquet"))
        overlay_manifest = build_manifest(
            root, overlay_temp, bounds, overlay_files
        )
        overlay_manifest["schema_version"] = (
            "ProductionPublicCoverageOverlayManifestV2"
        )
        overlay_manifest["stamp"] = STAMP
        overlay_manifest["source"] = (
            "fapi.binance.com + data.binance.vision"
        )
        overlay_manifest["raw_manifest_before_merge_sha256"] = raw_manifest_sha
        _rewrite_manifest_prefix(
            overlay_manifest,
            overlay_temp.relative_to(root).as_posix(),
            overlay_root.relative_to(root).as_posix(),
        )
        overlay_manifest.pop("manifest_payload_sha256", None)
        overlay_manifest["manifest_payload_sha256"] = canonical_sha256(
            overlay_manifest
        )
        merged_manifest = build_manifest(
            root, merged_temp, bounds, merged_files
        )
        merged_manifest["schema_version"] = (
            "ProductionPublicCoverageMergedManifestV2"
        )
        merged_manifest["stamp"] = STAMP
        merged_manifest["source"] = (
            f"{INPUT_SNAPSHOT_REL.as_posix()} + {overlay_root.relative_to(root).as_posix()}"
        )
        merged_manifest["raw_manifest_before_merge_sha256"] = raw_manifest_sha
        _rewrite_manifest_prefix(
            merged_manifest,
            merged_temp.relative_to(root).as_posix(),
            MERGED_ROOT_REL.as_posix(),
        )
        merged_manifest.pop("manifest_payload_sha256", None)
        merged_manifest["manifest_payload_sha256"] = canonical_sha256(
            merged_manifest
        )
        overlay_manifest_path = fetch_root / "overlay_manifest.json"
        merged_manifest_path = merged_temp / "merged_manifest.json"
        _atomic_json(overlay_manifest_path, overlay_manifest)
        _atomic_json(merged_manifest_path, merged_manifest)
        stats["overlay_manifest_path"] = overlay_manifest_path.relative_to(
            root
        ).as_posix()
        stats["overlay_manifest_sha256"] = sha256_file(overlay_manifest_path)
        stats["merged_manifest_path"] = (
            MERGED_ROOT_REL / "merged_manifest.json"
        ).as_posix()
        stats["merged_manifest_sha256"] = sha256_file(merged_manifest_path)
        stats["build_report_payload_sha256"] = canonical_sha256(stats)
        _atomic_json(fetch_root / "build_report.json", stats)
        overlay_temp.rename(overlay_root)
        merged_temp.rename(merged_root)
    except Exception:
        shutil.rmtree(overlay_temp, ignore_errors=True)
        shutil.rmtree(merged_temp, ignore_errors=True)
        for stale in (
            fetch_root / "overlay_manifest.json",
            fetch_root / "build_report.json",
        ):
            stale.unlink(missing_ok=True)
        raise
    return stats


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--implementation-seal-sha256", required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            build(
                args.root,
                implementation_seal_sha256=args.implementation_seal_sha256,
            ),
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
