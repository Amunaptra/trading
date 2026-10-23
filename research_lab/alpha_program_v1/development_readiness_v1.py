"""Deterministic, read-only Development-readiness profiler.

This module measures whether the shared raw sources (force-order connection
coverage, exact 5-minute open-interest keys, liquidation event counts, and
closed price bars) have enough gapless, chain-verified history to begin
Development-phase research for a symbol.  It never invents a pass/fail
threshold beyond the frozen 30-complete-calendar-day warmup rule already
recorded in ``LiquidationStabilizationForwardMeasurementContractV1``, and it
never reads or reasons about a strategy outcome.  A ``READY`` verdict only
means the underlying evidence is structurally usable; it carries no trading,
signal, or execution authority.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Iterable

from .chain_source_reader import load_verified_rows
from .liquidation_stabilization_forward_capture import (
    DEFAULT_COVERAGE_ROOT,
    DEFAULT_LIQUIDATION_ROOT,
    DEFAULT_OI_ROOT,
)
from .models import canonical_sha256
from .shared_feature_materializer import (
    DEFAULT_KLINE_ROOT,
    TIMEFRAME_MS,
    atomic_write_json,
    coverage_contains,
    load_closed_kline_jsonl,
    now_ms,
)


SCHEMA_VERSION = "DevelopmentReadinessV1"
RUNTIME_AUTHORITY = "NONE"
WARMUP_COMPLETE_DAYS = 30
DAY_MS = 86_400_000
OI_STEP_MS = 300_000
DEFAULT_SYMBOLS = ("BTCUSDT", "ETHUSDT")
DEFAULT_OUTPUT = Path("research_lab/reports/development_readiness_latest.json")
DEFAULT_PRICE_TIMEFRAMES = ("1h", "4h")


def determine_warmup(reference_start_ms: int | None, as_of_ms: int) -> dict[str, Any]:
    """30-complete-calendar-day warmup, measured as exact elapsed time.

    The contract requires 30 COMPLETE days of evidence starting from the
    exact ``reference_start_ms`` instant. A calendar-day-floor comparison
    would count a source that starts mid-day as having a full first day of
    coverage when it does not; this must never report ``complete`` before
    ``as_of_ms - reference_start_ms >= 30 * DAY_MS`` on the nose.
    """
    if reference_start_ms is None:
        return {
            "reference_start_ms": None,
            "complete_days_required": WARMUP_COMPLETE_DAYS,
            "complete_days_elapsed": 0,
            "complete": False,
        }
    elapsed_ms = max(0, int(as_of_ms) - int(reference_start_ms))
    complete_days_elapsed = elapsed_ms // DAY_MS
    return {
        "reference_start_ms": int(reference_start_ms),
        "complete_days_required": WARMUP_COMPLETE_DAYS,
        "complete_days_elapsed": int(complete_days_elapsed),
        "complete": elapsed_ms >= WARMUP_COMPLETE_DAYS * DAY_MS,
    }


def _earliest_coverage_start(coverage_rows: Iterable[dict[str, Any]], symbol: str) -> int | None:
    starts = [
        int(row["interval_start_ms"])
        for row in coverage_rows
        if row.get("connected") is True and symbol in tuple(row.get("covered_symbols") or ())
    ]
    return min(starts) if starts else None


def _earliest_oi_timestamp(oi_rows: Iterable[dict[str, Any]], symbol: str) -> int | None:
    timestamps = [
        int(row["period_end_ms"]) for row in oi_rows if str(row.get("symbol") or "").upper() == symbol
    ]
    return min(timestamps) if timestamps else None


def measure_coverage(
    coverage_rows: list[dict[str, Any]], symbol: str, window_start_ms: int, window_end_ms: int
) -> dict[str, Any]:
    gapless = coverage_contains(coverage_rows, symbol, window_start_ms, window_end_ms)
    return {
        "window_start_ms": window_start_ms,
        "window_end_ms": window_end_ms,
        "gapless": gapless,
        "quality_code": "OK" if gapless else "NOT_READY_COVERAGE_GAP",
    }


def measure_open_interest(
    oi_rows: Iterable[dict[str, Any]], symbol: str, window_start_ms: int, window_end_ms: int
) -> dict[str, Any]:
    present: set[int] = set()
    for row in oi_rows:
        if str(row.get("symbol") or "").upper() != symbol:
            continue
        timestamp = int(row.get("period_end_ms") or 0)
        if window_start_ms <= timestamp <= window_end_ms:
            present.add(timestamp)
    # Expected keys sit on the exact 5-minute epoch grid, not on an offset
    # derived from window_start_ms (which may fall mid-interval when it is
    # inherited from a coverage or OI start time that is not itself grid
    # aligned).
    first_grid_key = -(-window_start_ms // OI_STEP_MS) * OI_STEP_MS
    expected = list(range(first_grid_key, window_end_ms + 1, OI_STEP_MS))
    missing = [ts for ts in expected if ts not in present]
    complete = not missing
    return {
        "window_start_ms": window_start_ms,
        "window_end_ms": window_end_ms,
        "expected_keys": len(expected),
        "present_keys": len(expected) - len(missing),
        "missing_keys": len(missing),
        "first_missing_key_ms": missing[0] if missing else None,
        "complete": complete,
        "quality_code": "OK" if complete else "NOT_READY_OI_EXACT_KEY_MISSING",
    }


def measure_liquidation_events(
    event_rows: Iterable[dict[str, Any]], symbol: str, window_start_ms: int, window_end_ms: int
) -> dict[str, Any]:
    buy = sell = 0
    for row in event_rows:
        if str(row.get("symbol") or "").upper() != symbol:
            continue
        timestamp = int(row.get("exchange_event_time_ms") or 0)
        if not (window_start_ms <= timestamp <= window_end_ms):
            continue
        side = str(row.get("order_side") or "").upper()
        if side == "BUY":
            buy += 1
        elif side == "SELL":
            sell += 1
    return {
        "window_start_ms": window_start_ms,
        "window_end_ms": window_end_ms,
        "buy_count": buy,
        "sell_count": sell,
        "total_count": buy + sell,
    }


def measure_price_bars(
    root: Path, symbol: str, timeframe: str, window_start_ms: int, as_of_ms: int
) -> dict[str, Any]:
    path = root / DEFAULT_KLINE_ROOT / symbol / f"{timeframe}.jsonl"
    if not path.exists():
        return {
            "timeframe": timeframe,
            "available": False,
            "quality_codes": [f"NOT_READY_PRICE_BAR_GAP_{timeframe.upper()}"],
        }
    step = TIMEFRAME_MS[timeframe]
    required_bars = max(1, (as_of_ms - window_start_ms) // step)
    frame, quality = load_closed_kline_jsonl(path, timeframe, as_of_ms=as_of_ms, limit=max(2_000, required_bars + 10))
    codes: list[str] = []
    # A gap must be detected inside the readiness window itself, not hidden
    # by total row count. contiguous_tail_bars is a run anchored at the most
    # recent bar; the window is only truly contiguous if that anchored run
    # reaches back to window_start_ms *and* the run itself reaches forward to
    # as_of_ms (a stale series with no gap inside old history still leaves a
    # gap between the last known bar and "now").
    last_close_time = quality.get("last_close_time")
    contiguous_tail_bars = int(quality.get("contiguous_tail_bars") or 0)
    tail_covers_from_open_time: int | None = None
    reaches_as_of = False
    if last_close_time is not None and contiguous_tail_bars > 0:
        last_open_time = int(last_close_time) - step + 1
        tail_covers_from_open_time = last_open_time - (contiguous_tail_bars - 1) * step
        reaches_as_of = (as_of_ms - int(last_close_time)) < step
    tail_reaches_window_start = tail_covers_from_open_time is not None and tail_covers_from_open_time <= window_start_ms
    covers_window = tail_reaches_window_start and reaches_as_of
    if not covers_window:
        codes.append(f"NOT_READY_PRICE_BAR_GAP_{timeframe.upper()}")
    quarantine_boundary = quality.get("quarantined_through_open_time")
    quarantine_in_window = quarantine_boundary is not None and int(quarantine_boundary) >= window_start_ms
    if quarantine_in_window:
        codes.append(f"NOT_READY_PRICE_BAR_QUARANTINE_IN_WINDOW_{timeframe.upper()}")
    return {
        "timeframe": timeframe,
        "available": True,
        "required_bars": int(required_bars),
        "contiguous_tail_bars": contiguous_tail_bars,
        "contiguous_tail_covers_from_open_time": tail_covers_from_open_time,
        "last_close_time": last_close_time,
        "covers_window": covers_window,
        "quarantined_through_open_time": quarantine_boundary,
        "quality_codes": sorted(set(codes)) if codes else ["OK"],
    }


def build_symbol_readiness(
    root: Path,
    symbol: str,
    *,
    coverage_rows: list[dict[str, Any]],
    oi_rows: list[dict[str, Any]],
    liquidation_rows: list[dict[str, Any]],
    as_of_ms: int,
    price_timeframes: Iterable[str] = DEFAULT_PRICE_TIMEFRAMES,
) -> dict[str, Any]:
    coverage_start = _earliest_coverage_start(coverage_rows, symbol)
    oi_start = _earliest_oi_timestamp(oi_rows, symbol)
    candidates = [value for value in (coverage_start, oi_start) if value is not None]
    reference_start_ms = max(candidates) if candidates else None
    warmup = determine_warmup(reference_start_ms, as_of_ms)

    reason_codes: list[str] = []
    if reference_start_ms is None:
        reason_codes.append("NOT_READY_MISSING_SOURCE_DATA")
    if not warmup["complete"]:
        reason_codes.append("NOT_READY_WARMUP_INCOMPLETE")

    window_start_ms = reference_start_ms if reference_start_ms is not None else as_of_ms
    window_start_ms = min(window_start_ms, as_of_ms)

    coverage_measure = measure_coverage(coverage_rows, symbol, window_start_ms, as_of_ms)
    if coverage_measure["quality_code"] != "OK":
        reason_codes.append(coverage_measure["quality_code"])

    oi_measure = measure_open_interest(oi_rows, symbol, window_start_ms, as_of_ms)
    if oi_measure["quality_code"] != "OK":
        reason_codes.append(oi_measure["quality_code"])

    event_measure = measure_liquidation_events(liquidation_rows, symbol, window_start_ms, as_of_ms)

    price_measures: dict[str, Any] = {}
    for timeframe in price_timeframes:
        measure = measure_price_bars(root, symbol, timeframe, window_start_ms, as_of_ms)
        price_measures[timeframe] = measure
        reason_codes.extend(code for code in measure["quality_codes"] if code != "OK")

    ready = warmup["complete"] and not reason_codes
    return {
        "symbol": symbol,
        "warmup": warmup,
        "coverage": coverage_measure,
        "open_interest": oi_measure,
        "liquidation_events": event_measure,
        "price_bars": price_measures,
        "ready": ready,
        "reason_codes": sorted(set(reason_codes)),
    }


def build_readiness_report(
    root: Path,
    symbols: Iterable[str],
    *,
    as_of_ms: int | None = None,
    price_timeframes: Iterable[str] = DEFAULT_PRICE_TIMEFRAMES,
) -> dict[str, Any]:
    as_of = int(as_of_ms if as_of_ms is not None else now_ms())
    coverage_paths = sorted((root / DEFAULT_COVERAGE_ROOT).glob("date=*/coverage.jsonl"))
    oi_paths = sorted((root / DEFAULT_OI_ROOT).glob("date=*/observations.jsonl"))
    liquidation_paths = sorted((root / DEFAULT_LIQUIDATION_ROOT).glob("date=*/events.jsonl"))

    coverage_rows, coverage_chain_status = load_verified_rows(coverage_paths)
    oi_rows, oi_chain_status = load_verified_rows(oi_paths)
    liquidation_rows, liquidation_chain_status = load_verified_rows(liquidation_paths)
    chain_status = {
        "coverage": coverage_chain_status,
        "open_interest": oi_chain_status,
        "liquidation": liquidation_chain_status,
    }

    global_reason_codes: list[str] = []
    if not chain_status["coverage"]["ok"]:
        global_reason_codes.append("NOT_READY_CHAIN_INTEGRITY_COVERAGE")
    if not chain_status["open_interest"]["ok"]:
        global_reason_codes.append("NOT_READY_CHAIN_INTEGRITY_OPEN_INTEREST")
    if not chain_status["liquidation"]["ok"]:
        global_reason_codes.append("NOT_READY_CHAIN_INTEGRITY_LIQUIDATION")

    symbol_reports: dict[str, Any] = {}
    for raw_symbol in symbols:
        symbol = str(raw_symbol).upper().strip()
        symbol_reports[symbol] = build_symbol_readiness(
            root,
            symbol,
            coverage_rows=coverage_rows,
            oi_rows=oi_rows,
            liquidation_rows=liquidation_rows,
            as_of_ms=as_of,
            price_timeframes=price_timeframes,
        )

    overall_reason_codes = sorted(
        set(global_reason_codes)
        | {code for report in symbol_reports.values() for code in report["reason_codes"]}
    )
    overall_ready = (
        not global_reason_codes
        and bool(symbol_reports)
        and all(report["ready"] for report in symbol_reports.values())
    )

    identity = {
        "schema_version": SCHEMA_VERSION,
        "as_of_ms": as_of,
        "symbols": symbol_reports,
        "chain_status": chain_status,
        "overall_status": "READY" if overall_ready else "NOT_READY",
        "reason_codes": overall_reason_codes,
    }
    return {
        **identity,
        "report_hash": canonical_sha256(identity),
        "runtime_authority": RUNTIME_AUTHORITY,
        "strategy_decision_authority": False,
        "execution_authority": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--as-of-ms", type=int, default=None)
    parser.add_argument("--print", action="store_true", dest="print_payload")
    args = parser.parse_args()
    symbols = [item.strip().upper() for item in args.symbols.split(",") if item.strip()]
    payload = build_readiness_report(args.root, symbols, as_of_ms=args.as_of_ms)
    output = args.output if args.output.is_absolute() else args.root / args.output
    atomic_write_json(output, payload)
    if args.print_payload:
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
