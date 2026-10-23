"""Read-only CPC Long stop-wave comparison using closed decision-time bars.

This tool never writes runtime state and never calls Demo/private endpoints. It
reconstructs decision-time indicators from Binance USD-M public closed 1h bars
for three cohorts: the requested stop wave, the immediately preceding winning
Longs, and winning Longs that occurred during the wave.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from .cpc_entry_quality_forward_telemetry import _decision_metrics
from .cpc_entry_quality import evaluate_continuation_entry


API = "https://fapi.binance.com/fapi/v1/klines"


def _datetime(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _decision_time_ms(opened_at: str) -> int:
    opened = _datetime(opened_at)
    boundary = opened.replace(minute=0, second=0, microsecond=0)
    return int((boundary - timedelta(milliseconds=1)).timestamp() * 1000)


@lru_cache(maxsize=256)
def _fetch(symbol: str, decision_time: int, *, limit: int = 64,
           attempts: int = 3) -> list[dict[str, Any]]:
    query = urllib.parse.urlencode({
        "symbol": symbol, "interval": "1h", "endTime": decision_time,
        "limit": limit,
    })
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(f"{API}?{query}", timeout=15) as response:
                payload = json.load(response)
            if not isinstance(payload, list):
                raise ValueError(f"unexpected_payload:{symbol}")
            bars = [{
                "open_time": int(row[0]), "open": float(row[1]),
                "high": float(row[2]), "low": float(row[3]),
                "close": float(row[4]), "close_time": int(row[6]),
            } for row in payload]
            if not bars or bars[-1]["close_time"] != decision_time:
                raise ValueError(f"decision_bar_missing:{symbol}:{decision_time}")
            return bars
        except Exception as exc:  # bounded public-read retry
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(str(last_error))


@lru_cache(maxsize=256)
def _fetch_5m(symbol: str, decision_time: int) -> list[dict[str, Any]]:
    query = urllib.parse.urlencode({
        "symbol": symbol, "interval": "5m", "startTime": decision_time + 1,
        "endTime": decision_time + 3_600_000, "limit": 12,
    })
    with urllib.request.urlopen(f"{API}?{query}", timeout=15) as response:
        payload = json.load(response)
    return [{
        "symbol": symbol, "timeframe": "5m", "closed": True,
        "open_time": int(raw[0]), "high": float(raw[2]), "low": float(raw[3]),
        "close": float(raw[4]), "close_time": int(raw[6]),
    } for raw in payload]


def _value(metrics: dict[str, Any], name: str) -> float | int | None:
    value = metrics[name]["value"]
    return value if isinstance(value, (int, float)) and math.isfinite(value) else None


def _measure(row: dict[str, Any]) -> dict[str, Any]:
    decision_time = _decision_time_ms(row["opened_at"])
    bars = _fetch(row["symbol"], decision_time)
    metrics = _decision_metrics(
        bars, side="long",
        source_ref=f"binance-usdm-public:{row['symbol']}:1h:{decision_time}",
        rejected=0,
    )
    return {
        "symbol": row["symbol"], "opened_at": row["opened_at"],
        "closed_at": row["closed_at"], "outcome": row["outcome"],
        "net_pnl_usdt": float(row["net_pnl_usdt"]),
        "realized_r": float(row["realized_r"]),
        "decision_time": decision_time,
        "decision_close": bars[-1]["close"],
        "atr14": _value(metrics, "atr14"),
        "rsi14": _value(metrics, "rsi14"),
        "ema20_atr_extension": _value(metrics, "directional_ema20_atr_extension"),
        "momentum_acceleration": _value(
            metrics, "directional_momentum_acceleration_1h_vs_prior3"),
        "trend_age": _value(metrics, "trend_age_directional_closes"),
        "close_location": _value(
            metrics, "decision_candle_directional_close_location"),
        "candle_rejection": _value(metrics, "decision_candle_directional_rejection"),
        "return_4": _value(metrics, "return_4"),
        "return_12": _value(metrics, "return_12"),
    }


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {
        "count": len(rows),
        "net_pnl_usdt": sum(row["net_pnl_usdt"] for row in rows),
        "mean_realized_r": statistics.fmean(row["realized_r"] for row in rows),
    }
    for name in (
        "rsi14", "ema20_atr_extension", "momentum_acceleration", "trend_age",
        "close_location", "candle_rejection", "return_4", "return_12",
    ):
        values = [float(row[name]) for row in rows if row[name] is not None]
        result[name] = {
            "defined": len(values),
            "mean": statistics.fmean(values) if values else None,
            "median": statistics.median(values) if values else None,
            "min": min(values) if values else None,
            "max": max(values) if values else None,
        }
    return result


def _mature_impulse(row: dict[str, Any]) -> bool:
    """Conservative route-demotion hypothesis, never an execution decision."""
    return bool(
        row["rsi14"] is not None and row["rsi14"] >= 80.0
        and row["ema20_atr_extension"] is not None
        and row["ema20_atr_extension"] >= 2.4
        and (
            row["momentum_acceleration"] is not None
            and row["momentum_acceleration"] <= 0.02
            or row["trend_age"] is not None and row["trend_age"] >= 8
        )
    )


def _guard_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    flagged = [row for row in rows if _mature_impulse(row)]
    return {
        "hypothesis": (
            "rsi14>=80 and ema20_atr_extension>=2.4 and "
            "(momentum_acceleration<=0.02 or trend_age>=8)"
        ),
        "action_under_review": "DEMOTE_EARLY_TO_RETEST_RESUME_NOT_REJECT",
        "evaluated": len(rows),
        "flagged": len(flagged),
        "flagged_wins": sum(row["net_pnl_usdt"] > 0 for row in flagged),
        "flagged_losses": sum(row["net_pnl_usdt"] < 0 for row in flagged),
        "flagged_net_pnl_usdt": sum(row["net_pnl_usdt"] for row in flagged),
        "flagged_symbols": [row["symbol"] for row in flagged],
    }


def _retest_counterfactual(row: dict[str, Any]) -> dict[str, Any]:
    policy = {
        "schema_version": "CPCEntryQualityPolicyV1", "approval_status": "APPROVED",
        "enabled": True,
        "continuation_entry": {
            "enabled": True, "confirmation_timeframe": "5m",
            "max_early_extension_r": "0.25", "original_invalidation_r": "1",
            "max_resume_extension_r": "0.25",
        },
    }
    snapshot = {"rows": [{
        "symbol": row["symbol"], "close": row["decision_close"],
        "atr14": row["atr14"],
    }]}
    candidate = {"symbol": row["symbol"], "side": "long",
                 "decision_time": row["decision_time"]}
    bars = _fetch_5m(row["symbol"], row["decision_time"])
    last: dict[str, Any] | None = None
    for index, bar in enumerate(bars):
        last = evaluate_continuation_entry(
            candidate=candidate, snapshot=snapshot, closed_5m_bars=bars[:index + 1],
            quote={"best_ask": str(bar["close"]), "best_bid": str(bar["close"])},
            policy=policy, now_ms=bar["close_time"],
        )
        if last["status"] in {"READY", "REJECTED_INVALIDATED",
                              "REJECTED_MISSED_MOVE", "UNAVAILABLE"}:
            break
    return {
        "symbol": row["symbol"], "actual_outcome": row["outcome"],
        "actual_net_pnl_usdt": row["net_pnl_usdt"],
        "public_5m_approximation": True,
        "counterfactual_status": last["status"] if last else "NO_5M_BARS",
        "counterfactual_route": last.get("route") if last else None,
        "counterfactual_reason": last.get("reason") if last else None,
        "evidence_bars": len(bars),
    }


def analyze(report: dict[str, Any], *, start_symbol: str,
            policy_start: datetime) -> dict[str, Any]:
    rows = sorted(report["rows"], key=lambda row: _datetime(row["closed_at"]))
    starts = [row for row in rows if row["symbol"] == start_symbol]
    if not starts:
        raise ValueError(f"start_symbol_not_found:{start_symbol}")
    cutoff = _datetime(starts[0]["closed_at"])
    stop_wave = [row for row in rows if row["side"] == "long"
                 and row["outcome"] == "stop" and _datetime(row["closed_at"]) >= cutoff]
    baseline_pool = [row for row in rows if row["side"] == "long"
                     and float(row["net_pnl_usdt"]) > 0
                     and _datetime(row["closed_at"]) < cutoff]
    baseline = baseline_pool[-len(stop_wave):]
    wave_winners = [row for row in rows if row["side"] == "long"
                    and float(row["net_pnl_usdt"]) > 0
                    and _datetime(row["closed_at"]) >= cutoff]
    post_policy = [row for row in rows if row["side"] == "long"
                   and _datetime(row["opened_at"]) >= policy_start]
    cohorts = {
        "baseline_winners": [_measure(row) for row in baseline],
        "stop_wave": [_measure(row) for row in stop_wave],
        "wave_winners": [_measure(row) for row in wave_winners],
        "post_policy_longs": [_measure(row) for row in post_policy],
    }
    flagged = [row for row in cohorts["post_policy_longs"] if _mature_impulse(row)]
    return {
        "schema_version": "CPCLongStopWaveAnalysisV1",
        "generated_at": datetime.now().astimezone().isoformat(),
        "authority": "READ_ONLY_RESEARCH",
        "source": "canonical closed report + Binance USD-M public closed 1h bars",
        "start_symbol": start_symbol,
        "wave_cutoff": starts[0]["closed_at"],
        "cohorts": cohorts,
        "aggregates": {name: _aggregate(group) for name, group in cohorts.items()},
        "mature_impulse_guard": _guard_summary(cohorts["post_policy_longs"]),
        "flagged_retest_resume_counterfactual": [
            _retest_counterfactual(row) for row in flagged
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--closed-report", required=True, type=Path)
    parser.add_argument("--start-symbol", default="BLESSUSDT")
    parser.add_argument("--policy-start", default="2026-09-19T03:10:33+00:00")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = analyze(
        json.loads(args.closed_report.read_text(encoding="utf-8")),
        start_symbol=args.start_symbol.upper(), policy_start=_datetime(args.policy_start),
    )
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
