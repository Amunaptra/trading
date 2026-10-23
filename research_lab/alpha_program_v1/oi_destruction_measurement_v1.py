"""Point-in-time open-interest destruction measurement per completed liquidation bin.

Each completed 15-minute liquidation bin's boundaries are already exact
5-minute grid points, so the pre/post open-interest reference values are
looked up by exact ``period_end_ms`` match only -- never nearest-neighbor,
never forward-filled.  A missing exact value fails the measurement closed
(``UNAVAILABLE_MISSING_EXACT_5M_KEY``); it is never treated as zero or
carried forward.  This module reports a numeric change measurement only.  It
does not select a destruction threshold and does not classify a trade or
liquidation event as confirmed/unconfirmed.

Schema V2 -- as-of receipt-time correctness.  A raw OI observation's
``received_at_ms`` records when that observation actually arrived, which is
routinely later than its own ``period_end_ms``.  ``index_oi_by_exact_timestamp``
now requires an explicit ``as_of_ms`` cutoff and filters every candidate row
by receipt time *before* any duplicate/conflict decision: a row received
after ``as_of_ms``, or with a missing/invalid ``received_at_ms``, was not
knowable as of that cutoff and is dropped before it can affect a
duplicate/conflict outcome for its exact key, so a late arrival can never
retroactively change an earlier as-of view.  Among the remaining as-of-valid
rows for one exact key, same-value duplicates resolve deterministically to
the earliest valid receipt (tie-broken by source hash); two or more distinct
values make that key a sticky conflict, independent of arrival order.

``measure_oi_destruction`` reports ``knowledge_time`` -- the earliest time at
which this measurement's pre/post OI evidence was itself knowable, i.e.
``max(bin_end_ms, pre_received_at_ms, post_received_at_ms)`` -- but only when
the measurement is ``valid``.  A reference whose receipt time is missing or
invalid can never produce a valid-looking measurement with a fabricated
knowledge time: it fails closed (``UNAVAILABLE_MISSING_RECEIPT_TIMESTAMP``),
``valid`` is ``False`` and ``knowledge_time`` is ``None``.  This only covers
the OI reference pair; it does not certify that the event bin's own
coverage/liquidation-chain evidence was knowable at the same time, and it
does not claim the whole measurement chain is causal end-to-end.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Iterable

from .chain_source_reader import load_verified_rows
from .liquidation_bin_aggregator_v1 import (
    DEFAULT_LOOKBACK_BINS,
    DEFAULT_SYMBOLS,
    build_bins_with_tail_rank,
)
from .liquidation_stabilization_forward_capture import (
    DEFAULT_COVERAGE_ROOT,
    DEFAULT_LIQUIDATION_ROOT,
    DEFAULT_OI_ROOT,
)
from .models import canonical_sha256
from .shared_feature_materializer import atomic_write_json, now_ms


SCHEMA_VERSION = "OIDestructionMeasurementV2"
RUNTIME_AUTHORITY = "NONE"
DEFAULT_OUTPUT = Path("research_lab/reports/oi_destruction_measurements_latest.json")


def _finite_positive(value: Any) -> bool:
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        return False
    return math.isfinite(parsed) and parsed > 0.0


def _valid_received_at_ms(value: Any) -> int | None:
    """Parse a strict, non-truncating integer receipt timestamp, or ``None``.

    ``bool`` is rejected even though it is a Python ``int`` subclass. A float
    is only accepted when finite and exactly integral (e.g. ``300000.0``); a
    fractional value (e.g. ``300000.5``) is rejected rather than silently
    truncated, since truncation would fabricate a receipt time that was
    never actually observed.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, float):
        if not math.isfinite(value) or value != int(value):
            return None
        parsed = int(value)
    else:
        return None
    return parsed if parsed >= 0 else None


def index_oi_by_exact_timestamp(
    oi_rows: Iterable[dict[str, Any]],
    symbol: str,
    *,
    as_of_ms: int,
) -> dict[int, dict[str, Any]]:
    """Build the as-of exact-timestamp OI index for ``symbol``.

    As-of receipt filtering happens before any duplicate/conflict decision:
    a row whose ``received_at_ms`` is missing, invalid, or strictly after
    ``as_of_ms`` was not knowable as of this cutoff and is dropped before it
    can be compared against any other row sharing its exact key.
    """
    valid_as_of_ms = _valid_received_at_ms(as_of_ms)
    if valid_as_of_ms is None:
        raise ValueError(f"invalid as_of_ms: {as_of_ms!r}")
    candidates: dict[int, list[dict[str, Any]]] = {}
    for row in oi_rows:
        if str(row.get("symbol") or "").upper() != symbol:
            continue
        timestamp = _valid_received_at_ms(row.get("period_end_ms"))
        raw_value = row.get("sum_open_interest_value")
        # NaN/Inf must be rejected explicitly: `nan <= 0.0` is False, so a
        # bare non-positive check silently lets a non-finite value through.
        if timestamp is None or timestamp <= 0 or not _finite_positive(raw_value):
            continue
        received_at_ms = _valid_received_at_ms(row.get("received_at_ms"))
        if received_at_ms is None or received_at_ms > valid_as_of_ms:
            continue
        candidates.setdefault(timestamp, []).append(
            {
                "value": float(raw_value),
                "received_at_ms": received_at_ms,
                "source_observation_sha256": row.get("source_observation_sha256"),
            }
        )

    indexed: dict[int, dict[str, Any]] = {}
    for timestamp, rows in candidates.items():
        # Deterministic resolution order: earliest valid receipt first,
        # tie-broken by source hash so equal-timestamp receipts resolve
        # identically regardless of input file iteration order.
        rows.sort(key=lambda item: (item["received_at_ms"], str(item["source_observation_sha256"])))
        distinct_values = {item["value"] for item in rows}
        if len(distinct_values) > 1:
            # Sticky conflict: computed over the whole as-of-filtered set,
            # not iteration order, so a later same-value receipt can never
            # clear a conflict already established by other receipts.
            indexed[timestamp] = {
                "value": None,
                "conflict": True,
                "received_at_ms": rows[-1]["received_at_ms"],
            }
            continue
        earliest = rows[0]
        indexed[timestamp] = {
            "value": earliest["value"],
            "received_at_ms": earliest["received_at_ms"],
            "source_observation_sha256": earliest["source_observation_sha256"],
        }
    return indexed


def _exact_reference(oi_by_timestamp: dict[int, dict[str, Any]], timestamp_ms: int) -> dict[str, Any]:
    record = oi_by_timestamp.get(timestamp_ms)
    if record is None:
        return {
            "period_end_ms": timestamp_ms,
            "value": None,
            "quality_code": "UNAVAILABLE_MISSING_EXACT_5M_KEY",
            "source_observation_sha256": None,
            "received_at_ms": None,
        }
    if record.get("conflict"):
        return {
            "period_end_ms": timestamp_ms,
            "value": None,
            "quality_code": "UNAVAILABLE_CONFLICTING_EXACT_5M_KEY",
            "source_observation_sha256": None,
            "received_at_ms": _valid_received_at_ms(record.get("received_at_ms")),
        }
    received_at_ms = _valid_received_at_ms(record.get("received_at_ms"))
    if received_at_ms is None:
        # A record whose value looks clean but whose receipt time is
        # missing/invalid must never be reported as a usable, valid-looking
        # reference: that would fabricate a knowledge time that was never
        # actually true.
        return {
            "period_end_ms": timestamp_ms,
            "value": None,
            "quality_code": "UNAVAILABLE_MISSING_RECEIPT_TIMESTAMP",
            "source_observation_sha256": None,
            "received_at_ms": None,
        }
    return {
        "period_end_ms": timestamp_ms,
        "value": record["value"],
        "quality_code": "OK",
        "source_observation_sha256": record.get("source_observation_sha256"),
        "received_at_ms": received_at_ms,
    }


def measure_oi_destruction(
    oi_by_timestamp: dict[int, dict[str, Any]],
    symbol: str,
    *,
    bin_start_ms: int,
    bin_end_ms: int,
    bin_coverage_status: str = "COVERED",
    bin_quality_codes: Iterable[str] = (),
) -> dict[str, Any]:
    pre = _exact_reference(oi_by_timestamp, bin_start_ms)
    post = _exact_reference(oi_by_timestamp, bin_end_ms)
    event_bin_available = bin_coverage_status == "COVERED"
    valid = event_bin_available and pre["quality_code"] == "OK" and post["quality_code"] == "OK"
    # An unavailable event bin (coverage gap or unverified liquidation
    # chain) must not produce a valid-looking OI change tied to that
    # timeline position, even when the OI values themselves are fine.
    change_pct = (post["value"] / pre["value"] - 1.0) * 100.0 if valid else None
    # knowledge_time is only meaningful once every input it depends on is
    # itself known; an invalid measurement never reports a fabricated
    # knowledge time.
    knowledge_time = max(bin_end_ms, pre["received_at_ms"], post["received_at_ms"]) if valid else None
    identity = {
        "schema_version": SCHEMA_VERSION,
        "symbol": symbol,
        "pre_period_end_ms": pre["period_end_ms"],
        "post_period_end_ms": post["period_end_ms"],
        "pre_value": pre["value"],
        "post_value": post["value"],
        # The hash must depend on the evidence context, not only the raw
        # numeric values, so a conflict-flagged/missing/receipt-unknown
        # reference cannot collide with a clean OK one that happens to
        # share a timestamp, and so an unavailable event bin is
        # distinguishable.
        "pre_quality_code": pre["quality_code"],
        "post_quality_code": post["quality_code"],
        "pre_received_at_ms": pre["received_at_ms"],
        "post_received_at_ms": post["received_at_ms"],
        "pre_source_observation_sha256": pre["source_observation_sha256"],
        "post_source_observation_sha256": post["source_observation_sha256"],
        "event_bin_coverage_status": bin_coverage_status,
    }
    quality_codes = sorted(
        {pre["quality_code"], post["quality_code"], *bin_quality_codes} - {"OK"}
    ) or ["OK"]
    return {
        "schema_version": SCHEMA_VERSION,
        "symbol": symbol,
        "bin_start_ms": bin_start_ms,
        "bin_end_ms": bin_end_ms,
        "knowledge_time": knowledge_time,
        "event_bin_coverage_status": bin_coverage_status,
        "pre_oi": pre,
        "post_oi": post,
        "change_pct": change_pct,
        "valid": valid,
        "quality_codes": quality_codes,
        "observation_sha256": canonical_sha256(identity),
        "provenance": "binance_usdm.open_interest_5m.v1",
    }


def build_oi_destruction_report(
    root: Path,
    symbols: Iterable[str],
    *,
    as_of_ms: int | None = None,
    output_bins: int = DEFAULT_LOOKBACK_BINS,
) -> dict[str, Any]:
    if as_of_ms is None:
        as_of = now_ms()
    else:
        as_of = _valid_received_at_ms(as_of_ms)
        if as_of is None:
            raise ValueError(f"invalid as_of_ms: {as_of_ms!r}")
    liquidation_paths = sorted((root / DEFAULT_LIQUIDATION_ROOT).glob("date=*/events.jsonl"))
    coverage_paths = sorted((root / DEFAULT_COVERAGE_ROOT).glob("date=*/coverage.jsonl"))
    oi_paths = sorted((root / DEFAULT_OI_ROOT).glob("date=*/observations.jsonl"))
    events, liquidation_chain_status = load_verified_rows(liquidation_paths)
    coverage_rows, coverage_chain_status = load_verified_rows(coverage_paths)
    oi_rows, oi_chain_status = load_verified_rows(oi_paths)
    chain_status = {
        "liquidation": liquidation_chain_status,
        "coverage": coverage_chain_status,
        "open_interest": oi_chain_status,
    }
    liquidation_chain_ok = bool(liquidation_chain_status["ok"])

    symbol_measurements: dict[str, Any] = {}
    for raw_symbol in symbols:
        symbol = str(raw_symbol).upper().strip()
        symbol_events = [row for row in events if str(row.get("symbol") or "").upper() == symbol]
        bins = build_bins_with_tail_rank(
            symbol_events,
            coverage_rows,
            symbol,
            as_of_ms=as_of,
            output_bins=output_bins,
            tail_history_bins=0,
            liquidation_chain_ok=liquidation_chain_ok,
        )
        oi_by_timestamp = index_oi_by_exact_timestamp(oi_rows, symbol, as_of_ms=as_of)
        symbol_measurements[symbol] = [
            measure_oi_destruction(
                oi_by_timestamp,
                symbol,
                bin_start_ms=bin_row["bin_start_ms"],
                bin_end_ms=bin_row["bin_end_ms"],
                bin_coverage_status=bin_row["coverage_status"],
                bin_quality_codes=bin_row.get("quality_codes") or (),
            )
            for bin_row in bins
        ]
    identity = {
        "schema_version": SCHEMA_VERSION,
        "as_of_ms": as_of,
        "symbols": symbol_measurements,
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
    payload = build_oi_destruction_report(
        args.root, symbols, as_of_ms=args.as_of_ms, output_bins=args.output_bins
    )
    output = args.output if args.output.is_absolute() else args.root / args.output
    atomic_write_json(output, payload)
    if args.print_payload:
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
