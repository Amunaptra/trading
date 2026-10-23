#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import statistics
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from strategy_layer.regime_transition_impulse_v1 import (
    ImpulseConfig,
    find_regime_transition_impulse,
)


PUBLIC_BASE_URL = "https://fapi.binance.com"
INTERVAL_MS = {"5m": 300_000, "15m": 900_000, "1h": 3_600_000}


def parse_time(value: str) -> datetime:
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def load_events(path: Path, cutoff_ms: int) -> list[dict[str, Any]]:
    unique: dict[tuple[str, int], dict[str, Any]] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            event_time_ms = int(row.get("event_time_ms") or 0)
            if (
                row.get("strategy_version")
                != "regime_transition_impulse_15m_v1"
                or row.get("state") != "entry_ready"
                or event_time_ms < cutoff_ms
            ):
                continue
            unique[(str(row.get("symbol") or ""), event_time_ms)] = row
    return sorted(unique.values(), key=lambda row: int(row["event_time_ms"]))


def decode_kline(row: list[Any]) -> dict[str, Any]:
    return {
        "open_time": int(row[0]),
        "open": float(row[1]),
        "high": float(row[2]),
        "low": float(row[3]),
        "close": float(row[4]),
        "volume": float(row[5]),
        "close_time": int(row[6]),
        "quote_volume": float(row[7]),
    }


def fetch_klines(
    symbol: str,
    interval: str,
    start_ms: int,
    end_ms: int,
    *,
    base_url: str = PUBLIC_BASE_URL,
    timeout: float = 20.0,
) -> list[dict[str, Any]]:
    query = urllib.parse.urlencode(
        {
            "symbol": symbol,
            "interval": interval,
            "startTime": start_ms,
            "endTime": end_ms,
            "limit": 1000,
        }
    )
    request = urllib.request.Request(
        f"{base_url}/fapi/v1/klines?{query}",
        headers={"User-Agent": "trading-source-audit/1.0"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.load(response)
    if not isinstance(payload, list):
        raise RuntimeError(f"unexpected_kline_payload:{symbol}:{interval}")
    return [decode_kline(row) for row in payload]


def finite_median(values: list[float]) -> float | None:
    clean = [value for value in values if math.isfinite(value)]
    return statistics.median(clean) if clean else None


def direct_volume_metrics(
    bars: list[dict[str, Any]], event_time_ms: int, lookback: int
) -> dict[str, Any]:
    index = next(
        (i for i, row in enumerate(bars) if int(row["close_time"]) == event_time_ms),
        None,
    )
    if index is None or index < lookback:
        return {"available": False}
    event = bars[index]
    history = bars[index - lookback : index]
    baseline = statistics.median(float(row["volume"]) for row in history)
    ratio = float(event["volume"]) / baseline if baseline > 0 else None
    return {
        "available": True,
        "volume_ratio": ratio,
        "event_quote_volume": float(event["quote_volume"]),
        "event_open": float(event["open"]),
        "event_close": float(event["close"]),
    }


def continuity_metrics(
    bars_5m: list[dict[str, Any]],
    event_open_ms: int,
    event_close_ms: int,
    side: str,
    config: ImpulseConfig,
) -> dict[str, Any]:
    rows = [
        row
        for row in bars_5m
        if int(row["open_time"]) >= event_open_ms
        and int(row["close_time"]) <= event_close_ms
    ]
    directional = [
        row
        for row in rows
        if (
            float(row["close"]) > float(row["open"])
            if side == "long"
            else float(row["close"]) < float(row["open"])
        )
    ]
    total_volume = sum(float(row["volume"]) for row in rows)
    max_fraction = (
        max(float(row["volume"]) for row in rows) / total_volume
        if rows and total_volume > 0
        else 1.0
    )
    passed = (
        len(rows) >= 3
        and len(directional) >= config.min_directional_5m_bars
        and max_fraction <= config.max_single_5m_volume_fraction
    )
    return {
        "bar_count": len(rows),
        "directional_bar_count": len(directional),
        "max_single_bar_volume_fraction": max_fraction,
        "passed": passed,
    }


def audit_event(
    event: dict[str, Any],
    series: dict[str, list[dict[str, Any]]],
    config: ImpulseConfig,
) -> dict[str, Any]:
    event_time_ms = int(event["event_time_ms"])
    side = str(event.get("side") or "")
    demo_impulse = (event.get("evidence") or {}).get("impulse") or {}
    bars_15m = [row for row in series["15m"] if row["close_time"] <= event_time_ms]
    bars_1h = [row for row in series["1h"] if row["close_time"] <= event_time_ms]
    direct = direct_volume_metrics(bars_15m, event_time_ms, config.signal_lookback_bars)
    candidate = find_regime_transition_impulse(bars_15m, bars_1h, config)
    same_event = bool(candidate and int(candidate["close_time"]) == event_time_ms)
    same_side = bool(same_event and candidate.get("side") == side)
    event_open_ms = event_time_ms - INTERVAL_MS["15m"] + 1
    continuity = continuity_metrics(
        series["5m"], event_open_ms, event_time_ms, side, config
    )
    reasons: list[str] = []
    if not direct.get("available"):
        reasons.append("public_event_or_history_missing")
    elif float(direct.get("volume_ratio") or 0.0) < config.min_volume_ratio:
        reasons.append("public_volume_below_threshold")
    if not same_event:
        reasons.append("public_price_structure_not_same_event")
    elif not same_side:
        reasons.append("public_direction_mismatch")
    if not continuity["passed"]:
        reasons.append("public_5m_continuity_failed")
    confirmed = bool(
        direct.get("available")
        and float(direct.get("volume_ratio") or 0.0) >= config.min_volume_ratio
        and same_side
        and continuity["passed"]
    )
    return {
        "symbol": event.get("symbol"),
        "event_time_ms": event_time_ms,
        "event_time": datetime.fromtimestamp(
            event_time_ms / 1000, tz=timezone.utc
        ).isoformat(),
        "side": side,
        "demo_volume_ratio": demo_impulse.get("volume_ratio"),
        "public_volume_ratio": direct.get("volume_ratio"),
        "public_event_quote_volume": direct.get("event_quote_volume"),
        "public_same_event": same_event,
        "public_same_side": same_side,
        "public_5m_continuity": continuity,
        "public_confirmed": confirmed,
        "reasons": reasons,
    }


def build_summary(rows: list[dict[str, Any]], errors: list[dict[str, str]]) -> dict[str, Any]:
    demo_ratios = [float(row["demo_volume_ratio"]) for row in rows if row.get("demo_volume_ratio") is not None]
    public_ratios = [float(row["public_volume_ratio"]) for row in rows if row.get("public_volume_ratio") is not None]
    reason_counts = Counter(reason for row in rows for reason in row["reasons"])
    return {
        "event_count": len(rows),
        "symbol_count": len({row["symbol"] for row in rows}),
        "public_confirmed_count": sum(bool(row["public_confirmed"]) for row in rows),
        "public_confirmed_rate": (
            sum(bool(row["public_confirmed"]) for row in rows) / len(rows)
            if rows
            else 0.0
        ),
        "public_same_event_side_count": sum(bool(row["public_same_side"]) for row in rows),
        "public_volume_pass_count": sum(float(row.get("public_volume_ratio") or 0.0) >= 1.5 for row in rows),
        "public_5m_continuity_pass_count": sum(bool(row["public_5m_continuity"]["passed"]) for row in rows),
        "demo_volume_ratio_median": finite_median(demo_ratios),
        "public_volume_ratio_median": finite_median(public_ratios),
        "reason_counts": dict(reason_counts),
        "fetch_errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--cutoff", default="2026-07-30T21:00:00+00:00")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base-url", default=PUBLIC_BASE_URL)
    parser.add_argument("--request-delay", type=float, default=0.05)
    args = parser.parse_args()

    cutoff_ms = int(parse_time(args.cutoff).timestamp() * 1000)
    events = load_events(args.events, cutoff_ms)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for event in events:
        grouped[str(event["symbol"])].append(event)

    config = ImpulseConfig()
    audited: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for symbol, symbol_events in sorted(grouped.items()):
        start_ms = min(int(row["event_time_ms"]) for row in symbol_events) - 12 * 3_600_000
        end_ms = max(int(row["event_time_ms"]) for row in symbol_events)
        try:
            series = {
                interval: fetch_klines(
                    symbol,
                    interval,
                    start_ms,
                    end_ms,
                    base_url=args.base_url,
                )
                for interval in ("5m", "15m", "1h")
            }
        except Exception as exc:
            errors.append({"symbol": symbol, "error": f"{type(exc).__name__}:{exc}"})
            continue
        audited.extend(audit_event(event, series, config) for event in symbol_events)
        if args.request_delay > 0:
            time.sleep(args.request_delay)

    payload = {
        "schema_version": "impulse_market_data_source_audit_v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "authority": "READ_ONLY_NOT_EXECUTION_INPUT",
        "demo_source": "strategy_event_embedded_demo_ohlcv_evidence",
        "comparison_source": args.base_url,
        "cutoff": args.cutoff,
        "config": {
            "signal_lookback_bars": config.signal_lookback_bars,
            "min_volume_ratio": config.min_volume_ratio,
            "min_directional_5m_bars": config.min_directional_5m_bars,
            "max_single_5m_volume_fraction": config.max_single_5m_volume_fraction,
        },
        "summary": build_summary(audited, errors),
        "events": audited,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=True, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(json.dumps(payload["summary"], indent=2, sort_keys=True))
    return 0 if audited else 2


if __name__ == "__main__":
    raise SystemExit(main())
