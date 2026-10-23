#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from research_lab.scripts.audit_impulse_market_data_sources import fetch_klines
from strategy_layer.regime_transition_impulse_v1 import (
    IMPULSE_VERSION,
    ImpulseConfig,
    RegimeTransitionImpulseEngineV1,
)


PUBLIC_BASE_URL = "https://fapi.binance.com"
STABLE_BASES = {
    "BUSD",
    "DAI",
    "FDUSD",
    "TUSD",
    "USDC",
    "USDD",
    "USDE",
    "USD1",
    "USDP",
}
TIMEFRAME_MS = {
    "5m": 300_000,
    "15m": 900_000,
    "1h": 3_600_000,
    "4h": 14_400_000,
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected_object:{path}")
    return payload


def get_json(url: str, timeout: float = 20.0) -> Any:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "public-shadow-impulse/1.0"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def stable_pair(symbol: str) -> bool:
    return not symbol.endswith("USDT") or symbol[:-4] in STABLE_BASES


def ticker_float(row: dict[str, Any], key: str) -> float:
    try:
        return float(row.get(key) or 0.0)
    except (TypeError, ValueError):
        return 0.0


def select_public_universe(
    exchange_info: dict[str, Any],
    tickers: list[dict[str, Any]],
    *,
    max_symbols: int = 150,
    reserve_for_early_hotset: int = 20,
    min_volume: float = 20_000_000.0,
    mover_min_volume: float = 5_000_000.0,
    mover_min_abs_change_pct: float = 5.0,
    volume_target: int = 60,
    gainer_target: int = 35,
    loser_target: int = 35,
    abs_mover_target: int = 20,
) -> tuple[list[str], dict[str, list[str]], dict[str, int]]:
    tradable = {
        str(row.get("symbol") or "")
        for row in exchange_info.get("symbols") or []
        if row.get("status") == "TRADING"
        and row.get("contractType") == "PERPETUAL"
        and row.get("quoteAsset") == "USDT"
        and not stable_pair(str(row.get("symbol") or ""))
    }
    eligible = [row for row in tickers if str(row.get("symbol") or "") in tradable]
    liquid = [
        row for row in eligible if ticker_float(row, "quoteVolume") >= min_volume
    ]
    mover_extra = [
        row
        for row in eligible
        if mover_min_volume <= ticker_float(row, "quoteVolume") < min_volume
        and abs(ticker_float(row, "priceChangePercent"))
        >= mover_min_abs_change_pct
    ]
    mover_pool = liquid + mover_extra
    buckets = [
        (
            "top_volume",
            sorted(liquid, key=lambda row: ticker_float(row, "quoteVolume"), reverse=True),
            volume_target,
        ),
        (
            "top_gainer",
            sorted(mover_pool, key=lambda row: ticker_float(row, "priceChangePercent"), reverse=True),
            gainer_target,
        ),
        (
            "top_loser",
            sorted(mover_pool, key=lambda row: ticker_float(row, "priceChangePercent")),
            loser_target,
        ),
        (
            "top_abs_mover",
            sorted(
                mover_pool,
                key=lambda row: abs(ticker_float(row, "priceChangePercent")),
                reverse=True,
            ),
            abs_mover_target,
        ),
    ]
    ordered: list[str] = []
    labels: dict[str, list[str]] = defaultdict(list)
    counts: Counter[str] = Counter()
    for label, bucket, target in buckets:
        for row in bucket:
            if counts[label] >= target:
                break
            symbol = str(row.get("symbol") or "")
            if label not in labels[symbol]:
                labels[symbol].append(label)
                counts[label] += 1
            if symbol not in ordered:
                ordered.append(symbol)
    core_limit = max(1, min(max_symbols, max_symbols - reserve_for_early_hotset))
    for row in buckets[0][1]:
        if len(ordered) >= core_limit:
            break
        symbol = str(row.get("symbol") or "")
        if symbol not in ordered:
            ordered.append(symbol)
            labels[symbol].append("volume_fill")
    selected = ordered[:core_limit]
    return selected, {symbol: labels[symbol] for symbol in selected}, dict(counts)


def load_impulse_config(path: Path) -> ImpulseConfig:
    registry = read_json(path)
    row = next(
        (
            item
            for item in registry.get("engines") or []
            if item.get("strategy_version") == IMPULSE_VERSION
        ),
        None,
    )
    if not isinstance(row, dict) or not row.get("enabled"):
        raise RuntimeError("impulse_engine_not_enabled_for_observation")
    raw = dict(row.get("config") or {})
    raw["execution_enabled"] = False
    fields = ImpulseConfig.__dataclass_fields__
    return ImpulseConfig(**{key: raw[key] for key in fields if key in raw})


def evaluate_public_bars(
    engine: RegimeTransitionImpulseEngineV1,
    symbol: str,
    bars: dict[str, list[dict[str, Any]]],
    source_labels: list[str],
) -> dict[str, Any]:
    evaluated_at = utc_now()
    observation = engine.evaluate(symbol, bars, now=evaluated_at).to_dict()
    observation["public_universe_sources"] = source_labels
    observation["public_evaluated_at"] = evaluated_at.isoformat()
    observation["public_evaluated_time_ms"] = int(evaluated_at.timestamp() * 1000)
    return observation


def fetch_symbol_bars(
    symbol: str,
    observed_ms: int,
    base_url: str,
    bar_limit: int,
    cache_dir: Path | None = None,
) -> dict[str, list[dict[str, Any]]]:
    cache_path = cache_dir / f"{symbol}.json" if cache_dir else None
    cached: dict[str, Any] = {}
    if cache_path and cache_path.exists():
        try:
            candidate = read_json(cache_path)
            if candidate.get("market_data_source") == base_url:
                cached = candidate
        except Exception:
            cached = {}
    output: dict[str, list[dict[str, Any]]] = {}
    for timeframe in ("5m", "15m", "1h", "4h"):
        interval_ms = TIMEFRAME_MS[timeframe]
        rows = [
            row
            for row in (cached.get("bars") or {}).get(timeframe, [])
            if isinstance(row, dict) and int(row.get("close_time") or 0) < observed_ms
        ]
        expected_close = (observed_ms // interval_ms) * interval_ms - 1
        latest_close = max((int(row["close_time"]) for row in rows), default=0)
        if latest_close < expected_close:
            start_ms = (
                max(int(row["open_time"]) for row in rows) + interval_ms
                if rows
                else observed_ms - interval_ms * bar_limit
            )
            fetched = fetch_interval_with_retry(
                symbol,
                timeframe,
                start_ms,
                observed_ms,
                base_url=base_url,
            )
            merged = {
                int(row["open_time"]): row
                for row in rows + fetched
                if int(row.get("close_time") or 0) < observed_ms
            }
            rows = [merged[key] for key in sorted(merged)][-bar_limit:]
        output[timeframe] = rows
    if cache_path:
        atomic_write(
            cache_path,
            {
                "schema_version": "public_shadow_kline_cache_v1",
                "symbol": symbol,
                "market_data_source": base_url,
                "updated_at": utc_now().isoformat(),
                "bars": output,
            },
        )
    return output


def fetch_interval_with_retry(
    symbol: str,
    timeframe: str,
    start_ms: int,
    end_ms: int,
    *,
    base_url: str,
    attempts: int = 3,
    fetcher: Any = fetch_klines,
) -> list[dict[str, Any]]:
    last_error: Exception | None = None
    for attempt in range(1, max(1, attempts) + 1):
        try:
            return fetcher(
                symbol,
                timeframe,
                start_ms,
                end_ms,
                base_url=base_url,
            )
        except Exception as exc:
            last_error = exc
            if attempt < attempts:
                time.sleep(0.5 * attempt)
    assert last_error is not None
    raise last_error


def atomic_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(
        json.dumps(payload, ensure_ascii=True, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    os.replace(temp, path)


def append_new_events(
    observations: list[dict[str, Any]],
    event_log: Path,
    event_index: Path,
) -> int:
    index = read_json(event_index) if event_index.exists() else {}
    seen = {str(value) for value in index.get("observation_ids") or []}
    appended_at = utc_now()
    selected = [
        {
            **row,
            "ledger_appended_at": appended_at.isoformat(),
            "ledger_appended_time_ms": int(appended_at.timestamp() * 1000),
        }
        for row in observations
        if row.get("state") != "scanning"
        and str(row.get("observation_id") or "") not in seen
    ]
    if selected:
        event_log.parent.mkdir(parents=True, exist_ok=True)
        with event_log.open("a", encoding="utf-8") as handle:
            for row in selected:
                handle.write(json.dumps(row, ensure_ascii=True, sort_keys=True) + "\n")
                seen.add(str(row["observation_id"]))
            handle.flush()
            os.fsync(handle.fileno())
    if selected or not event_index.exists():
        atomic_write(
            event_index,
            {
                "schema_version": "public_shadow_impulse_event_index_v1",
                "updated_at": appended_at.isoformat(),
                "observation_ids": sorted(seen),
            },
        )
    return len(selected)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base-url", default=PUBLIC_BASE_URL)
    parser.add_argument("--concurrency", type=int, default=12)
    parser.add_argument("--bar-limit", type=int, default=100)
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--event-log", type=Path)
    parser.add_argument("--event-index", type=Path)
    args = parser.parse_args()

    started = utc_now()
    observed_ms = int(started.timestamp() * 1000)
    exchange_info = get_json(f"{args.base_url}/fapi/v1/exchangeInfo")
    tickers = get_json(f"{args.base_url}/fapi/v1/ticker/24hr")
    if not isinstance(exchange_info, dict) or not isinstance(tickers, list):
        raise RuntimeError("public_universe_payload_invalid")
    symbols, source_labels, bucket_counts = select_public_universe(
        exchange_info,
        tickers,
    )
    config = load_impulse_config(args.registry)
    engine = RegimeTransitionImpulseEngineV1(config)
    if bool(args.event_log) != bool(args.event_index):
        raise RuntimeError("event_log_and_index_must_be_configured_together")

    observations_by_symbol: dict[str, dict[str, Any]] = {}
    errors: list[dict[str, str]] = []
    new_event_count = 0
    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        futures = {
            pool.submit(
                fetch_symbol_bars,
                symbol,
                observed_ms,
                args.base_url,
                args.bar_limit,
                args.cache_dir,
            ): symbol
            for symbol in symbols
        }
        for future in as_completed(futures):
            symbol = futures[future]
            try:
                observation = evaluate_public_bars(
                    engine,
                    symbol,
                    future.result(),
                    source_labels.get(symbol, []),
                )
                plan = observation.get("plan")
                if (
                    observation.get("state") == "entry_ready"
                    and isinstance(plan, dict)
                    and plan.get("execution_enabled") is not False
                ):
                    raise RuntimeError("public_shadow_plan_execution_authority_violation")
                observations_by_symbol[symbol] = observation
                if args.event_log and args.event_index:
                    new_event_count += append_new_events(
                        [observation],
                        args.event_log,
                        args.event_index,
                    )
            except Exception as exc:
                errors.append(
                    {"symbol": symbol, "error": f"{type(exc).__name__}:{exc}"}
                )

    observations = [
        observations_by_symbol[symbol]
        for symbol in symbols
        if symbol in observations_by_symbol
    ]

    state_counts = Counter(str(row.get("state") or "unknown") for row in observations)
    plans = [
        row["plan"]
        for row in observations
        if row.get("state") == "entry_ready" and isinstance(row.get("plan"), dict)
    ]
    if any(plan.get("execution_enabled") is not False for plan in plans):
        raise RuntimeError("public_shadow_plan_execution_authority_violation")
    if args.event_log and args.event_index and not args.event_index.exists():
        append_new_events([], args.event_log, args.event_index)
    payload = {
        "schema_version": "public_shadow_impulse_snapshot_v1",
        "source_layer": "research_lab",
        "producer": "research_lab/scripts/run_public_shadow_impulse_once.py",
        "generated_at": utc_now().isoformat(),
        "started_at": started.isoformat(),
        "authority": "NOT_PROMOTION_ELIGIBLE",
        "execution_enabled": False,
        "v4_connected": False,
        "market_data_source": args.base_url,
        "market_data_contract": "PUBLIC_ONLY_NO_DEMO_CANDIDATE_MEMBERSHIP",
        "cache": {
            "enabled": args.cache_dir is not None,
            "path": str(args.cache_dir) if args.cache_dir else None,
            "closed_bars_only": True,
        },
        "universe": {
            "source": "public_exchange_info_plus_public_24h_ticker",
            "symbol_count": len(symbols),
            "symbols": symbols,
            "source_labels": source_labels,
            "bucket_counts": bucket_counts,
        },
        "observation_count": len(observations),
        "plan_count": len(plans),
        "state_counts": dict(state_counts),
        "fetch_error_count": len(errors),
        "new_event_count": new_event_count,
        "errors": errors,
        "plans": plans,
        "observations": observations,
    }
    atomic_write(args.output, payload)
    print(
        json.dumps(
            {
                key: payload[key]
                for key in (
                    "generated_at",
                    "authority",
                    "execution_enabled",
                    "v4_connected",
                    "observation_count",
                    "plan_count",
                    "state_counts",
                    "fetch_error_count",
                )
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0 if observations and not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
