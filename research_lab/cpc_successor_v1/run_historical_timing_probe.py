"""Run a bounded, causal timing probe from local Binance Vision archives."""

from __future__ import annotations

import argparse
import csv
import json
import math
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from research_lab.cpc_successor_v1.timing_evidence import build_timing_evidence


COLUMNS = (
    "open_time", "open", "high", "low", "close", "volume", "close_time",
    "quote_volume", "trade_count", "taker_base", "taker_quote", "ignore",
)


def _read_archive(path: Path) -> list[dict[str, Any]]:
    with zipfile.ZipFile(path) as archive:
        members = [name for name in archive.namelist() if name.endswith(".csv")]
        if len(members) != 1:
            raise ValueError(f"expected_one_csv:{path}")
        with archive.open(members[0]) as stream:
            rows = csv.DictReader((line.decode("utf-8") for line in stream), fieldnames=COLUMNS)
            result: list[dict[str, Any]] = []
            for raw in rows:
                try:
                    result.append({
                        "open_time": int(raw["open_time"]),
                        "close_time": int(raw["close_time"]),
                        "open": float(raw["open"]),
                        "high": float(raw["high"]),
                        "low": float(raw["low"]),
                        "close": float(raw["close"]),
                    })
                except (TypeError, ValueError):
                    # Some Binance Vision files include a header row.
                    continue
    return result


def _atr14(rows: list[dict[str, Any]]) -> float:
    if len(rows) < 15:
        raise ValueError("insufficient_hourly_history_for_atr14")
    true_ranges: list[float] = []
    for previous, current in zip(rows[-15:-1], rows[-14:]):
        previous_close = float(previous["close"])
        true_ranges.append(max(
            float(current["high"]) - float(current["low"]),
            abs(float(current["high"]) - previous_close),
            abs(float(current["low"]) - previous_close),
        ))
    result = sum(true_ranges) / len(true_ranges)
    if not math.isfinite(result) or result <= 0:
        raise ValueError("atr14_invalid")
    return result


def _parse_decision(value: str) -> int:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    parsed = parsed.astimezone(timezone.utc)
    if parsed.minute != 0 or parsed.second != 0 or parsed.microsecond != 0:
        raise ValueError("decision must be an exact UTC hour boundary")
    return int(parsed.timestamp() * 1000) - 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--side", choices=("long", "short"), default="long")
    parser.add_argument("--month", required=True, help="YYYY-MM archive month")
    parser.add_argument("--decision", required=True, help="UTC boundary, e.g. 2026-01-15T01:00:00Z")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    symbol = args.symbol.upper()
    decision_time = _parse_decision(args.decision)
    monthly = args.root / "monthly" / "klines" / symbol
    one_hour_path = monthly / "1h" / f"{symbol}-1h-{args.month}.zip"
    five_minute_path = monthly / "5m" / f"{symbol}-5m-{args.month}.zip"
    hourly = _read_archive(one_hour_path)
    five_minute = _read_archive(five_minute_path)
    hourly_visible = [row for row in hourly if int(row["close_time"]) <= decision_time]
    if not hourly_visible or int(hourly_visible[-1]["close_time"]) != decision_time:
        raise ValueError("decision_hour_not_present")
    reference = float(hourly_visible[-1]["close"])
    atr14 = _atr14(hourly_visible)
    risk_distance = atr14 * 1.25

    post_decision = [
        row for row in five_minute
        if decision_time < int(row["close_time"]) <= decision_time + 12 * 300_000
    ]
    if len(post_decision) != 12:
        raise ValueError(f"expected_12_post_decision_bars:got_{len(post_decision)}")
    snapshots = [build_timing_evidence(
        symbol=symbol,
        side=args.side,
        decision_time=decision_time,
        as_of_ms=decision_time,
        signal_reference=reference,
        risk_distance=risk_distance,
        closed_5m_bars=post_decision,
    )]
    for bar in post_decision:
        snapshots.append(build_timing_evidence(
            symbol=symbol,
            side=args.side,
            decision_time=decision_time,
            as_of_ms=int(bar["close_time"]),
            signal_reference=reference,
            risk_distance=risk_distance,
            closed_5m_bars=post_decision,
        ))

    payload = {
        "schema_version": "CPCSuccessorHistoricalTimingProbeV1",
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "eligible_for_execution": False,
        "source": {
            "provider": "Binance Vision local archive",
            "hourly_archive": str(one_hour_path),
            "five_minute_archive": str(five_minute_path),
            "decision_time": decision_time,
            "decision_boundary_utc": args.decision,
            "signal_reference": reference,
            "atr14_sma": atr14,
            "risk_distance": risk_distance,
            "risk_distance_rule": "1.25 * closed-1h ATR14 SMA",
        },
        "snapshots": snapshots,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
