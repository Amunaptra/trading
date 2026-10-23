from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

from research_lab.scripts import replay_current_breakout_engines_v1 as replay
from strategy_layer.breakout_price_action_v1 import (
    CONTINUATION_VERSION,
    FAILURE_VERSION,
    BreakoutAcceptanceContinuationEngineV1,
    BreakoutFailureRangeReversalEngineV1,
)


STAMP = "EXPLORATORY_NOT_EXECUTION_AUTHORITY"
SCHEMA_VERSION = "breakout_continuation_entry_diagnosis_v1"


def canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected object: {path}")
    return payload


def load_events(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def ratio_to_prior_median(
    frame: pd.DataFrame,
    close_time: int,
    column: str = "volume",
    lookback: int = 20,
) -> float | None:
    eligible = frame[frame["close_time"] <= close_time]
    if eligible.empty:
        return None
    current = float(eligible.iloc[-1][column])
    prior = eligible.iloc[-(lookback + 1) : -1][column].astype(float)
    if len(prior) < lookback:
        return None
    denominator = float(prior.median())
    return current / denominator if denominator > 0 else None


def quote_volume_24h(frame: pd.DataFrame, close_time: int) -> float | None:
    eligible = frame[frame["close_time"] <= close_time].tail(24)
    if len(eligible) < 24:
        return None
    return float((eligible["close"].astype(float) * eligible["volume"].astype(float)).sum())


def plan_features(
    plan: dict[str, Any],
    bars: dict[str, pd.DataFrame],
) -> dict[str, Any]:
    evidence = plan.get("evidence") or {}
    breakout = evidence.get("breakout") or {}
    acceptance = evidence.get("acceptance_bars") or []
    economics = evidence.get("economics") or {}
    side = str(plan["side"])
    direction = 1.0 if side == "long" else -1.0
    atr = float(breakout.get("atr") or 0.0)
    entry = float(plan["entry"])
    breakout_close = float(breakout.get("close") or entry)
    breakout_level = float(breakout.get("level") or breakout_close)
    event_time = int(plan["event_time_ms"])
    breakout_close_time = int(breakout.get("close_time") or event_time)
    acceptance_last_time = int(acceptance[-1]["close_time"]) if acceptance else event_time
    acceptance_progress = 0.0
    if len(acceptance) >= 2 and atr > 0:
        acceptance_progress = (
            float(acceptance[-1]["close"]) - float(acceptance[0]["close"])
        ) * direction / atr
    btc_context = str(plan.get("btc_context") or "neutral")
    btc_alignment = (
        "aligned" if btc_context == side else "neutral" if btc_context == "neutral" else "counter"
    )
    hour = pd.Timestamp(event_time, unit="ms", tz="UTC").hour
    session = "asia" if hour < 8 else "europe" if hour < 16 else "us"
    return {
        "side": side,
        "btc_context": btc_context,
        "btc_alignment": btc_alignment,
        "utc_session": session,
        "breakout_body_atr": float(breakout.get("body_atr") or 0.0),
        "body_outside_fraction": float(breakout.get("body_outside_fraction") or 0.0),
        "breakout_age_hours": (event_time - breakout_close_time) / replay.HOUR_MS,
        "entry_extension_atr": (
            (entry - breakout_close) * direction / atr if atr > 0 else None
        ),
        "level_extension_atr": (
            (entry - breakout_level) * direction / atr if atr > 0 else None
        ),
        "acceptance_progress_atr": acceptance_progress,
        "breakout_volume_ratio20": ratio_to_prior_median(
            bars["1h"], breakout_close_time
        ),
        "acceptance_volume_ratio20": ratio_to_prior_median(
            bars["15m"], acceptance_last_time
        ),
        "quote_volume_24h_usdt_proxy": quote_volume_24h(bars["1h"], event_time),
        "atr_pct": atr / entry * 100.0 if min(atr, entry) > 0 else None,
        "risk_pct": float(economics.get("risk_pct") or 0.0),
        "tp1_r": float(plan.get("rr1") or 0.0),
        "tp2_r": float(plan.get("rr2") or 0.0),
    }


def fixed_bin(value: Any, edges: list[float], labels: list[str]) -> str:
    if value is None or not math.isfinite(float(value)):
        return "missing"
    return str(pd.cut([float(value)], bins=edges, labels=labels, right=False)[0])


def split_name(event_time: int) -> str | None:
    if replay.iso_ms("2026-05-04T00:00:00Z") <= event_time < replay.iso_ms(
        "2026-06-01T00:00:00Z"
    ):
        return "train"
    if replay.iso_ms("2026-06-01T00:00:00Z") <= event_time < replay.iso_ms(
        "2026-07-01T00:00:00Z"
    ):
        return "validation"
    if replay.iso_ms("2026-07-01T00:00:00Z") <= event_time < replay.iso_ms(
        "2026-07-25T00:00:00Z"
    ):
        return "audit"
    return None


def metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {
            "n": 0,
            "gross_expectancy_usdt": None,
            "net_expectancy_usdt": None,
            "profit_factor": None,
        }
    gross = [float(row["gross_usdt"]) for row in rows]
    net = [float(row["net_usdt"]) for row in rows]
    wins = [value for value in net if value > 0]
    losses = [value for value in net if value < 0]
    return {
        "n": len(rows),
        "wins": len(wins),
        "losses": len(losses),
        "gross_usdt": float(sum(gross)),
        "net_usdt": float(sum(net)),
        "gross_expectancy_usdt": float(np.mean(gross)),
        "net_expectancy_usdt": float(np.mean(net)),
        "profit_factor": float(sum(wins) / abs(sum(losses))) if losses else None,
        "median_mfe_r": float(np.median([row["mfe_r"] for row in rows])),
        "median_mae_r": float(np.median([row["mae_r"] for row in rows])),
        "mfe_ge_1r_rate": float(np.mean([float(row["mfe_r"]) >= 1.0 for row in rows])),
        "initial_stop_rate": float(
            np.mean([row["exit_reason"] == "initial_stop" for row in rows])
        ),
    }


def split_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        split: metrics([row for row in rows if row["split"] == split])
        for split in ("train", "validation", "audit")
    }


def candidate_verdict(result: dict[str, Any]) -> str:
    for split in ("validation", "audit"):
        current = result[split]
        if int(current["n"]) < 30:
            return "INSUFFICIENT_CAPACITY"
        if min(
            float(current["gross_expectancy_usdt"]),
            float(current["net_expectancy_usdt"]),
        ) <= 0:
            return "FAIL_NO_STABLE_POSITIVE_EDGE"
    return "EXPLORATORY_STABLE_POSITIVE_CANDIDATE"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--settings", type=Path, required=True)
    parser.add_argument("--universe", type=Path, required=True)
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument(
        "--kline-root", type=Path, default=Path("data_lake/parquet/binance_um/klines")
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rows-output", type=Path, required=True)
    args = parser.parse_args()

    registry = read_json(args.registry)
    universe = read_json(args.universe)
    symbols = sorted(set(universe.get("selected_symbols") or []))
    continuation_config = replay.breakout_config(registry, CONTINUATION_VERSION)
    failure_config = replay.breakout_config(registry, FAILURE_VERSION)
    continuation = BreakoutAcceptanceContinuationEngineV1(continuation_config)
    failure = BreakoutFailureRangeReversalEngineV1(failure_config)
    entry_start = replay.iso_ms("2026-05-04T00:00:00Z")
    entry_end = replay.iso_ms("2026-07-25T00:00:00Z")
    outcome_end = replay.iso_ms("2026-08-02T12:00:00Z")
    history_starts = {
        "5m": entry_start - 2 * replay.DAY_MS,
        "15m": entry_start - 7 * replay.DAY_MS,
        "1h": entry_start - 30 * replay.DAY_MS,
        "4h": entry_start - 45 * replay.DAY_MS,
    }
    btc_4h = replay.load_bars(
        args.kline_root, "BTCUSDT", "4h", history_starts["4h"], outcome_end
    )

    plan_map: dict[str, tuple[dict[str, Any], dict[str, pd.DataFrame]]] = {}
    for symbol in symbols:
        bars = {
            timeframe: replay.load_bars(
                args.kline_root,
                symbol,
                timeframe,
                history_starts[timeframe],
                outcome_end,
            )
            for timeframe in ("5m", "15m", "1h", "4h")
        }
        if any(frame.empty for frame in bars.values()):
            continue
        plans, _ = replay.generate_symbol_plans(
            symbol, bars, continuation, failure, entry_start, entry_end
        )
        for plan in plans:
            if plan["strategy_version"] != CONTINUATION_VERSION:
                continue
            plan["btc_context"] = replay.btc_context(
                btc_4h, int(plan["event_time_ms"]), continuation_config
            )
            plan_map[str(plan["plan_id"])] = (plan, bars)

    events = [
        row
        for row in load_events(args.events)
        if row.get("scenario") == "reference_fill"
        and row.get("strategy_version") == CONTINUATION_VERSION
        and row.get("status") == "closed"
    ]
    diagnostic_rows = []
    for event in events:
        matched = plan_map.get(str(event["plan_id"]))
        if matched is None:
            continue
        plan, bars = matched
        features = plan_features(plan, bars)
        row = {**event, **features, "split": split_name(int(event["entry_time"]))}
        row["breakout_body_bin"] = fixed_bin(
            row["breakout_body_atr"], [0.0, 1.0, 1.5, math.inf], ["0.7-1.0", "1.0-1.5", "1.5+"]
        )
        row["outside_bin"] = fixed_bin(
            row["body_outside_fraction"], [0.0, 0.75, 0.9, math.inf], ["0.60-0.75", "0.75-0.90", "0.90+"]
        )
        row["entry_extension_bin"] = fixed_bin(
            row["entry_extension_atr"], [-math.inf, 0.0, 0.5, 1.0, math.inf], ["pullback", "0-0.5", "0.5-1.0", "1.0+"]
        )
        row["breakout_volume_bin"] = fixed_bin(
            row["breakout_volume_ratio20"], [0.0, 1.0, 1.5, 2.0, math.inf], ["<1.0", "1.0-1.5", "1.5-2.0", "2.0+"]
        )
        row["acceptance_volume_bin"] = fixed_bin(
            row["acceptance_volume_ratio20"], [0.0, 0.75, 1.0, 1.5, math.inf], ["<0.75", "0.75-1.0", "1.0-1.5", "1.5+"]
        )
        row["risk_bin"] = fixed_bin(
            row["risk_pct"], [0.0, 1.0, 2.0, 3.5, math.inf], ["<1", "1-2", "2-3.5", "3.5+"]
        )
        row["liquidity_bin"] = fixed_bin(
            row["quote_volume_24h_usdt_proxy"], [0.0, 10e6, 50e6, 200e6, math.inf], ["<10m", "10-50m", "50-200m", "200m+"]
        )
        diagnostic_rows.append(row)

    axes = [
        "side",
        "btc_alignment",
        "utc_session",
        "breakout_body_bin",
        "outside_bin",
        "entry_extension_bin",
        "breakout_volume_bin",
        "acceptance_volume_bin",
        "risk_bin",
        "liquidity_bin",
    ]
    axis_results = {}
    for axis in axes:
        axis_results[axis] = {
            str(value): split_metrics(
                [row for row in diagnostic_rows if str(row.get(axis)) == str(value)]
            )
            for value in sorted({str(row.get(axis)) for row in diagnostic_rows})
        }

    mechanisms: dict[str, Callable[[dict[str, Any]], bool]] = {
        "compact_high_participation": lambda row: float(row.get("entry_extension_atr") or 0.0) <= 0.5
        and float(row.get("breakout_volume_ratio20") or 0.0) >= 1.5,
        "strong_compact_breakout": lambda row: float(row.get("breakout_body_atr") or 0.0) >= 1.0
        and float(row.get("body_outside_fraction") or 0.0) >= 0.75
        and float(row.get("entry_extension_atr") or 0.0) <= 0.5,
        "liquid_compact_breakout": lambda row: float(row.get("quote_volume_24h_usdt_proxy") or 0.0) >= 50e6
        and float(row.get("entry_extension_atr") or 0.0) <= 0.5,
        "low_risk_strong_breakout": lambda row: float(row.get("risk_pct") or 0.0) <= 2.0
        and float(row.get("breakout_body_atr") or 0.0) >= 1.0,
        "btc_aligned": lambda row: row.get("btc_alignment") == "aligned",
    }
    mechanism_results = {}
    for name, predicate in mechanisms.items():
        result = split_metrics([row for row in diagnostic_rows if predicate(row)])
        mechanism_results[name] = {"splits": result, "verdict": candidate_verdict(result)}

    overall = split_metrics(diagnostic_rows)
    report = {
        "schema_version": SCHEMA_VERSION,
        "stamp": STAMP,
        "lineage": {
            "registry_sha256": replay.sha256_file(args.registry) if hasattr(replay, "sha256_file") else hashlib.sha256(args.registry.read_bytes()).hexdigest(),
            "settings_sha256": hashlib.sha256(args.settings.read_bytes()).hexdigest(),
            "universe_sha256": hashlib.sha256(args.universe.read_bytes()).hexdigest(),
            "events_sha256": hashlib.sha256(args.events.read_bytes()).hexdigest(),
        },
        "contract": {
            "splits": {
                "train": "[2026-05-04,2026-06-01)",
                "validation": "[2026-06-01,2026-07-01)",
                "audit": "[2026-07-01,2026-07-25)",
            },
            "candidate_pass": "validation and audit each n>=30 and gross/net expectancy >0",
            "feature_policy": "fixed economic/market-structure bins; no outcome-trained threshold search",
        },
        "capacity": {
            "event_count": len(events),
            "matched_plan_count": len(diagnostic_rows),
            "missing_plan_count": len(events) - len(diagnostic_rows),
        },
        "overall": overall,
        "axes": axis_results,
        "mechanisms": mechanism_results,
        "verdict": (
            "EXPLORATORY_CANDIDATE_FOUND"
            if any(item["verdict"] == "EXPLORATORY_STABLE_POSITIVE_CANDIDATE" for item in mechanism_results.values())
            else "NO_STABLE_POSITIVE_ENTRY_MECHANISM_FOUND"
        ),
        "limitations": [
            "Current frozen universe membership is survivorship-biased.",
            "Historical spread, depth and Demo/public basis remain unavailable.",
            "Mechanism checks are retrospective diagnostics, not promotion tests.",
            "A positive diagnostic would require a new frozen prospective contract and replay.",
        ],
    }
    report["report_payload_sha256"] = canonical_sha256(report)
    replay.atomic_write(args.output, json.dumps(report, indent=2, sort_keys=True))
    replay.atomic_write(
        args.rows_output,
        "".join(
            json.dumps(row, separators=(",", ":"), sort_keys=True) + "\n"
            for row in diagnostic_rows
        ),
    )
    print(json.dumps({"capacity": report["capacity"], "overall": overall, "mechanisms": mechanism_results, "verdict": report["verdict"]}, indent=2))


if __name__ == "__main__":
    main()
