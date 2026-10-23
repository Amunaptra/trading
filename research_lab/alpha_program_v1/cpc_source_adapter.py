"""Pure receipt-aware CPC input normalization; no live bindings or IO.

OI input is BinanceUsdmOpenInterest5mV1 from shared forward capture. Its
period_end_ms is the upstream sample timestamp, NOT a proven candle close.
Only exact UTC epoch 15m grid samples survive; no rounding, averaging, filling
or shifting. Consumers must group outputs by symbol before frozen features.
Missing samples remain gaps: frozen oi_regular_6h must still be checked.

Funding input contract CPCFundingObservationV1 is a NEW pure interchange
contract, not a claim that a live funding collector exists: schema_version,
symbol, timestamp (actual funding observation event ms), received_at_ms,
funding_rate and nonempty source_ref. Receipt must be real capture knowledge
time, never reconstructed from event time. Numeric values may be finite
numbers or decimal strings (shared OI uses decimal strings); bool is invalid.

Cutoffs precede value validation and duplicate resolution. Equal observations
retain earliest receipt, then lexicographic source reference. Conflicting or
malformed visible observations poison their identifiable (symbol,event) key.
Diagnostics retain input index; rows are deterministic independent of order.
rejected_keys retains visible identifiable on-grid exclusions, including keys
without any valid observation, so consumers cannot silently use older samples.
Callers own persistence, source authenticity and snapshot identity.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

VERSION = "cpc_source_adapter_v1"
GRID_MS = 900_000


def _time(value: Any) -> bool:
    return type(value) is int and value >= 0


def _value(value: Any) -> Decimal | None:
    if type(value) not in (int, float, str):
        return None
    try:
        number = Decimal(str(value))
        converted = float(number)
        return number if (number.is_finite() and math.isfinite(converted)
                          and (number == 0 or converted != 0)) else None
    except (InvalidOperation, ValueError, OverflowError):
        return None


def _normalize(rows: Any, *, decision_time: int, as_of_ms: int,
               kind: str) -> dict[str, Any]:
    result: dict[str, Any] = {"version": VERSION, "rows": [],
                              "diagnostics": [], "reasons": [], "rejected_keys": []}
    if not _time(decision_time) or not _time(as_of_ms) or as_of_ms < decision_time:
        result["reasons"] = ["invalid_cutoffs"]
        return result
    if not isinstance(rows, (list, tuple)):
        result["reasons"] = ["invalid_rows"]
        return result
    oi = kind == "oi"
    event_field = "period_end_ms" if oi else "timestamp"
    value_field = "sum_open_interest" if oi else "funding_rate"
    ref_field = "source_observation_sha256" if oi else "source_ref"
    schema = "BinanceUsdmOpenInterest5mV1" if oi else "CPCFundingObservationV1"
    groups: dict[tuple[str, int], list[tuple[Decimal, dict[str, Any]]]] = {}
    poisoned: set[tuple[str, int]] = set()

    def reject(index: int, reason: str) -> None:
        result["diagnostics"].append({"input_index": index, "reason": reason})

    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            reject(index, "invalid_row")
            continue
        event, receipt = row.get(event_field), row.get("received_at_ms")
        # A late correction cannot invalidate information available at cutoff.
        if _time(receipt) and receipt > as_of_ms:
            reject(index, "receipt_after_as_of")
            continue
        if _time(event) and event > decision_time:
            reject(index, "event_after_decision")
            continue
        symbol = row.get("symbol")
        if not isinstance(symbol, str) or not symbol or symbol != symbol.strip().upper() or not _time(event):
            reject(index, "invalid_identity")
            continue
        key = (symbol, event)
        if oi and event % GRID_MS:
            reject(index, "oi_off_15m_grid")
            continue
        if not _time(receipt) or receipt < event:
            poisoned.add(key)
            reject(index, "invalid_receipt")
            continue
        reference = row.get(ref_field)
        number = _value(row.get(value_field))
        reason = None
        if row.get("schema_version") != schema:
            reason = "invalid_schema"
        elif oi and (row.get("period") != "5m" or row.get("source") != "binance_usdm_open_interest_statistics"):
            reason = "invalid_oi_source_or_period"
        elif not isinstance(reference, str) or not reference.strip():
            reason = "missing_source_reference"
        elif number is None or (oi and number <= 0):
            reason = "invalid_numeric_value"
        if reason:
            poisoned.add(key)
            reject(index, reason)
            continue
        normalized = {"symbol": symbol, "timestamp": event,
                      "open_interest" if oi else "funding_rate": float(number),
                      "received_at_ms": receipt, "source_ref": reference,
                      "source_schema_version": schema,
                      "source_timestamp_field": event_field,
                      "timestamp_semantics": "upstream_sample_boundary_unverified" if oi else "funding_observation_event",
                      "as_of_ms": as_of_ms}
        groups.setdefault(key, []).append((number, normalized))
    for key, observations in sorted(groups.items()):
        if key in poisoned or len({value for value, _ in observations}) != 1:
            result["diagnostics"].append({"symbol": key[0], "timestamp": key[1],
                "reason": "invalid_observation_at_key" if key in poisoned else "conflicting_observations"})
            poisoned.add(key)
            continue
        result["rows"].append(min((row for _, row in observations),
                                 key=lambda row: (row["received_at_ms"], row["source_ref"])))
    result["rejected_keys"] = [{"symbol": symbol, "timestamp": event}
                               for symbol, event in sorted(poisoned)]
    return result


def normalize_oi(rows: Any, *, decision_time: int, as_of_ms: int) -> dict[str, Any]:
    """Convert shared 5m capture rows to exact-grid 15m OI samples."""
    return _normalize(rows, decision_time=decision_time, as_of_ms=as_of_ms, kind="oi")


def normalize_funding(rows: Any, *, decision_time: int, as_of_ms: int) -> dict[str, Any]:
    """Normalize the pure-only CPCFundingObservationV1 contract."""
    return _normalize(rows, decision_time=decision_time, as_of_ms=as_of_ms, kind="funding")
