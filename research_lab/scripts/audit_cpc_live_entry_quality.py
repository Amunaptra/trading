"""Read-only CPC live entry-quality audit.

Joins canonical closed trades with immutable CPC runtime artifacts and the
Collector's closed 1h bars.  It does not call the exchange and never mutates
runtime state.  The report separates signal quality from execution location:

* signal-to-fill drift in basis points and original risk units;
* BTC 12h/EMA20/ATR context at the decision cutoff;
* RSI, EMA/ATR extension, trend age and remaining 20h room for the symbol;
* direction/outcome aggregates.

The audit is intentionally descriptive.  It does not optimize thresholds or
authorize a strategy/runtime change.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import mean, median
from typing import Any, Iterable, Mapping


SCHEMA_VERSION = "CPCLiveEntryQualityAuditV1"


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _timestamp_ms(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        value = int(value)
        return value if value >= 0 else None
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        return int(datetime.fromisoformat(text).timestamp() * 1000)
    except ValueError:
        return None


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8") as handle:
            for raw in handle:
                try:
                    value = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if isinstance(value, dict):
                    rows.append(value)
    except OSError:
        return []
    return rows


def _tail_lines(path: Path, limit: int) -> list[str]:
    """Read a bounded number of final lines without loading a large JSONL."""
    if limit <= 0:
        return []
    result: deque[str] = deque(maxlen=limit)
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                result.append(line)
    except OSError:
        return []
    return list(result)


@dataclass(frozen=True)
class Bar:
    open_time: int
    close_time: int
    open: float
    high: float
    low: float
    close: float


def _load_closed_bars(path: Path, *, cutoff_ms: int, line_limit: int = 12_000) -> list[Bar]:
    by_open: dict[int, Bar] = {}
    for raw in _tail_lines(path, line_limit):
        try:
            row = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(row, Mapping) or row.get("closed") is not True:
            continue
        open_time = _timestamp_ms(row.get("open_time"))
        close_time = _timestamp_ms(row.get("close_time"))
        values = tuple(_number(row.get(name)) for name in ("open", "high", "low", "close"))
        if (open_time is None or close_time is None or close_time > cutoff_ms
                or any(value is None or value <= 0 for value in values)):
            continue
        by_open[open_time] = Bar(open_time, close_time, *values)  # latest duplicate wins
    return sorted(by_open.values(), key=lambda bar: bar.open_time)


def _ema(values: Iterable[float], period: int) -> float | None:
    rows = list(values)
    if len(rows) < period:
        return None
    alpha = 2.0 / (period + 1.0)
    value = mean(rows[:period])
    for item in rows[period:]:
        value = alpha * item + (1.0 - alpha) * value
    return value


def _atr(bars: list[Bar], period: int = 14) -> float | None:
    if len(bars) < period + 1:
        return None
    ranges = [
        max(bar.high - bar.low, abs(bar.high - bars[index - 1].close),
            abs(bar.low - bars[index - 1].close))
        for index, bar in enumerate(bars[1:], start=1)
    ]
    return mean(ranges[-period:])


def _rsi(closes: list[float], period: int = 14) -> float | None:
    if len(closes) < period + 1:
        return None
    changes = [right - left for left, right in zip(closes, closes[1:])][-period:]
    gains = sum(max(change, 0.0) for change in changes) / period
    losses = sum(max(-change, 0.0) for change in changes) / period
    if losses == 0:
        return 100.0
    relative = gains / losses
    return 100.0 - (100.0 / (1.0 + relative))


def _trend_age(bars: list[Bar], side: str, ema20: float | None) -> int | None:
    if ema20 is None:
        return None
    age = 0
    for bar in reversed(bars):
        aligned = bar.close >= ema20 if side == "long" else bar.close <= ema20
        if not aligned:
            break
        age += 1
    return age


def _context(bars: list[Bar], side: str, *, risk_distance: float | None) -> dict[str, Any]:
    closes = [bar.close for bar in bars]
    last = bars[-1] if bars else None
    ema20 = _ema(closes, 20)
    atr14 = _atr(bars)
    rsi14 = _rsi(closes)
    return_12h = ((last.close / closes[-13] - 1.0) if last and len(closes) >= 13 else None)
    extension_atr = ((last.close - ema20) / atr14
                     if last and ema20 is not None and atr14 not in (None, 0) else None)
    room_r = None
    if last and risk_distance not in (None, 0) and len(bars) >= 20:
        window = bars[-20:]
        room = ((max(bar.high for bar in window) - last.close) if side == "long"
                else (last.close - min(bar.low for bar in window)))
        room_r = room / risk_distance
    return {
        "close": last.close if last else None,
        "return_12h": return_12h,
        "ema20": ema20,
        "atr14": atr14,
        "rsi14": rsi14,
        "extension_from_ema20_atr": extension_atr,
        "trend_age_1h_bars": _trend_age(bars, side, ema20),
        "room_to_20h_extreme_r": room_r,
    }


def _artifact_rows(root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    folder = root / "research_lab/runtime/cpc_artifacts"
    for path in sorted(folder.glob("*.json")):
        artifact = _read_json(path)
        candidate = artifact.get("candidate")
        plan = artifact.get("execution_plan")
        protection = artifact.get("protection_plan")
        if not all(isinstance(item, Mapping) for item in (candidate, plan, protection)):
            continue
        position = protection.get("position_evidence")
        if not isinstance(position, Mapping):
            continue
        rows.append({"path": path, "artifact": artifact, "candidate": candidate,
                     "plan": plan, "protection": protection, "position": position})
    return rows


def _match_artifact(closed: Mapping[str, Any], artifacts: list[dict[str, Any]]) -> dict[str, Any] | None:
    symbol = str(closed.get("symbol") or "").upper()
    closed_at = _timestamp_ms(closed.get("binance_closed_at") or closed.get("closed_at"))
    matches = []
    for row in artifacts:
        if str(row["candidate"].get("symbol") or "").upper() != symbol:
            continue
        prepared = _timestamp_ms(row["artifact"].get("prepared_at_ms"))
        if closed_at is not None and prepared is not None and prepared > closed_at:
            continue
        matches.append(row)
    return max(matches, key=lambda row: _timestamp_ms(row["artifact"].get("prepared_at_ms")) or 0,
               default=None)


def build_audit(root: Path) -> dict[str, Any]:
    closed = [row for row in _read_jsonl(root / "execution_layer_v4/runtime/closed_trades.jsonl")
              if str(row.get("engine") or "") == "cpc_alpha_program_v1"]
    artifacts = _artifact_rows(root)
    trades: list[dict[str, Any]] = []
    for closed_row in closed:
        match = _match_artifact(closed_row, artifacts)
        if match is None:
            continue
        artifact, candidate, plan, position = (
            match["artifact"], match["candidate"], match["plan"], match["position"])
        producer = artifact.get("producer") if isinstance(artifact.get("producer"), Mapping) else {}
        draft = producer.get("draft") if isinstance(producer.get("draft"), Mapping) else {}
        draft_plan = draft.get("plan") if isinstance(draft.get("plan"), Mapping) else {}
        symbol = str(candidate.get("symbol") or "").upper()
        side = str(candidate.get("side") or plan.get("side") or "").lower()
        decision_time = _timestamp_ms(candidate.get("decision_time"))
        signal_reference = _number(draft_plan.get("entry_reference"))
        draft_stop = _number(draft_plan.get("stop"))
        fill_price = _number(position.get("entry_price"))
        risk_distance = (abs(signal_reference - draft_stop)
                         if signal_reference is not None and draft_stop is not None else None)
        direction = 1.0 if side == "long" else -1.0
        drift_bp = (direction * (fill_price / signal_reference - 1.0) * 10_000
                    if fill_price and signal_reference else None)
        drift_r = (direction * (fill_price - signal_reference) / risk_distance
                   if fill_price is not None and signal_reference is not None
                   and risk_distance not in (None, 0) else None)
        symbol_bars = (_load_closed_bars(
            root / "ws_collector/data/klines" / symbol / "1h.jsonl", cutoff_ms=decision_time)
            if decision_time is not None else [])
        btc_bars = (_load_closed_bars(
            root / "ws_collector/data/klines/BTCUSDT/1h.jsonl", cutoff_ms=decision_time)
            if decision_time is not None else [])
        net = _number(closed_row.get("net_pnl_usdt"))
        trades.append({
            "candidate_id": candidate.get("candidate_id"),
            "symbol": symbol,
            "side": side,
            "decision_time": decision_time,
            "knowledge_lag_seconds": ((int(candidate.get("as_of_ms")) - decision_time) / 1000
                                      if decision_time is not None
                                      and isinstance(candidate.get("as_of_ms"), int) else None),
            "signal_reference": signal_reference,
            "actual_fill": fill_price,
            "signal_to_fill_directional_drift_bp": drift_bp,
            "signal_to_fill_directional_drift_r": drift_r,
            "outcome": closed_row.get("outcome"),
            "net_pnl_usdt": net,
            "win": net is not None and net > 0,
            "selector_score": candidate.get("selector_score"),
            "rank_metrics": candidate.get("rank_metrics"),
            "symbol_context": _context(symbol_bars, side, risk_distance=risk_distance),
            "btc_context": _context(btc_bars, side, risk_distance=None),
            "artifact": str(match["path"].relative_to(root)),
        })

    def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
        net = [row["net_pnl_usdt"] for row in rows if row["net_pnl_usdt"] is not None]
        drift = [row["signal_to_fill_directional_drift_bp"] for row in rows
                 if row["signal_to_fill_directional_drift_bp"] is not None]
        return {
            "count": len(rows),
            "wins": sum(row["win"] for row in rows),
            "stops": sum(row["outcome"] == "stop" for row in rows),
            "net_pnl_usdt": sum(net),
            "mean_directional_drift_bp": mean(drift) if drift else None,
            "median_directional_drift_bp": median(drift) if drift else None,
        }

    by_side = {side: aggregate([row for row in trades if row["side"] == side])
               for side in ("long", "short")}
    by_result = {result: aggregate([row for row in trades if row["win"] is (result == "win")])
                 for result in ("win", "loss")}
    return {
        "schema_version": SCHEMA_VERSION,
        "read_only": True,
        "trade_count": len(trades),
        "by_side": by_side,
        "by_result": by_result,
        "trades": sorted(trades, key=lambda row: row["decision_time"] or 0),
        "limitations": [
            "Small natural Demo sample; descriptive evidence is not a profitability proof.",
            "Artifact matching is symbol/time based because the compact closed ledger omits candidate_id.",
            "Threshold selection or live promotion requires a separate causal replay and approval.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = build_audit(args.root.resolve())
    payload = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
