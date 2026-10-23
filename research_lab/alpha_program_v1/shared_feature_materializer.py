"""Materialize bounded, strategy-neutral point-in-time market features.

The module reads shared raw sources by reference.  It never copies raw market
payloads and cannot emit a strategy decision, signal, plan, order, or V4 state.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import time
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from .feature_engine import FEATURE_REGISTRY_VERSION, build_causal_features
from .liquidation_stabilization_forward_capture import (
    DEFAULT_COVERAGE_ROOT,
    canonical_bytes,
)
from .market_context_v0 import classify_market_context
from .models import canonical_sha256


SCHEMA_VERSION = "SharedMarketFeatureSnapshotV1"
MATERIALIZER_VERSION = "1.0.0"
RUNTIME_AUTHORITY = "NONE"
DEFAULT_SYMBOLS = ("BTCUSDT", "ETHUSDT")
DEFAULT_KLINE_ROOT = Path("ws_collector/data/klines")
DEFAULT_OI_ROOT = Path("data_lake/market_state/binance_usdm/open_interest_5m")
DEFAULT_LIQUIDATION_ROOT = Path("data_lake/market_events/binance_usdm/force_order")
DEFAULT_OUTPUT = Path("research_lab/runtime/shared_market_feature_snapshot.json")
TIMEFRAME_MS = {"5m": 300_000, "15m": 900_000, "1h": 3_600_000, "4h": 14_400_000}
OI_HORIZONS_MS = {"5m": 300_000, "15m": 900_000, "1h": 3_600_000, "24h": 86_400_000}

PRICE_FEATURE_IDS = (
    "indicator.rsi.14",
    "indicator.adx.1h.14",
    "context.direction_score.1h.dmi14",
    "vol.atr.1h.14",
    "vol.natr.1h.14",
    "vol.percentile.1h.24.60d",
    "trend.score",
    "trend.efficiency.1h.24",
    "trend.efficiency.1h.72",
    "trend.persistence.1h.24",
    "trend.age.1h.72",
    "trend.distance_ema_atr.1h.48",
    "mom.norm.1h.24",
    "mom.norm.1h.72",
    "mom.norm.1h.168",
    "mom.slope.1h.6",
    "mom.accel.1h.6",
    "mom.decay_ratio.1h.24_72",
    "structure.room_up_atr.1h.168",
    "structure.room_down_atr.1h.168",
    "shock.return_z.1h",
    "shock.range_ratio.1h",
    "shock.state",
)


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    encoded = canonical_bytes(payload) + b"\n"
    descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o640)
    try:
        written = os.write(descriptor, encoded)
        if written != len(encoded):
            raise OSError(f"short write: {written} != {len(encoded)}")
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    os.replace(temporary, path)


def _finite_positive(value: Any) -> bool:
    try:
        return math.isfinite(float(value)) and float(value) > 0.0
    except (TypeError, ValueError):
        return False


def _canonical_candle(row: dict[str, Any], timeframe: str, as_of_ms: int) -> dict[str, Any] | None:
    step = TIMEFRAME_MS[timeframe]
    try:
        open_time = int(row["open_time"])
        close_time = int(row["close_time"])
        values = {name: float(row[name]) for name in ("open", "high", "low", "close")}
    except (KeyError, TypeError, ValueError):
        return None
    if not bool(row.get("closed")) or close_time > as_of_ms or close_time != open_time + step - 1:
        return None
    if not all(_finite_positive(value) for value in values.values()):
        return None
    if values["high"] < max(values["open"], values["close"]):
        return None
    if values["low"] > min(values["open"], values["close"]):
        return None
    result: dict[str, Any] = {
        "open_time": open_time,
        "close_time": close_time,
        **values,
        "volume": float(row.get("volume") or 0.0),
    }
    if _finite_positive(row.get("quote_volume")):
        result["quote_volume"] = float(row["quote_volume"])
    return result


def load_closed_kline_jsonl(
    path: Path,
    timeframe: str,
    *,
    as_of_ms: int,
    limit: int = 2_000,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Read one append log and collapse identical natural-key duplicates.

    Identical duplicates collapse.  If a natural key has different OHLCV, the
    entire prefix through the latest conflict is quarantined; no variant is
    selected.  Consumers then evaluate warmup/continuity from the clean tail.
    """
    if timeframe not in TIMEFRAME_MS:
        raise ValueError(f"unsupported timeframe: {timeframe}")
    by_open: dict[int, dict[str, Any]] = {}
    total_lines = invalid_lines = duplicate_lines = conflicting_duplicates = 0
    with path.open("r", encoding="utf-8") as handle:
        for raw in handle:
            if not raw.strip():
                continue
            total_lines += 1
            try:
                source = json.loads(raw)
            except json.JSONDecodeError:
                invalid_lines += 1
                continue
            row = _canonical_candle(source, timeframe, as_of_ms)
            if row is None:
                invalid_lines += 1
                continue
            open_time = int(row["open_time"])
            previous = by_open.get(open_time)
            if previous is not None:
                duplicate_lines += 1
                comparable = ("close_time", "open", "high", "low", "close", "volume")
                if any(previous.get(key) != row.get(key) for key in comparable):
                    conflicting_duplicates += 1
            by_open[open_time] = row
    conflicting_keys: set[int] = set()
    # Re-scan the bounded natural-key map is insufficient to identify which
    # keys conflicted, so collect them deterministically from the source only
    # when the cheap first pass found a conflict.
    if conflicting_duplicates:
        signatures: dict[int, tuple[Any, ...]] = {}
        with path.open("r", encoding="utf-8") as handle:
            for raw in handle:
                if not raw.strip():
                    continue
                try:
                    row = _canonical_candle(json.loads(raw), timeframe, as_of_ms)
                except json.JSONDecodeError:
                    continue
                if row is None:
                    continue
                key = int(row["open_time"])
                signature = tuple(row.get(name) for name in ("close_time", "open", "high", "low", "close", "volume"))
                previous = signatures.setdefault(key, signature)
                if previous != signature:
                    conflicting_keys.add(key)
        conflict_boundary = max(conflicting_keys)
        by_open = {key: row for key, row in by_open.items() if key > conflict_boundary}
    else:
        conflict_boundary = None
    ordered = [by_open[key] for key in sorted(by_open)][-max(1, int(limit)) :]
    step = TIMEFRAME_MS[timeframe]
    contiguous_tail = 0
    for previous, current in zip(reversed(ordered[:-1]), reversed(ordered[1:])):
        if contiguous_tail == 0:
            contiguous_tail = 1
        if int(current["open_time"]) - int(previous["open_time"]) != step:
            break
        contiguous_tail += 1
    if len(ordered) == 1:
        contiguous_tail = 1
    quality = {
        "source_path": path.as_posix(),
        "total_lines": total_lines,
        "unique_closed_bars": len(by_open),
        "selected_bars": len(ordered),
        "duplicate_lines_collapsed": duplicate_lines,
        "invalid_or_future_lines": invalid_lines,
        "conflicting_duplicates": conflicting_duplicates,
        "conflicting_natural_keys": len(conflicting_keys),
        "quarantined_through_open_time": conflict_boundary,
        "quality_codes": ["CONFLICTING_PREFIX_QUARANTINED"] if conflict_boundary is not None else ["OK"],
        "contiguous_tail_bars": contiguous_tail,
        "first_open_time": int(ordered[0]["open_time"]) if ordered else None,
        "last_close_time": int(ordered[-1]["close_time"]) if ordered else None,
    }
    return pd.DataFrame(ordered), quality


def _verify_and_project_rows(
    paths: Iterable[Path],
    projector: Any,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Verify an append chain while retaining only a bounded projection.

    The former materializer first verified every record and then parsed every
    file a second time into a Python ``list[dict]``.  The OI archive is sparse
    on disk but has a multi-gigabyte logical size, so that second pass amplified
    to roughly 9 GiB of anonymous memory.  Verification remains full and
    fail-closed; only the retained working set is narrowed here.
    """
    previous: str | None = None
    records = 0
    projected: list[dict[str, Any]] = []
    for path in sorted(paths):
        with path.open("rb") as handle:
            for raw in handle:
                if not raw.strip():
                    continue
                record = json.loads(raw)
                claimed = record.pop("record_sha256")
                if record.get("previous_record_sha256") != previous:
                    raise ValueError(f"chain predecessor mismatch: {path}:{records + 1}")
                actual = hashlib.sha256(canonical_bytes(record)).hexdigest()
                if actual != claimed:
                    raise ValueError(f"record hash mismatch: {path}:{records + 1}")
                previous = claimed
                records += 1
                selected = projector(record)
                if selected is not None:
                    projected.append(selected)
    return {"records": records, "last_record_sha256": previous}, projected


def _load_bounded_sources(
    oi_paths: Iterable[Path],
    liquidation_paths: Iterable[Path],
    coverage_paths: Iterable[Path],
    symbols: Iterable[str],
    *,
    as_of_ms: int,
    oi_max_age_ms: int = 660_000,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any], list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    wanted = {str(symbol).upper().strip() for symbol in symbols}
    oi_cutoff = as_of_ms - max(OI_HORIZONS_MS.values()) - oi_max_age_ms
    latest_older: dict[str, list[dict[str, Any]]] = {}

    def oi_project(record: dict[str, Any]) -> dict[str, Any] | None:
        symbol = str(record.get("symbol") or "").upper()
        if symbol not in wanted:
            return None
        timestamp = int(record.get("period_end_ms") or 0)
        if timestamp <= 0 or timestamp > as_of_ms:
            return None
        compact = {
            "symbol": symbol,
            "period_end_ms": timestamp,
            "sum_open_interest_value": record.get("sum_open_interest_value"),
        }
        if timestamp >= oi_cutoff:
            return compact
        prior = latest_older.get(symbol)
        if not prior or timestamp > int(prior[0]["period_end_ms"]):
            latest_older[symbol] = [compact]
        elif timestamp == int(prior[0]["period_end_ms"]):
            prior.append(compact)
        return None

    oi_chain, oi_rows = _verify_and_project_rows(oi_paths, oi_project)
    recent_symbols = {str(row["symbol"]) for row in oi_rows}
    for symbol, rows in latest_older.items():
        if symbol not in recent_symbols:
            oi_rows.extend(rows)

    def liquidation_project(record: dict[str, Any]) -> dict[str, Any] | None:
        symbol = str(record.get("symbol") or "").upper()
        timestamp = int(record.get("exchange_event_time_ms") or 0)
        if symbol not in wanted or timestamp <= 0 or timestamp > as_of_ms:
            return None
        return {"symbol": symbol, "exchange_event_time_ms": timestamp}

    liquidation_chain, liquidation_rows = _verify_and_project_rows(
        liquidation_paths, liquidation_project
    )

    def coverage_project(record: dict[str, Any]) -> dict[str, Any] | None:
        covered = tuple(sorted(wanted.intersection(
            str(symbol).upper() for symbol in (record.get("covered_symbols") or ())
        )))
        if not covered:
            return None
        return {
            "interval_start_ms": record.get("interval_start_ms"),
            "interval_end_ms": record.get("interval_end_ms"),
            "connected": record.get("connected"),
            "covered_symbols": covered,
        }

    coverage_chain, coverage_rows = _verify_and_project_rows(
        coverage_paths, coverage_project
    )
    return (
        oi_chain, oi_rows,
        liquidation_chain, liquidation_rows,
        coverage_chain, coverage_rows,
    )


def build_oi_component(
    rows: Iterable[dict[str, Any]],
    symbol: str,
    *,
    as_of_ms: int,
    max_age_ms: int = 660_000,
) -> dict[str, Any]:
    selected: dict[int, float] = {}
    conflicts = 0
    for row in rows:
        if str(row.get("symbol") or "").upper() != symbol:
            continue
        timestamp = int(row.get("period_end_ms") or 0)
        if timestamp <= 0 or timestamp > as_of_ms:
            continue
        value = float(row.get("sum_open_interest_value") or 0.0)
        if not _finite_positive(value):
            continue
        if timestamp in selected and selected[timestamp] != value:
            conflicts += 1
        selected[timestamp] = value
    if conflicts:
        raise ValueError(f"conflicting OI natural keys for {symbol}: {conflicts}")
    if not selected:
        return {
            "schema_version": "SharedOpenInterestFeaturesV1",
            "symbol": symbol,
            "valid": False,
            "quality_codes": ["UNAVAILABLE_MISSING_DATA"],
            "features": {},
        }
    latest_time = max(selected)
    latest_value = selected[latest_time]
    features: dict[str, Any] = {"deriv.oi.notional": latest_value}
    quality_codes: list[str] = []
    for label, horizon_ms in OI_HORIZONS_MS.items():
        previous = selected.get(latest_time - horizon_ms)
        feature_id = f"deriv.oi.change_{label}_pct"
        if previous is None:
            features[feature_id] = None
            quality_codes.append(f"UNAVAILABLE_EXACT_{label.upper()}_REFERENCE")
        else:
            features[feature_id] = (latest_value / previous - 1.0) * 100.0
    age_ms = max(0, as_of_ms - latest_time)
    if age_ms > max_age_ms:
        quality_codes.append("UNAVAILABLE_STALE")
    payload = {
        "schema_version": "SharedOpenInterestFeaturesV1",
        "symbol": symbol,
        "as_of_event_time": latest_time,
        "knowledge_time": latest_time,
        "age_ms": age_ms,
        "source_observations": len(selected),
        "features": features,
        "valid": age_ms <= max_age_ms,
        "quality_codes": sorted(quality_codes) if quality_codes else ["OK"],
        "provenance": "binance_usdm.open_interest_5m.v1",
    }
    payload["component_hash"] = canonical_sha256(payload)
    return payload


def coverage_contains(
    rows: Iterable[dict[str, Any]], symbol: str, start_ms: int, end_ms: int
) -> bool:
    if end_ms <= start_ms:
        return False
    intervals = sorted(
        (
            max(start_ms, int(row.get("interval_start_ms") or 0)),
            min(end_ms, int(row.get("interval_end_ms") or 0)),
        )
        for row in rows
        if row.get("connected") is True
        and symbol in tuple(row.get("covered_symbols") or ())
        and int(row.get("interval_end_ms") or 0) > start_ms
        and int(row.get("interval_start_ms") or 0) < end_ms
    )
    cursor = start_ms
    for left, right in intervals:
        if left > cursor:
            return False
        cursor = max(cursor, right)
        if cursor >= end_ms:
            return True
    return False


def build_liquidation_capability(
    rows: Iterable[dict[str, Any]],
    symbol: str,
    *,
    as_of_ms: int,
    coverage_rows: Iterable[dict[str, Any]] = (),
    zero_window_start_ms: int | None = None,
) -> dict[str, Any]:
    events = [
        row for row in rows
        if str(row.get("symbol") or "").upper() == symbol
        and int(row.get("exchange_event_time_ms") or 0) <= as_of_ms
    ]
    coverage = list(coverage_rows)
    zero_valid = zero_window_start_ms is not None and coverage_contains(
        coverage, symbol, int(zero_window_start_ms), as_of_ms
    )
    return {
        "schema_version": "SharedLiquidationEventCapabilityV1",
        "symbol": symbol,
        "as_of_event_time": max((int(row["exchange_event_time_ms"]) for row in events), default=None),
        "event_records": len(events),
        "source_completeness": "LATEST_PER_SYMBOL_PER_1000MS_ONLY",
        "coverage_model": "DURABLE_CONNECTED_INTERVALS" if coverage else "EVENT_ONLY_NO_ZERO_PROOF",
        "coverage_records": len(coverage),
        "last_coverage_end_ms": max((int(row.get("interval_end_ms") or 0) for row in coverage), default=None),
        "zero_window_start_ms": zero_window_start_ms,
        "zero_bins_valid": zero_valid,
        "valid_for_flow_decay": False,
        "quality_codes": (
            ["AWAITING_PREREGISTERED_FLOW_DECAY_WINDOW"]
            if coverage and zero_window_start_ms is None
            else ["OK_WINDOW_COVERED"]
            if zero_valid
            else ["UNAVAILABLE_DURABLE_CONNECTION_COVERAGE"]
        ),
        "provenance": "binance_usdm.force_order_snapshot.v1",
    }


def _value(value: Any) -> float | bool | None:
    if value is None or bool(pd.isna(value)):
        return None
    if isinstance(value, bool):
        return value
    return float(value)


def materialize(
    root: Path,
    symbols: Iterable[str],
    *,
    as_of_ms: int | None = None,
    computed_at_ms: int | None = None,
) -> dict[str, Any]:
    as_of = int(as_of_ms if as_of_ms is not None else now_ms())
    computed_at = int(computed_at_ms if computed_at_ms is not None else now_ms())
    symbol_list = [str(symbol).upper().strip() for symbol in symbols]
    oi_paths = sorted((root / DEFAULT_OI_ROOT).glob("date=*/observations.jsonl"))
    liquidation_paths = sorted((root / DEFAULT_LIQUIDATION_ROOT).glob("date=*/events.jsonl"))
    coverage_paths = sorted((root / DEFAULT_COVERAGE_ROOT).glob("date=*/coverage.jsonl"))
    (
        oi_chain, oi_rows,
        liquidation_chain, liquidation_rows,
        coverage_chain, coverage_rows,
    ) = _load_bounded_sources(
        oi_paths, liquidation_paths, coverage_paths, symbol_list, as_of_ms=as_of
    )
    outputs: dict[str, Any] = {}
    for raw_symbol in symbol_list:
        symbol = str(raw_symbol).upper().strip()
        one, one_quality = load_closed_kline_jsonl(
            root / DEFAULT_KLINE_ROOT / symbol / "1h.jsonl", "1h", as_of_ms=as_of
        )
        four, four_quality = load_closed_kline_jsonl(
            root / DEFAULT_KLINE_ROOT / symbol / "4h.jsonl", "4h", as_of_ms=as_of
        )
        if one.empty or four.empty:
            raise ValueError(f"missing closed price history for {symbol}")
        one_features = build_causal_features(one, "1h")
        four_features = build_causal_features(four, "4h")
        one_row = one_features.iloc[-1]
        four_known = four_features[four_features["close_time"] <= int(one_row["close_time"])]
        if four_known.empty:
            raise ValueError(f"no completed 4h feature for {symbol}")
        four_row = four_known.iloc[-1]
        context = classify_market_context(symbol, one_row).to_dict()
        price_values = {feature_id: _value(one_row.get(feature_id)) for feature_id in PRICE_FEATURE_IDS}
        price_values.update({
            "mom.norm.4h.6": _value(four_row.get("mom.norm.4h.6")),
            "mom.norm.4h.18": _value(four_row.get("mom.norm.4h.18")),
            "mom.norm.4h.42": _value(four_row.get("mom.norm.4h.42")),
            "vol.atr.4h.14": _value(four_row.get("vol.atr.4h.14")),
        })
        price_component = {
            "schema_version": "SharedClosedBarPriceFeaturesV1",
            "symbol": symbol,
            "feature_registry_version": FEATURE_REGISTRY_VERSION,
            "source_1h_close": int(one_row["close_time"]),
            "source_4h_close": int(four_row["close_time"]),
            "valid": bool(one_row.get("core.valid", False)) and bool(four_row.get("core.valid", False)),
            "features": price_values,
            "market_context": context,
            "source_quality": {"1h": one_quality, "4h": four_quality},
            "provenance": "ws_collector.closed_kline_jsonl",
        }
        price_component["component_hash"] = canonical_sha256(price_component)
        outputs[symbol] = {
            "price": price_component,
            "open_interest": build_oi_component(oi_rows, symbol, as_of_ms=as_of),
            "liquidation": build_liquidation_capability(
                liquidation_rows, symbol, as_of_ms=as_of, coverage_rows=coverage_rows
            ),
        }
    identity = {
        "schema_version": SCHEMA_VERSION,
        "materializer_version": MATERIALIZER_VERSION,
        "as_of_ms": as_of,
        "symbols": outputs,
        "source_chain_tails": {
            "open_interest": oi_chain,
            "liquidation": liquidation_chain,
            "liquidation_coverage": coverage_chain,
        },
    }
    return {
        **identity,
        "snapshot_id": f"smf_{canonical_sha256(identity)[:24]}",
        "computed_at_ms": computed_at,
        "runtime_authority": RUNTIME_AUTHORITY,
        "strategy_decision_authority": False,
        "execution_authority": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--print", action="store_true", dest="print_payload")
    args = parser.parse_args()
    symbols = [item.strip().upper() for item in args.symbols.split(",") if item.strip()]
    payload = materialize(args.root, symbols)
    output = args.output if args.output.is_absolute() else args.root / args.output
    atomic_write_json(output, payload)
    if args.print_payload:
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
