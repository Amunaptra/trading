#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.parse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_lab.scripts.run_public_shadow_impulse_once import (
    PUBLIC_BASE_URL,
    atomic_write,
    fetch_symbol_bars,
    get_json,
    read_json,
    utc_now,
)


COST_CONTRACT_SHA256 = (
    "27c971b8dafff3580082eab0a89c1cf5f4bd84f888c266c58167b36e09d81359"
)
FIVE_MINUTES_MS = 300_000
HORIZON_MS = 24 * 60 * 60 * 1000
FEE_RATE = 0.0005
SPREAD_BOUND = 0.0003
SLIPPAGE_BOUND = 0.0005
ADVERSE_RATE = SPREAD_BOUND + SLIPPAGE_BOUND
FIRST_PASSAGE_LEVELS = (0.5, 1.0, 2.0, 3.0)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def jsonl_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        value = json.loads(line)
        if isinstance(value, dict):
            rows.append(value)
    return rows


def append_indexed_rows(
    rows: list[dict[str, Any]],
    log_path: Path,
    index_path: Path,
    *,
    schema_version: str,
) -> int:
    index = read_json(index_path) if index_path.exists() else {}
    seen = {str(value) for value in index.get("observation_ids") or []}
    selected = [
        row
        for row in rows
        if str(row.get("observation_id") or "")
        and str(row.get("observation_id")) not in seen
    ]
    if selected:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as handle:
            for row in selected:
                handle.write(json.dumps(row, ensure_ascii=True, sort_keys=True) + "\n")
                seen.add(str(row["observation_id"]))
            handle.flush()
            os.fsync(handle.fileno())
    atomic_write(
        index_path,
        {
            "schema_version": schema_version,
            "updated_at": utc_now().isoformat(),
            "observation_ids": sorted(seen),
        },
    )
    return len(selected)


def adverse_fill(reference: float, side: str, *, entry: bool) -> float:
    if reference <= 0 or side not in {"long", "short"}:
        raise ValueError("invalid_fill_context")
    if entry:
        factor = 1.0 + ADVERSE_RATE if side == "long" else 1.0 - ADVERSE_RATE
    else:
        factor = 1.0 - ADVERSE_RATE if side == "long" else 1.0 + ADVERSE_RATE
    return reference * factor


def atr_mean(rows: list[dict[str, Any]], period: int) -> float:
    if period <= 0 or len(rows) < period + 1:
        return 0.0
    selected = rows[-(period + 1) :]
    true_ranges: list[float] = []
    for index in range(1, len(selected)):
        row = selected[index]
        previous_close = float(selected[index - 1]["close"])
        high = float(row["high"])
        low = float(row["low"])
        true_ranges.append(
            max(high - low, abs(high - previous_close), abs(low - previous_close))
        )
    return sum(true_ranges[-period:]) / period if len(true_ranges) >= period else 0.0


def favorable_r(side: str, entry: float, price: float, risk: float) -> float:
    return (
        (price - entry) / risk
        if side == "long"
        else (entry - price) / risk
    )


def measurement_fields(event: dict[str, Any]) -> dict[str, Any]:
    evaluated_ms = int(event.get("public_evaluated_time_ms") or 0)
    published_ms = int(event.get("ledger_appended_time_ms") or 0)
    delivery = (event.get("evidence") or {}).get("signal_delivery") or {}
    delay = float(delivery.get("delay_seconds") or 0.0)
    max_delay = float(delivery.get("max_delay_seconds") or 0.0)
    eligible = bool(
        evaluated_ms > 0
        and published_ms >= evaluated_ms
        and max_delay > 0
        and delay <= max_delay
    )
    return {
        "measurement_eligible": eligible,
        "measurement_cohort": (
            "public_real_latency_v2"
            if eligible
            else "pre_real_latency_fix_unverified"
        ),
    }


def trail_candidate(
    *,
    side: str,
    entry: float,
    initial_stop: float,
    current_stop: float,
    peak_price: float,
    atr: float,
    policy: dict[str, Any],
) -> float | None:
    risk = abs(entry - initial_stop)
    if risk <= 0 or atr <= 0:
        return None
    peak_r = max(0.0, favorable_r(side, entry, peak_price, risk))
    activation_r = float(policy.get("activation_r") or 1.0)
    if peak_r < activation_r:
        return None
    floor_r = 0.0
    for tier in policy.get("floor_tiers") or []:
        if peak_r >= float(tier.get("min_mfe_r") or 0.0):
            floor_r = max(floor_r, float(tier.get("protected_r") or 0.0))
    atr_cfg = policy.get("atr") if isinstance(policy.get("atr"), dict) else {}
    atr_mult = float(atr_cfg.get("mult") or 1.65)
    atr_price = peak_price - atr_mult * atr if side == "long" else peak_price + atr_mult * atr
    atr_r = favorable_r(side, entry, atr_price, risk)
    giveback_r = 0.0
    give_cfg = policy.get("mfe_giveback") if isinstance(policy.get("mfe_giveback"), dict) else {}
    if peak_r >= float(give_cfg.get("starts_at_r") or 4.0):
        giveback_r = peak_r * float(give_cfg.get("lock_ratio") or 0.70)
    current_r = favorable_r(side, entry, current_stop, risk)
    candidate_r = max(current_r, floor_r, atr_r, giveback_r)
    if candidate_r < current_r + float(policy.get("min_stop_step_r") or 0.10):
        return None
    candidate = entry + risk * candidate_r if side == "long" else entry - risk * candidate_r
    improves = candidate > current_stop if side == "long" else candidate < current_stop
    return candidate if improves else None


def funding_history(
    base_url: str,
    symbol: str,
    start_ms: int,
    end_ms: int,
    *,
    attempts: int = 3,
) -> list[dict[str, Any]]:
    query = urllib.parse.urlencode(
        {"symbol": symbol, "startTime": start_ms, "endTime": end_ms, "limit": 1000}
    )
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            payload = get_json(f"{base_url}/fapi/v1/fundingRate?{query}")
            if not isinstance(payload, list):
                raise ValueError("funding_payload_not_list")
            return [row for row in payload if isinstance(row, dict)]
        except Exception as exc:
            last_error = exc
            if attempt < attempts:
                time.sleep(0.5 * attempt)
    assert last_error is not None
    raise last_error


def funding_cashflow(
    *,
    side: str,
    quantity: float,
    entry_time_ms: int,
    exit_time_ms: int,
    bars_1h: list[dict[str, Any]],
    events: list[dict[str, Any]],
) -> tuple[float | None, list[dict[str, Any]], str | None]:
    total = 0.0
    applied: list[dict[str, Any]] = []
    sign = 1.0 if side == "long" else -1.0
    for event in events:
        timestamp = int(event.get("fundingTime") or 0)
        if not (entry_time_ms < timestamp <= exit_time_ms):
            continue
        eligible = [row for row in bars_1h if int(row.get("close_time") or 0) <= timestamp]
        if not eligible:
            return None, applied, "funding_mark_proxy_unavailable"
        mark_proxy = float(eligible[-1]["close"])
        rate = float(event.get("fundingRate") or 0.0)
        cashflow = -sign * rate * mark_proxy * quantity
        total += cashflow
        applied.append(
            {
                "funding_time_ms": timestamp,
                "funding_rate": rate,
                "mark_proxy": mark_proxy,
                "cashflow_usdt": cashflow,
            }
        )
    return total, applied, None


def _close_record(
    *,
    event: dict[str, Any],
    side: str,
    entry_time_ms: int,
    exit_time_ms: int,
    entry_ref: float,
    entry_fill: float,
    exit_ref: float,
    exit_reason: str,
    initial_stop: float,
    current_stop: float,
    quantity: float,
    notional: float,
    mfe_r: float,
    mae_r: float,
    first_passage: dict[str, int | None],
    trail_updates: list[dict[str, Any]],
    bars_1h: list[dict[str, Any]],
    funding_events: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, str | None]:
    funding_total, applied_funding, funding_error = funding_cashflow(
        side=side,
        quantity=quantity,
        entry_time_ms=entry_time_ms,
        exit_time_ms=exit_time_ms,
        bars_1h=bars_1h,
        events=funding_events,
    )
    if funding_error:
        return None, funding_error
    exit_fill = adverse_fill(exit_ref, side, entry=False)
    gross = (
        (exit_fill - entry_fill) * quantity
        if side == "long"
        else (entry_fill - exit_fill) * quantity
    )
    entry_fee = entry_fill * quantity * FEE_RATE
    exit_fee = exit_fill * quantity * FEE_RATE
    funding_total = float(funding_total or 0.0)
    net = gross - entry_fee - exit_fee + funding_total
    risk = abs(entry_fill - initial_stop)
    realized_r = favorable_r(side, entry_fill, exit_fill, risk)
    return {
        "schema_version": "public_shadow_impulse_closed_trade_v1",
        "authority": "NOT_PROMOTION_ELIGIBLE",
        **measurement_fields(event),
        "source_layer": "research_lab",
        "observation_id": event["observation_id"],
        "plan_id": (event.get("plan") or {}).get("plan_id"),
        "strategy": event.get("strategy"),
        "strategy_version": event.get("strategy_version"),
        "symbol": event.get("symbol"),
        "side": side,
        "entry_time_ms": entry_time_ms,
        "exit_time_ms": exit_time_ms,
        "entry_ref_price": entry_ref,
        "entry_fill_price": entry_fill,
        "exit_ref_price": exit_ref,
        "exit_fill_price": exit_fill,
        "initial_stop": initial_stop,
        "final_stop": current_stop,
        "exit_reason": exit_reason,
        "quantity": quantity,
        "entry_notional_usdt": notional,
        "gross_pnl_usdt": gross,
        "entry_fee_usdt": entry_fee,
        "exit_fee_usdt": exit_fee,
        "funding_usdt": funding_total,
        "net_pnl_usdt": net,
        "realized_r_after_adverse_fill": realized_r,
        "mfe_r": mfe_r,
        "mae_r": mae_r,
        "mfe_giveback_r": max(0.0, mfe_r - realized_r),
        "first_passage_bar_5m": first_passage,
        "trail_updates": trail_updates,
        "funding_events": applied_funding,
        "cost_model": {
            "contract": "CostModelV1",
            "sha256": COST_CONTRACT_SHA256,
            "fee_rate_per_side": FEE_RATE,
            "spread_bound_per_side": SPREAD_BOUND,
            "slippage_bound_per_side": SLIPPAGE_BOUND,
            "same_bar_policy": "SL_first",
        },
        "closed_at": utc_now().isoformat(),
    }, None


def replay_event(
    event: dict[str, Any],
    bars: dict[str, list[dict[str, Any]]],
    *,
    now_ms: int,
    funding_fetcher: Callable[[str, int, int], list[dict[str, Any]]],
    availability_time_ms: int | None = None,
) -> tuple[str, dict[str, Any]]:
    plan = event.get("plan") if isinstance(event.get("plan"), dict) else {}
    side = str(event.get("side") or plan.get("side") or "")
    symbol = str(event.get("symbol") or plan.get("symbol") or "")
    decision_time = int(event.get("event_time_ms") or plan.get("event_time_ms") or 0)
    measurement = measurement_fields(event)
    if event.get("state") != "entry_ready" or side not in {"long", "short"} or not plan:
        return "ignored", {"observation_id": event.get("observation_id")}
    published_ms = int(event.get("ledger_appended_time_ms") or availability_time_ms or 0)
    expected_entry_open = (
        ((published_ms + FIVE_MINUTES_MS - 1) // FIVE_MINUTES_MS) * FIVE_MINUTES_MS
        if published_ms > decision_time
        else decision_time + 1
    )
    path = [
        row
        for row in bars.get("5m") or []
        if int(row.get("open_time") or 0) >= expected_entry_open
    ]
    if not path:
        return "pending_entry", {
            **measurement,
            "observation_id": event["observation_id"],
            "symbol": symbol,
            "side": side,
            "decision_time_ms": decision_time,
            "availability_time_ms": published_ms or None,
            "expected_entry_open_time_ms": expected_entry_open,
        }
    if int(path[0]["open_time"]) != expected_entry_open:
        return "excluded", {
            **measurement,
            "schema_version": "public_shadow_impulse_exclusion_v1",
            "authority": "NOT_PROMOTION_ELIGIBLE",
            "observation_id": event["observation_id"],
            "symbol": symbol,
            "reason": "entry_path_gap",
            "expected_open_time_ms": expected_entry_open,
            "observed_open_time_ms": int(path[0]["open_time"]),
        }
    for previous, current in zip(path, path[1:]):
        if int(current["open_time"]) != int(previous["open_time"]) + FIVE_MINUTES_MS:
            return "excluded", {
                **measurement,
                "schema_version": "public_shadow_impulse_exclusion_v1",
                "authority": "NOT_PROMOTION_ELIGIBLE",
                "observation_id": event["observation_id"],
                "symbol": symbol,
                "reason": "outcome_path_gap",
                "after_open_time_ms": int(previous["open_time"]),
            }
    entry_ref = float(path[0]["open"])
    entry_fill = adverse_fill(entry_ref, side, entry=True)
    initial_stop = float(plan.get("stop") or 0.0)
    if initial_stop <= 0 or (side == "long" and initial_stop >= entry_fill) or (side == "short" and initial_stop <= entry_fill):
        return "excluded", {
            **measurement,
            "schema_version": "public_shadow_impulse_exclusion_v1",
            "authority": "NOT_PROMOTION_ELIGIBLE",
            "observation_id": event["observation_id"],
            "symbol": symbol,
            "reason": "invalid_actual_fill_stop_geometry",
            "entry_fill": entry_fill,
            "initial_stop": initial_stop,
        }
    notional = float(plan.get("estimated_notional_usdt") or 0.0)
    if notional <= 0:
        notional = float(plan.get("requested_margin_usdt") or 20.0) * float(plan.get("requested_leverage") or 10.0)
    quantity = notional / entry_fill
    risk = abs(entry_fill - initial_stop)
    current_stop = initial_stop
    peak = entry_fill
    mfe_r = 0.0
    mae_r = 0.0
    first_passage = {str(level): None for level in FIRST_PASSAGE_LEVELS}
    trail_updates: list[dict[str, Any]] = []
    policy = plan.get("exit_policy") if isinstance(plan.get("exit_policy"), dict) else {}
    atr_cfg = policy.get("atr") if isinstance(policy.get("atr"), dict) else {}
    atr_period = int(atr_cfg.get("period") or 14)
    closed_15m_seen = 0
    entry_time_ms = int(path[0]["open_time"])
    exit_values: tuple[int, float, str] | None = None

    for offset, bar in enumerate(path, start=1):
        bar_open = float(bar["open"])
        bar_high = float(bar["high"])
        bar_low = float(bar["low"])
        bar_close = float(bar["close"])
        stop_hit = bar_low <= current_stop if side == "long" else bar_high >= current_stop
        if stop_hit:
            conservative_peak = max(peak, bar_open) if side == "long" else min(peak, bar_open)
            peak = conservative_peak
            mfe_r = max(mfe_r, max(0.0, favorable_r(side, entry_fill, peak, risk)))
            mae_r = min(mae_r, min(0.0, favorable_r(side, entry_fill, current_stop, risk)))
            exit_values = (int(bar["close_time"]), current_stop, "stop")
            break

        peak = max(peak, bar_high) if side == "long" else min(peak, bar_low)
        adverse_price = bar_low if side == "long" else bar_high
        mfe_r = max(mfe_r, max(0.0, favorable_r(side, entry_fill, peak, risk)))
        mae_r = min(mae_r, min(0.0, favorable_r(side, entry_fill, adverse_price, risk)))
        for level in FIRST_PASSAGE_LEVELS:
            key = str(level)
            if first_passage[key] is None and mfe_r >= level:
                first_passage[key] = offset

        available_15m = [
            row
            for row in bars.get("15m") or []
            if decision_time < int(row.get("close_time") or 0) <= int(bar["close_time"])
        ]
        if len(available_15m) > closed_15m_seen:
            latest_15m = available_15m[-1]
            closed_15m_seen = len(available_15m)
            atr_rows = [
                row
                for row in bars.get("15m") or []
                if int(row.get("close_time") or 0) <= int(latest_15m["close_time"])
            ]
            atr = atr_mean(atr_rows, atr_period)
            candidate = trail_candidate(
                side=side,
                entry=entry_fill,
                initial_stop=initial_stop,
                current_stop=current_stop,
                peak_price=peak,
                atr=atr,
                policy=policy,
            )
            if candidate is not None and (
                (side == "long" and candidate < bar_close)
                or (side == "short" and candidate > bar_close)
            ):
                current_stop = candidate
                trail_updates.append(
                    {
                        "effective_after_close_time_ms": int(latest_15m["close_time"]),
                        "stop": current_stop,
                        "mfe_r": mfe_r,
                        "atr": atr,
                    }
                )
            time_cfg = policy.get("time_stop") if isinstance(policy.get("time_stop"), dict) else {}
            if (
                closed_15m_seen >= int(time_cfg.get("no_progress_bars") or 0)
                and mfe_r < float(time_cfg.get("min_progress_r") or 0.0)
                and str(time_cfg.get("action") or "") == "close"
            ):
                exit_values = (int(bar["close_time"]), bar_close, "time_stop_no_progress")
                break

        if int(bar["close_time"]) >= entry_time_ms + HORIZON_MS - 1:
            exit_values = (int(bar["close_time"]), bar_close, "horizon_24h")
            break

    if exit_values is None:
        return "open", {
            **measurement,
            "schema_version": "public_shadow_impulse_open_position_v1",
            "authority": "NOT_PROMOTION_ELIGIBLE",
            "observation_id": event["observation_id"],
            "symbol": symbol,
            "side": side,
            "entry_time_ms": entry_time_ms,
            "entry_fill_price": entry_fill,
            "initial_stop": initial_stop,
            "current_stop": current_stop,
            "mfe_r": mfe_r,
            "mae_r": mae_r,
            "trail_update_count": len(trail_updates),
            "last_observed_close_time_ms": int(path[-1]["close_time"]),
        }

    exit_time_ms, exit_ref, exit_reason = exit_values
    try:
        funding_events = funding_fetcher(symbol, entry_time_ms, exit_time_ms)
    except Exception as exc:
        return "settlement_pending", {
            **measurement,
            "observation_id": event["observation_id"],
            "symbol": symbol,
            "reason": f"funding_fetch_failed:{type(exc).__name__}:{exc}",
        }
    record, funding_error = _close_record(
        event=event,
        side=side,
        entry_time_ms=entry_time_ms,
        exit_time_ms=exit_time_ms,
        entry_ref=entry_ref,
        entry_fill=entry_fill,
        exit_ref=exit_ref,
        exit_reason=exit_reason,
        initial_stop=initial_stop,
        current_stop=current_stop,
        quantity=quantity,
        notional=notional,
        mfe_r=mfe_r,
        mae_r=mae_r,
        first_passage=first_passage,
        trail_updates=trail_updates,
        bars_1h=bars.get("1h") or [],
        funding_events=funding_events,
    )
    if funding_error:
        return "excluded", {
            **measurement,
            "schema_version": "public_shadow_impulse_exclusion_v1",
            "authority": "NOT_PROMOTION_ELIGIBLE",
            "observation_id": event["observation_id"],
            "symbol": symbol,
            "reason": funding_error,
        }
    assert record is not None
    return "closed", record


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--closed-log", type=Path, required=True)
    parser.add_argument("--closed-index", type=Path, required=True)
    parser.add_argument("--exclusion-log", type=Path, required=True)
    parser.add_argument("--exclusion-index", type=Path, required=True)
    parser.add_argument("--availability-index", type=Path, required=True)
    parser.add_argument("--cost-contract", type=Path, required=True)
    parser.add_argument("--base-url", default=PUBLIC_BASE_URL)
    parser.add_argument("--bar-limit", type=int, default=400)
    parser.add_argument("--concurrency", type=int, default=8)
    args = parser.parse_args()

    actual_hash = file_sha256(args.cost_contract)
    if actual_hash != COST_CONTRACT_SHA256:
        raise RuntimeError(f"cost_contract_hash_mismatch:{actual_hash}")
    all_events = [row for row in jsonl_rows(args.events) if row.get("state") == "entry_ready"]
    closed_seen = set((read_json(args.closed_index) if args.closed_index.exists() else {}).get("observation_ids") or [])
    excluded_seen = set((read_json(args.exclusion_index) if args.exclusion_index.exists() else {}).get("observation_ids") or [])
    pending = [row for row in all_events if row.get("observation_id") not in closed_seen | excluded_seen]
    symbols = sorted({str(row.get("symbol") or "") for row in pending if row.get("symbol")})
    now = utc_now()
    now_ms = int(now.timestamp() * 1000)
    availability_doc = read_json(args.availability_index) if args.availability_index.exists() else {}
    availability = {
        str(key): int(value)
        for key, value in (availability_doc.get("first_seen_time_ms") or {}).items()
    }
    for event in all_events:
        identity = str(event.get("observation_id") or "")
        if identity and identity not in availability:
            availability[identity] = int(event.get("ledger_appended_time_ms") or now_ms)
    atomic_write(
        args.availability_index,
        {
            "schema_version": "public_shadow_impulse_availability_index_v1",
            "updated_at": now.isoformat(),
            "first_seen_time_ms": availability,
        },
    )
    bars_by_symbol: dict[str, dict[str, list[dict[str, Any]]]] = {}
    fetch_errors: list[dict[str, str]] = []
    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        futures = {
            pool.submit(fetch_symbol_bars, symbol, now_ms, args.base_url, args.bar_limit, args.cache_dir): symbol
            for symbol in symbols
        }
        for future in as_completed(futures):
            symbol = futures[future]
            try:
                bars_by_symbol[symbol] = future.result()
            except Exception as exc:
                fetch_errors.append({"symbol": symbol, "error": f"{type(exc).__name__}:{exc}"})

    statuses: list[tuple[str, dict[str, Any]]] = []
    for event in pending:
        symbol = str(event.get("symbol") or "")
        if symbol not in bars_by_symbol:
            statuses.append(("data_pending", {"observation_id": event.get("observation_id"), "symbol": symbol}))
            continue
        statuses.append(
            replay_event(
                event,
                bars_by_symbol[symbol],
                now_ms=now_ms,
                funding_fetcher=lambda sym, start, end: funding_history(args.base_url, sym, start, end),
                availability_time_ms=availability.get(str(event.get("observation_id") or "")),
            )
        )
    closed = [row for status, row in statuses if status == "closed"]
    exclusions = [row for status, row in statuses if status == "excluded"]
    new_closed = append_indexed_rows(
        closed,
        args.closed_log,
        args.closed_index,
        schema_version="public_shadow_impulse_closed_index_v1",
    )
    new_exclusions = append_indexed_rows(
        exclusions,
        args.exclusion_log,
        args.exclusion_index,
        schema_version="public_shadow_impulse_exclusion_index_v1",
    )
    counts: dict[str, int] = {}
    for status, _ in statuses:
        counts[status] = counts.get(status, 0) + 1
    payload = {
        "schema_version": "public_shadow_impulse_lifecycle_snapshot_v1",
        "authority": "NOT_PROMOTION_ELIGIBLE",
        "execution_enabled": False,
        "v4_connected": False,
        "generated_at": utc_now().isoformat(),
        "market_data_source": args.base_url,
        "cost_contract_sha256": actual_hash,
        "entry_model": "first_5m_open_at_or_after_ledger_availability_taker_adverse",
        "path_policy": "stop_first_trail_effective_next_5m_bar",
        "funding_rule": "public_event_history_plus_last_closed_1h_mark_proxy",
        "input_entry_ready_count": len(all_events),
        "pending_input_count": len(pending),
        "measurement_cohort_counts": dict(
            Counter(measurement_fields(event)["measurement_cohort"] for event in all_events)
        ),
        "state_counts": counts,
        "new_closed_count": new_closed,
        "new_exclusion_count": new_exclusions,
        "fetch_errors": fetch_errors,
        "active": [row for status, row in statuses if status in {"pending_entry", "open", "settlement_pending", "data_pending"}],
        "closed_preview": closed[-10:],
        "exclusion_preview": exclusions[-10:],
    }
    atomic_write(args.output, payload)
    print(json.dumps(payload, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if not fetch_errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
