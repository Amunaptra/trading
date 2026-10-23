#!/usr/bin/env python3
"""Compare current impulse entry with a fixed 5m retest/reclaim entry."""

from __future__ import annotations

import argparse
import copy
import json
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from research_lab.scripts.audit_impulse_market_data_sources import fetch_klines
from research_lab.scripts.run_public_shadow_impulse_lifecycle_once import (
    replay_event,
)


FIVE_MINUTES_MS = 300_000
ELIGIBLE_COHORT = "public_real_latency_v2"
LOOKBACK_MS = 6 * 3_600_000
RECLAIM_WINDOW_BARS = 6


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def atomic_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def closed_public_bars(
    symbol: str, interval: str, start_ms: int, end_ms: int
) -> list[dict[str, Any]]:
    rows = fetch_klines(symbol, interval, start_ms, end_ms)
    return [row for row in rows if int(row["close_time"]) <= end_ms]


def fetch_symbol_paths(
    bounds: dict[str, tuple[int, int]], workers: int
) -> tuple[dict[str, dict[str, list[dict[str, Any]]]], list[str]]:
    paths: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(dict)
    errors: list[str] = []
    jobs = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for symbol, (start_ms, end_ms) in bounds.items():
            for interval in ("5m", "15m"):
                jobs.append(
                    (
                        symbol,
                        interval,
                        pool.submit(
                            closed_public_bars,
                            symbol,
                            interval,
                            start_ms,
                            end_ms,
                        ),
                    )
                )
        for symbol, interval, future in jobs:
            try:
                paths[symbol][interval] = future.result()
            except Exception as exc:
                errors.append(f"{symbol}:{interval}:{type(exc).__name__}:{exc}")
    return dict(paths), errors


def retest_reclaim_event(
    event: dict[str, Any], original_entry_time_ms: int, bars_5m: list[dict[str, Any]]
) -> dict[str, Any] | None:
    side = str(event["side"])
    impulse = event["evidence"]["impulse"]
    level = float(impulse["level"])
    eligible = [
        row
        for row in bars_5m
        if int(row["open_time"]) >= original_entry_time_ms
    ][:RECLAIM_WINDOW_BARS]
    reclaim_bar = None
    for row in eligible:
        open_price = float(row["open"])
        close = float(row["close"])
        if side == "long":
            reclaimed = (
                float(row["low"]) <= level
                and close > level
                and close > open_price
            )
        else:
            reclaimed = (
                float(row["high"]) >= level
                and close < level
                and close < open_price
            )
        if reclaimed:
            reclaim_bar = row
            break
    if reclaim_bar is None:
        return None

    candidate = copy.deepcopy(event)
    reclaim_close_time = int(reclaim_bar["close_time"])
    candidate["event_time_ms"] = reclaim_close_time
    candidate["ledger_appended_time_ms"] = reclaim_close_time + 1
    candidate["plan"]["event_time_ms"] = reclaim_close_time
    candidate["measurement_cohort"] = "impulse_retest_reclaim_v2_counterfactual"
    candidate["measurement_eligible"] = False
    candidate["counterfactual"] = {
        "mechanism": "breakout_level_retest_directional_5m_reclaim",
        "window_bars": RECLAIM_WINDOW_BARS,
        "reclaim_close_time_ms": reclaim_close_time,
        "original_observation_id": event["observation_id"],
    }
    return candidate


def economics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    net = sum(float(row["net_pnl_usdt"]) for row in rows)
    gross = sum(float(row["gross_pnl_usdt"]) for row in rows)
    wins = [row for row in rows if float(row["net_pnl_usdt"]) > 0]
    losses = [row for row in rows if float(row["net_pnl_usdt"]) <= 0]
    gross_profit = sum(float(row["net_pnl_usdt"]) for row in wins)
    gross_loss = -sum(float(row["net_pnl_usdt"]) for row in losses)
    return {
        "n": len(rows),
        "wins": len(wins),
        "losses": len(losses),
        "net_usdt": net,
        "gross_usdt": gross,
        "expectancy_usdt": net / len(rows) if rows else None,
        "profit_factor_net": gross_profit / gross_loss if gross_loss else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--closed", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    event_rows = read_jsonl(args.events)
    events = {
        str(row.get("observation_id")): row
        for row in event_rows
        if row.get("state") == "entry_ready"
    }
    closed = [
        row
        for row in read_jsonl(args.closed)
        if row.get("measurement_eligible") is True
        and row.get("measurement_cohort") == ELIGIBLE_COHORT
        and str(row.get("observation_id")) in events
    ]
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    bounds: dict[str, tuple[int, int]] = {}
    for row in closed:
        symbol = str(row["symbol"])
        event_time = int(events[row["observation_id"]]["event_time_ms"])
        start = event_time - LOOKBACK_MS
        current = bounds.get(symbol)
        bounds[symbol] = (
            min(start, current[0]) if current else start,
            now_ms,
        )
    paths, fetch_errors = fetch_symbol_paths(bounds, args.workers)

    outcomes: list[dict[str, Any]] = []
    states: Counter[str] = Counter()
    for original in closed:
        event = events[original["observation_id"]]
        symbol_paths = paths.get(str(original["symbol"])) or {}
        candidate = retest_reclaim_event(
            event,
            int(original["entry_time_ms"]),
            symbol_paths.get("5m") or [],
        )
        if candidate is None:
            states["no_retest_reclaim"] += 1
            continue
        state, result = replay_event(
            candidate,
            symbol_paths,
            now_ms=now_ms,
            funding_fetcher=lambda _symbol, _start, _end: [],
        )
        states[state] += 1
        if state == "closed":
            outcomes.append(result)

    baseline_no_funding = []
    for row in closed:
        adjusted = dict(row)
        adjusted["net_pnl_usdt"] = float(row["net_pnl_usdt"]) - float(
            row.get("funding_usdt") or 0.0
        )
        adjusted["gross_pnl_usdt"] = float(row["gross_pnl_usdt"])
        baseline_no_funding.append(adjusted)

    report = {
        "schema_version": "impulse_retest_reclaim_v2_counterfactual_v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "authority": "NOT_PROMOTION_ELIGIBLE",
        "live_runtime_change": False,
        "mechanism": {
            "setup": "regime_transition_impulse_15m_v1",
            "entry": "first_directional_5m_close_reclaiming_breakout_level",
            "maximum_wait_bars_5m": RECLAIM_WINDOW_BARS,
            "fill": "next_5m_open_taker_adverse",
            "stop_and_exit": "unchanged_v1_geometry_and_profit_lock_trail_v2",
            "funding": "excluded_from_both_comparison_sides_for_diagnostic",
        },
        "coverage": {
            "eligible_v1_closed": len(closed),
            "symbols": len(bounds),
            "fetch_errors": fetch_errors,
            "counterfactual_states": dict(states),
        },
        "baseline_v1_no_funding": economics(baseline_no_funding),
        "retest_reclaim_v2_no_funding": economics(outcomes),
        "verdict_rule": (
            "candidate only if closed n>=30, gross>0, net>0, PF>1; "
            "still requires pristine forward cohort"
        ),
    }
    candidate_metrics = report["retest_reclaim_v2_no_funding"]
    report["verdict"] = (
        "MECHANISM_CANDIDATE_FORWARD_ONLY"
        if candidate_metrics["n"] >= 30
        and candidate_metrics["gross_usdt"] > 0
        and candidate_metrics["net_usdt"] > 0
        and candidate_metrics["profit_factor_net"] > 1
        else "REJECT_RETEST_RECLAIM_MECHANISM"
    )
    atomic_write(args.output, report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if not fetch_errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
