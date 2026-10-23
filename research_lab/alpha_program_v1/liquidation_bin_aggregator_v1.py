"""Completed UTC 15-minute liquidation event bin aggregator.

Builds completed 15-minute bins of Binance USD-M force-order snapshot events
plus the independent connection-coverage ledger.  A bin's BUY/SELL notional
and counts are reported as a measured zero only when the exact bin interval
has gapless durable connection coverage; otherwise the bin is UNAVAILABLE and
never silently reported as zero.  Tail-rank telemetry ranks the current bin's
SELL notional against strictly earlier, fully covered bins only; it exposes
its own warmup/unavailable state and never selects or gates on a tail
threshold.  No raw event payload is copied into the output.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Iterable

from .chain_source_reader import load_verified_rows
from .development_readiness_v1 import DAY_MS, WARMUP_COMPLETE_DAYS
from .liquidation_stabilization_forward_capture import (
    DEFAULT_COVERAGE_ROOT,
    DEFAULT_LIQUIDATION_ROOT,
)
from .models import canonical_sha256
from .shared_feature_materializer import atomic_write_json, coverage_contains, now_ms


def _finite(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


SCHEMA_VERSION = "LiquidationBin15mAggregateV1"
RUNTIME_AUTHORITY = "NONE"
BIN_STEP_MS = 900_000
DEFAULT_SYMBOLS = ("BTCUSDT", "ETHUSDT")
DEFAULT_OUTPUT = Path("research_lab/reports/liquidation_15m_bins_latest.json")
DEFAULT_LOOKBACK_BINS = 96  # 24h of completed 15m bins in the bounded latest report
TAIL_RANK_LOOKBACK_BINS = 2_880  # 30 days of 15m bins used for the tail-rank history window
BINS_PER_DAY = DAY_MS // BIN_STEP_MS  # 96
WARMUP_COMPLETE_BINS = WARMUP_COMPLETE_DAYS * BINS_PER_DAY  # 2,880 strictly-prior consecutive valid bins


def completed_bin_starts(as_of_ms: int, *, count: int, step_ms: int = BIN_STEP_MS) -> list[int]:
    """Return the `count` most recent fully completed bin start times at or before as_of_ms."""
    last_completed_start = ((int(as_of_ms) // step_ms) - 1) * step_ms
    if last_completed_start < 0:
        return []
    starts = [last_completed_start - i * step_ms for i in range(count)]
    return sorted(start for start in starts if start >= 0)


def aggregate_bin(
    events: Iterable[dict[str, Any]],
    coverage_rows: Iterable[dict[str, Any]],
    symbol: str,
    *,
    bin_start_ms: int,
    step_ms: int = BIN_STEP_MS,
    liquidation_chain_ok: bool = True,
) -> dict[str, Any]:
    bin_end_ms = bin_start_ms + step_ms
    base = {
        "schema_version": "LiquidationBin15mV1",
        "symbol": symbol,
        "bin_start_ms": bin_start_ms,
        "bin_end_ms": bin_end_ms,
        "provenance": "binance_usdm.force_order_snapshot.v1",
    }
    if not liquidation_chain_ok:
        # An unverified/malformed event chain must never be silently read as
        # "zero events during a covered window". The event count itself is
        # unknown, independent of whether connection coverage is gapless.
        return {
            **base,
            "coverage_status": "UNAVAILABLE",
            "buy_notional": None,
            "buy_count": None,
            "sell_notional": None,
            "sell_count": None,
            "quality_codes": ["UNAVAILABLE_LIQUIDATION_CHAIN_INTEGRITY"],
        }
    covered = coverage_contains(coverage_rows, symbol, bin_start_ms, bin_end_ms)
    base["coverage_status"] = "COVERED" if covered else "UNAVAILABLE"
    if not covered:
        return {
            **base,
            "buy_notional": None,
            "buy_count": None,
            "sell_notional": None,
            "sell_count": None,
            "quality_codes": ["UNAVAILABLE_DURABLE_CONNECTION_COVERAGE"],
        }
    buy_notional = sell_notional = 0.0
    buy_count = sell_count = 0
    invalid_event_found = False
    for row in events:
        if str(row.get("symbol") or "").upper() != symbol:
            continue
        raw_timestamp = row.get("exchange_event_time_ms")
        try:
            timestamp = int(raw_timestamp)
        except (TypeError, ValueError):
            # A malformed timestamp cannot be ruled out as belonging to this
            # bin's window, so it is treated as an in-bin candidate: the
            # aggregate for this bin cannot be trusted.
            invalid_event_found = True
            continue
        if not (bin_start_ms <= timestamp < bin_end_ms):
            continue
        side = str(row.get("order_side") or "").upper()
        raw_notional = row.get("notional")
        if not _finite(raw_notional) or float(raw_notional) < 0:
            # A non-finite/negative notional inside this bin's window makes
            # the whole bin's aggregate untrustworthy; it must not silently
            # drop to a partial (still-COVERED, still-"OK") sum. Eligibility
            # is coverage *plus* valid aggregate quality, not coverage alone.
            invalid_event_found = True
            continue
        notional = float(raw_notional)
        if side == "BUY":
            buy_notional += notional
            buy_count += 1
        elif side == "SELL":
            sell_notional += notional
            sell_count += 1
    if invalid_event_found:
        return {
            **base,
            "coverage_status": "UNAVAILABLE",
            "buy_notional": None,
            "buy_count": None,
            "sell_notional": None,
            "sell_count": None,
            "quality_codes": ["UNAVAILABLE_INVALID_EVENT_DATA"],
        }
    return {
        **base,
        "buy_notional": buy_notional,
        "buy_count": buy_count,
        "sell_notional": sell_notional,
        "sell_count": sell_count,
        "quality_codes": ["OK"],
    }


def compute_tail_rank(history_sell_notional: list[float], current: float) -> float:
    """Fraction of strictly-prior eligible bins whose SELL notional is <= current."""
    if not history_sell_notional:
        return 0.0
    at_or_below = sum(1 for value in history_sell_notional if value <= current)
    return at_or_below / len(history_sell_notional)


def build_bins_with_tail_rank(
    events: list[dict[str, Any]],
    coverage_rows: list[dict[str, Any]],
    symbol: str,
    *,
    as_of_ms: int,
    output_bins: int = DEFAULT_LOOKBACK_BINS,
    tail_history_bins: int = TAIL_RANK_LOOKBACK_BINS,
    liquidation_chain_ok: bool = True,
) -> list[dict[str, Any]]:
    """Attach tail-rank telemetry using only an unbroken run of covered bins.

    Warmup and the percentile history pool are both derived from the actual
    consecutive-covered segment ending at the current bin, not from the
    requested lookback window. Any uncovered/unavailable bin (a real gap, an
    invalid-event aggregate, or a broken liquidation chain) restarts the
    segment: neither the elapsed-time clock nor the history pool carries
    across the gap. Warmup requires *both* actual elapsed wall-clock time
    (not a day-boundary-crossing count, which can overcount a run that
    started late in a calendar day) and at least ``WARMUP_COMPLETE_BINS``
    strictly-prior consecutive valid bins actually observed.
    """
    all_starts = completed_bin_starts(as_of_ms, count=output_bins + tail_history_bins)
    bins = [
        aggregate_bin(events, coverage_rows, symbol, bin_start_ms=start, liquidation_chain_ok=liquidation_chain_ok)
        for start in all_starts
    ]
    output: list[dict[str, Any]] = []
    history: list[float] = []
    run_start_ms: int | None = None
    output_start_index = max(0, len(bins) - output_bins)
    for index, bin_row in enumerate(bins):
        covered_eligible = bin_row["coverage_status"] == "COVERED"
        if covered_eligible:
            if run_start_ms is None:
                run_start_ms = bin_row["bin_start_ms"]
        else:
            # A gap (uncovered bin, invalid-event aggregate, or unverified
            # chain) breaks the consecutive-eligible segment. Both the
            # warmup clock and the percentile history pool restart from the
            # next covered bin.
            run_start_ms = None
            history = []
        if index >= output_start_index:
            elapsed_ms = 0
            if run_start_ms is not None:
                elapsed_ms = max(0, bin_row["bin_start_ms"] - run_start_ms)
            warmup_complete = (
                run_start_ms is not None
                and elapsed_ms >= WARMUP_COMPLETE_DAYS * DAY_MS
                and len(history) >= WARMUP_COMPLETE_BINS
            )
            if not covered_eligible:
                tail_state = "UNAVAILABLE"
                percentile = None
            elif not warmup_complete:
                tail_state = "WARMUP"
                percentile = None
            else:
                tail_state = "OK"
                percentile = compute_tail_rank(history, bin_row["sell_notional"])
            output.append(
                {
                    **bin_row,
                    "tail_rank": {
                        "sell_notional_percentile": percentile,
                        "eligible_history_bins": len(history),
                        "eligible_run_start_ms": run_start_ms,
                        "warmup_complete_days_elapsed": elapsed_ms // DAY_MS,
                        "warmup_complete_days_required": WARMUP_COMPLETE_DAYS,
                        "warmup_complete_bins_required": WARMUP_COMPLETE_BINS,
                        "state": tail_state,
                    },
                }
            )
        if covered_eligible:
            history.append(bin_row["sell_notional"])
    return output


def build_liquidation_bin_report(
    root: Path,
    symbols: Iterable[str],
    *,
    as_of_ms: int | None = None,
    output_bins: int = DEFAULT_LOOKBACK_BINS,
    tail_history_bins: int = TAIL_RANK_LOOKBACK_BINS,
) -> dict[str, Any]:
    as_of = int(as_of_ms if as_of_ms is not None else now_ms())
    liquidation_paths = sorted((root / DEFAULT_LIQUIDATION_ROOT).glob("date=*/events.jsonl"))
    coverage_paths = sorted((root / DEFAULT_COVERAGE_ROOT).glob("date=*/coverage.jsonl"))
    events, liquidation_chain_status = load_verified_rows(liquidation_paths)
    coverage_rows, coverage_chain_status = load_verified_rows(coverage_paths)
    chain_status = {"liquidation": liquidation_chain_status, "coverage": coverage_chain_status}
    liquidation_chain_ok = bool(liquidation_chain_status["ok"])
    symbol_bins: dict[str, Any] = {}
    for raw_symbol in symbols:
        symbol = str(raw_symbol).upper().strip()
        symbol_events = [row for row in events if str(row.get("symbol") or "").upper() == symbol]
        symbol_bins[symbol] = build_bins_with_tail_rank(
            symbol_events,
            coverage_rows,
            symbol,
            as_of_ms=as_of,
            output_bins=output_bins,
            tail_history_bins=tail_history_bins,
            liquidation_chain_ok=liquidation_chain_ok,
        )
    identity = {
        "schema_version": SCHEMA_VERSION,
        "as_of_ms": as_of,
        "bin_step_ms": BIN_STEP_MS,
        "symbols": symbol_bins,
        "chain_status": chain_status,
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
    parser.add_argument("--output-bins", type=int, default=DEFAULT_LOOKBACK_BINS)
    parser.add_argument("--print", action="store_true", dest="print_payload")
    args = parser.parse_args()
    symbols = [item.strip().upper() for item in args.symbols.split(",") if item.strip()]
    payload = build_liquidation_bin_report(
        args.root, symbols, as_of_ms=args.as_of_ms, output_bins=args.output_bins
    )
    output = args.output if args.output.is_absolute() else args.root / args.output
    atomic_write_json(output, payload)
    if args.print_payload:
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
