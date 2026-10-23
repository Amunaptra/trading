from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path
from typing import Any, Mapping

import pandas as pd

from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
    ExplicitBounds,
    build_manifest,
    funding_paths,
    kline_paths,
    load_funding,
    load_klines,
    sha256_file,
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
    INPUT_MANIFEST_REL,
    INPUT_SNAPSHOT_REL,
    ResponseContractViolation,
    ResumeValidationError,
    canonical_sha256,
    load_json,
    parse_utc_ms,
)
from .production_public_common_v2_1 import (
    CARRY_MANIFEST_REL,
    EXPECTED_FUNDING_SYMBOLS,
    EXPECTED_SELECTION_UNITS,
    FETCH_ROOT_REL,
    FUNDING_FETCH_REPORT_REL,
    MERGED_ROOT_REL,
    OBSERVED_EMPTY_SYMBOLS,
    V2_FETCH_ROOT_REL,
)
from .production_public_common_v2_1_1 import (
    load_v2_1_1_contract,
    verify_v2_1_1_implementation_seal,
)
from .production_public_fetch_v2 import (
    DayUnit,
    _atomic_write,
    validate_funding_page,
    validate_rest_kline,
)
from .production_public_fetch_v2_1 import (
    build_kline_carry_manifest,
    load_sealed_plan,
    parse_vision_archive_v2_1_1,
)
from .production_public_merge_v2 import (
    _funding_frame,
    _kline_frame,
    _load_http_marker,
)


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    payload = (
        json.dumps(dict(value), indent=2, sort_keys=True).encode("utf-8")
        + b"\n"
    )
    if path.exists():
        if path.read_bytes() != payload:
            raise ResumeValidationError(f"artifact conflicts: {path}")
        return
    _atomic_write(path, payload)


def _verify_payload_hash(
    value: Mapping[str, Any], field: str, label: str
) -> None:
    payload = dict(value)
    expected = str(payload.pop(field, ""))
    if canonical_sha256(payload) != expected:
        raise ResponseContractViolation(f"{label} payload hash drift")


def verify_carry_manifest(
    root: Path, *, implementation_seal_sha256: str
) -> dict[str, Any]:
    path, digest = build_kline_carry_manifest(
        root, implementation_seal_sha256=implementation_seal_sha256
    )
    manifest = load_json(path)
    _verify_payload_hash(
        manifest, "manifest_payload_sha256", "carry-forward manifest"
    )
    if (
        sha256_file(path) != digest
        or int(manifest.get("selection_unit_count", -1))
        != EXPECTED_SELECTION_UNITS
        or int(manifest.get("funding_artifact_count", -1)) != 0
    ):
        raise ResponseContractViolation("carry-forward manifest count drift")
    for row in manifest.get("artifacts", []):
        kind = str(row.get("kind", ""))
        if "funding" in kind:
            raise ResponseContractViolation(
                "funding artifact entered carry-forward manifest"
            )
        artifact = root / str(row["path"])
        if sha256_file(artifact) != row["sha256"]:
            raise ResumeValidationError(
                f"carry-forward artifact drift: {row['path']}"
            )
    ledger = manifest.get("ledger_projection", {})
    if int(ledger.get("funding_row_count", -1)) != 0:
        raise ResponseContractViolation("carry-forward ledger funding drift")
    if sha256_file(root / str(ledger["path"])) != ledger["sha256"]:
        raise ResumeValidationError("carry-forward ledger hash drift")
    return manifest


def verify_funding_fetch(
    root: Path,
    contract: Mapping[str, Any],
    *,
    implementation_seal_sha256: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    fetch_root = root / FETCH_ROOT_REL
    plan = load_json(fetch_root / "fetch_plan.json")
    _verify_payload_hash(plan, "plan_payload_sha256", "V2.1 funding plan")
    report = load_json(root / FUNDING_FETCH_REPORT_REL)
    _verify_payload_hash(
        report, "report_payload_sha256", "V2.1 funding report"
    )
    if (
        report.get("implementation_seal_sha256")
        != implementation_seal_sha256
        or int(report.get("funding_symbols", -1))
        != EXPECTED_FUNDING_SYMBOLS
        or int(report.get("unresolved_series_failures", -1)) != 0
        or set(report.get("observed_empty_symbols", []))
        != OBSERVED_EMPTY_SYMBOLS
        or report.get("old_v2_funding_reuse") != "FORBIDDEN"
    ):
        raise ResponseContractViolation("V2.1 funding report drift")
    expected_symbols = set(str(x) for x in plan["funding_symbols"])
    if len(expected_symbols) != EXPECTED_FUNDING_SYMBOLS:
        raise ResponseContractViolation("V2.1 funding plan symbol drift")
    markers = [
        load_json(path)
        for path in sorted(
            (fetch_root / "markers" / "http").glob("*.complete.json")
        )
    ]
    if not markers or any(
        marker.get("kind") != "rest_funding" for marker in markers
    ):
        raise ResponseContractViolation(
            "V2.1 funding root contains non-funding HTTP markers"
        )
    marker_symbols = {
        str(marker["request"]["request_params"]["symbol"])
        for marker in markers
    }
    if marker_symbols != expected_symbols:
        raise ResponseContractViolation("V2.1 funding marker set incomplete")
    pages = Counter(
        str(marker["request"]["request_params"]["symbol"])
        for marker in markers
    )
    result_rows = report.get("results", [])
    result_by_symbol = {
        str(row["symbol"]): row for row in result_rows
    }
    if (
        len(result_rows) != EXPECTED_FUNDING_SYMBOLS
        or {str(row["symbol"]) for row in result_rows} != expected_symbols
    ):
        raise ResponseContractViolation("V2.1 funding result set drift")
    for row in result_rows:
        symbol = str(row["symbol"])
        if int(row["page_requests"]) != pages[symbol]:
            raise ResponseContractViolation(
                f"V2.1 funding page count drift: {symbol}"
            )
        empty = bool(row["observed_empty_rule_a"])
        if empty != (symbol in OBSERVED_EMPTY_SYMBOLS):
            raise ResponseContractViolation(
                f"V2.1 observed-empty classification drift: {symbol}"
            )
        if empty and (
            int(row["rows"]) != 0
            or int(row["page_requests"]) != 1
            or row["terminal"] != "observed_empty_rule_A_uncovered"
        ):
            raise ResponseContractViolation(
                f"V2.1 observed-empty terminal drift: {symbol}"
            )
        if not empty and int(row["rows"]) <= 0:
            raise ResponseContractViolation(
                f"V2.1 non-empty funding rows missing: {symbol}"
            )
    raw_rows_by_symbol: Counter[str] = Counter()
    starts_by_symbol: dict[str, list[int]] = {}
    window_start = parse_utc_ms(contract["window"]["start_inclusive"])
    window_end = parse_utc_ms(contract["window"]["end_exclusive"])
    for marker in markers:
        request = marker["request"]
        params = request["request_params"]
        symbol = str(params["symbol"])
        if int(params["endTime"]) != window_end - 1:
            raise ResponseContractViolation(
                f"funding end bound drift: {symbol}"
            )
        starts_by_symbol.setdefault(symbol, []).append(
            int(params["startTime"])
        )
        _, body = _load_http_marker(
            fetch_root, str(marker["request_id"])
        )
        artifact = type(
            "FundingArtifact",
            (),
            {"status": int(marker["http_status"]), "body": body},
        )()
        raw_rows, _ = validate_funding_page(
            artifact,
            start_ms=int(params["startTime"]),
            end_exclusive_ms=int(params["endTime"]) + 1,
        )
        raw_rows_by_symbol[symbol] += len(raw_rows)
    for symbol, row in result_by_symbol.items():
        if min(starts_by_symbol.get(symbol, [-1])) != window_start:
            raise ResponseContractViolation(
                f"funding first-page start drift: {symbol}"
            )
        if raw_rows_by_symbol[symbol] != int(row["rows"]):
            raise ResponseContractViolation(
                f"funding raw/report row drift: {symbol}"
            )
        if symbol in OBSERVED_EMPTY_SYMBOLS and raw_rows_by_symbol[symbol] != 0:
            raise ResponseContractViolation(
                f"observed-empty raw rows are non-empty: {symbol}"
            )
    return plan, report


def _kline_frames(
    root: Path,
    contract: Mapping[str, Any],
    carry: Mapping[str, Any],
) -> tuple[dict[tuple[str, str], pd.DataFrame], int]:
    fetch_root = root / V2_FETCH_ROOT_REL
    end_ms = parse_utc_ms(contract["window"]["end_exclusive"])
    maximum_rows = int(
        contract["rest_kline_day_validation"]["maximum_rows"]
    )
    rows_by_key: dict[tuple[str, str], list[list[Any]]] = {}
    path_gap_days = 0
    for item in carry["units"]:
        unit = DayUnit(**item["unit"])
        marker = load_json(root / str(item["day_marker_path"]))
        source = str(marker["source"])
        if source == "path_gap":
            path_gap_days += 1
            continue
        request_id = str(
            marker[
                "rest_request_id"
                if source == "rest"
                else "vision_request_id"
            ]
        )
        _, body = _load_http_marker(fetch_root, request_id)
        if source == "rest":
            artifact = type(
                "RestArtifact",
                (),
                {"status": 200, "body": body},
            )()
            rows, eligible = validate_rest_kline(
                artifact,
                unit,
                window_end_exclusive_ms=end_ms,
                maximum_rows=maximum_rows,
            )
            if eligible:
                raise ResponseContractViolation(
                    "carried REST day became Vision-eligible"
                )
        else:
            rows = parse_vision_archive_v2_1_1(
                body,
                unit,
                window_end_exclusive_ms=end_ms,
                maximum_rows=maximum_rows,
            )
        rows_by_key.setdefault((unit.symbol, unit.timeframe), []).extend(rows)
    return (
        {
            key: _kline_frame(rows, key[0], key[1])
            for key, rows in rows_by_key.items()
        },
        path_gap_days,
    )


def _funding_frames(
    root: Path, report: Mapping[str, Any]
) -> dict[str, pd.DataFrame]:
    fetch_root = root / FETCH_ROOT_REL
    rows_by_symbol: dict[str, list[dict[str, Any]]] = {}
    for path in sorted(
        (fetch_root / "markers" / "http").glob("*.complete.json")
    ):
        marker = load_json(path)
        if marker.get("kind") != "rest_funding":
            raise ResponseContractViolation(
                "non-funding marker entered funding frame build"
            )
        request = marker["request"]
        params = request["request_params"]
        symbol = str(params["symbol"])
        _, body = _load_http_marker(
            fetch_root, str(marker["request_id"])
        )
        artifact = type(
            "FundingArtifact",
            (),
            {"status": int(marker["http_status"]), "body": body},
        )()
        rows, _ = validate_funding_page(
            artifact,
            start_ms=int(params["startTime"]),
            end_exclusive_ms=int(params["endTime"]) + 1,
        )
        rows_by_symbol.setdefault(symbol, []).extend(rows)
    frames: dict[str, pd.DataFrame] = {}
    for row in report["results"]:
        symbol = str(row["symbol"])
        frames[symbol] = funding_frame_for_symbol(
            symbol, rows_by_symbol.get(symbol, [])
        )
    return frames


def typed_empty_funding_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": pd.Series(dtype="int64"),
            "funding_rate": pd.Series(dtype="float64"),
            "symbol": pd.Series(dtype="string"),
        }
    )


def funding_frame_for_symbol(
    symbol: str, rows: list[dict[str, Any]]
) -> pd.DataFrame:
    if symbol in OBSERVED_EMPTY_SYMBOLS:
        if rows:
            raise ResponseContractViolation(
                f"observed-empty raw rows discarded: {symbol}"
            )
        return typed_empty_funding_frame()
    return _funding_frame(rows, symbol)


def build(
    root: Path, *, implementation_seal_sha256: str
) -> dict[str, Any]:
    root = root.resolve()
    contract, _ = load_v2_1_1_contract(root)
    verify_v2_1_1_implementation_seal(root, implementation_seal_sha256)
    sealed_plan = load_sealed_plan(root)
    carry = verify_carry_manifest(
        root, implementation_seal_sha256=implementation_seal_sha256
    )
    funding_plan, funding_report = verify_funding_fetch(
        root,
        contract,
        implementation_seal_sha256=implementation_seal_sha256,
    )
    if set(funding_plan["funding_symbols"]) != set(
        sealed_plan["funding_symbols"]
    ):
        raise ResponseContractViolation("funding plan lineage drift")
    source_root = root / INPUT_SNAPSHOT_REL
    fetch_root = root / FETCH_ROOT_REL
    overlay_root = fetch_root / "parquet"
    overlay_temp = fetch_root / "parquet.tmp"
    merged_root = root / MERGED_ROOT_REL
    merged_temp = merged_root.with_name(f"{merged_root.name}.tmp")
    if any(
        path.exists()
        for path in (overlay_root, overlay_temp, merged_root, merged_temp)
    ):
        raise ResponseContractViolation("V2.1 merge output already exists")
    bounds = ExplicitBounds(DATA_START_MS, AS_OF_EXCLUSIVE_MS)
    verify_manifest(
        root,
        root / INPUT_MANIFEST_REL,
        contract["frozen_inputs"]["input_snapshot_manifest_sha256"],
        allowed_root=source_root,
    )
    fetched_klines, path_gap_days = _kline_frames(
        root, contract, carry
    )
    fetched_funding = _funding_frames(root, funding_report)
    symbols = sorted(str(x) for x in sealed_plan["funding_symbols"])
    stats: dict[str, Any] = {
        "schema_version": "ProductionPublicCoverageBuildReportV2_1",
        "stamp": "NOT_PROMOTION_ELIGIBLE",
        "implementation_seal_sha256": implementation_seal_sha256,
        "carry_manifest_sha256": sha256_file(root / CARRY_MANIFEST_REL),
        "funding_fetch_report_sha256": sha256_file(
            root / FUNDING_FETCH_REPORT_REL
        ),
        "symbols": len(symbols),
        "selection_units": EXPECTED_SELECTION_UNITS,
        "path_gap_days": path_gap_days,
        "observed_empty_symbols": sorted(OBSERVED_EMPTY_SYMBOLS),
        "old_v2_funding_reuse": "FORBIDDEN",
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
                loaded = load_klines(
                    source_root, symbol, timeframe, bounds
                )
                if loaded.duplicate_rows:
                    _assert_existing_kline_duplicates_consistent(
                        kline_paths(source_root, symbol, timeframe),
                        symbol,
                        timeframe,
                        bounds,
                    )
                fetched = fetched_klines.get(
                    (symbol, timeframe), pd.DataFrame()
                )
                merged, overlay, conflicts = _merge_klines(
                    loaded.frame, fetched, symbol, timeframe
                )
                stats["kline_existing"] += len(loaded.frame)
                stats["kline_fetched"] += len(fetched)
                stats["kline_added"] += len(overlay)
                stats["conflicts"] += conflicts
                _write_partitioned(
                    overlay, overlay_temp, "klines", symbol, timeframe
                )
                _write_partitioned(
                    merged, merged_temp, "klines", symbol, timeframe
                )
            loaded_funding = load_funding(source_root, symbol, bounds)
            if loaded_funding.duplicate_rows:
                _assert_existing_funding_duplicates_consistent(
                    funding_paths(source_root, symbol),
                    symbol,
                    bounds,
                )
            fetched = fetched_funding[symbol]
            if symbol in OBSERVED_EMPTY_SYMBOLS:
                if not loaded_funding.frame.empty or not fetched.empty:
                    raise ResponseContractViolation(
                        f"observed-empty funding conflict: {symbol}"
                    )
                merged = loaded_funding.frame.copy()
                overlay = fetched.copy()
                conflicts = 0
            else:
                if fetched.empty:
                    raise ResponseContractViolation(
                        f"fresh funding missing: {symbol}"
                    )
                merged, overlay, conflicts = _merge_funding(
                    loaded_funding.frame, fetched, symbol
                )
            stats["funding_existing"] += len(loaded_funding.frame)
            stats["funding_fetched"] += len(fetched)
            stats["funding_added"] += len(overlay)
            stats["conflicts"] += conflicts
            _write_partitioned(
                overlay, overlay_temp, "funding", symbol
            )
            _write_partitioned(
                merged, merged_temp, "funding", symbol
            )
        if stats["conflicts"]:
            raise ResponseContractViolation(
                f"V2.1 source conflicts: {stats['conflicts']}"
            )
        overlay_files = sorted(overlay_temp.rglob("*.parquet"))
        merged_files = sorted(merged_temp.rglob("*.parquet"))
        overlay_manifest = build_manifest(
            root, overlay_temp, bounds, overlay_files
        )
        overlay_manifest.update(
            {
                "schema_version": "ProductionPublicCoverageOverlayManifestV2_1",
                "stamp": "NOT_PROMOTION_ELIGIBLE",
                "source": (
                    "V2 kline carry-forward + "
                    "fapi.binance.com fresh funding V2.1"
                ),
                "carry_manifest_sha256": stats[
                    "carry_manifest_sha256"
                ],
                "funding_fetch_report_sha256": stats[
                    "funding_fetch_report_sha256"
                ],
                "old_v2_funding_reuse": "FORBIDDEN",
            }
        )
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
        merged_manifest.update(
            {
                "schema_version": "ProductionPublicCoverageMergedManifestV2_1",
                "stamp": "NOT_PROMOTION_ELIGIBLE",
                "source": (
                    f"{INPUT_SNAPSHOT_REL.as_posix()} + "
                    f"{overlay_root.relative_to(root).as_posix()}"
                ),
                "carry_manifest_sha256": stats[
                    "carry_manifest_sha256"
                ],
                "funding_fetch_report_sha256": stats[
                    "funding_fetch_report_sha256"
                ],
            }
        )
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
        stats["overlay_manifest_sha256"] = sha256_file(
            overlay_manifest_path
        )
        stats["merged_manifest_path"] = (
            MERGED_ROOT_REL / "merged_manifest.json"
        ).as_posix()
        stats["merged_manifest_sha256"] = sha256_file(
            merged_manifest_path
        )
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
