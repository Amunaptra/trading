from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np

from research_lab.scripts.replay_current_breakout_engines_v1 import (
    DAY_MS,
    FAILURE_VERSION,
    HOUR_MS,
    STAMP,
    atomic_write,
    bootstrap_ci_by_day,
    breakout_config,
    find_breakout_events,
    first_rows_after,
    iso_ms,
    load_bars,
    load_funding,
    metrics,
    read_json_with_hash,
    recent_rows,
    simulate_exit,
    true_range_atr,
)
from strategy_layer.breakout_price_action_v1 import (
    FAILURE_NAME,
    _geometry_plan,
    execution_stop_geometry,
    structure_bias,
)


SCHEMA_VERSION = "breakout_failure_range_reversal_v2_diagnostic_v1"
V2_VERSION = "breakout_failure_range_reversal_v2_diagnostic"


def failure_trigger(
    breakout: dict[str, Any],
    confirmations: list[dict[str, Any]],
) -> dict[str, Any] | None:
    level = float(breakout["level"])
    if breakout["side"] == "long":
        return next(
            (
                row
                for row in confirmations
                if float(row["close"]) < level
                and float(row["close"]) < float(row["open"])
            ),
            None,
        )
    return next(
        (
            row
            for row in confirmations
            if float(row["close"]) > level
            and float(row["close"]) > float(row["open"])
        ),
        None,
    )


def authority_relation(authority_side: str | None, breakout_side: str) -> str:
    reversal_side = "short" if breakout_side == "long" else "long"
    if authority_side == breakout_side:
        return "breakout_aligned"
    if authority_side == reversal_side:
        return "opposite_only"
    return "neutral"


def split_name(entry_ms: int) -> str | None:
    if iso_ms("2026-05-04T00:00:00Z") <= entry_ms < iso_ms("2026-06-01T00:00:00Z"):
        return "train"
    if iso_ms("2026-06-01T00:00:00Z") <= entry_ms < iso_ms("2026-07-01T00:00:00Z"):
        return "validation"
    if iso_ms("2026-07-01T00:00:00Z") <= entry_ms < iso_ms("2026-07-25T00:00:00Z"):
        return "audit"
    return None


def cohort_match(name: str, relation: str) -> bool:
    if name == "core_all":
        return True
    if name == "not_breakout_aligned":
        return relation != "breakout_aligned"
    if name == "opposite_only":
        return relation == "opposite_only"
    raise ValueError(name)


def build_failure_plan(
    symbol: str,
    breakout: dict[str, Any],
    confirmations: list[dict[str, Any]],
    bars_5m: list[dict[str, Any]],
    bars_4h: list[dict[str, Any]],
    config: Any,
) -> tuple[dict[str, Any] | None, str, str | None]:
    trigger = failure_trigger(breakout, confirmations)
    if trigger is None:
        return None, "failure_not_confirmed", None
    breakout_side = str(breakout["side"])
    side = "short" if breakout_side == "long" else "long"
    decision_time = int(trigger["close_time"])
    authority_rows = [
        row for row in bars_4h if int(row["close_time"]) <= int(breakout["close_time"])
    ]
    authority_side, authority_evidence = structure_bias(authority_rows, config)
    relation = authority_relation(authority_side, breakout_side)
    path = [
        breakout,
        *[row for row in confirmations if int(row["close_time"]) <= decision_time],
    ]
    if side == "short":
        extreme = max(float(row["high"]) for row in path)
        thesis_stop = extreme + config.failure_stop_buffer_atr * float(breakout["atr"])
        tp1, tp2 = float(breakout["range_midpoint"]), float(breakout["range_low"])
    else:
        extreme = min(float(row["low"]) for row in path)
        thesis_stop = extreme - config.failure_stop_buffer_atr * float(breakout["atr"])
        tp1, tp2 = float(breakout["range_midpoint"]), float(breakout["range_high"])
    entry = float(trigger["close"])
    stop, stop_evidence = execution_stop_geometry(
        bars_5m, decision_time, side, entry, thesis_stop, config
    )
    if stop is None:
        return None, str(stop_evidence.get("reason") or "execution_stop_invalid"), relation
    evidence = {
        "breakout": breakout,
        "failure_window": confirmations,
        "authority_side": authority_side,
        "authority_relation": relation,
        "structure": authority_evidence,
        "execution_stop": stop_evidence,
    }
    plan, error = _geometry_plan(
        strategy=FAILURE_NAME,
        version=V2_VERSION,
        symbol=symbol,
        side=side,
        breakout=breakout,
        decision_time_ms=decision_time,
        entry=entry,
        stop=stop,
        tp1=tp1,
        tp2=tp2,
        entry_style="failed_breakout_reversal_bounded_ioc",
        setup_geometry={
            "breakout_level": breakout["level"],
            "range_high": breakout["range_high"],
            "range_low": breakout["range_low"],
            "breakout_side": breakout_side,
            "reversal_side": side,
            "failure_close_time": decision_time,
            "failure_extreme": extreme,
            "decision_reference_entry": entry,
            "thesis_stop": thesis_stop,
            "execution_stop": stop,
        },
        evidence=evidence,
        config=config,
    )
    if plan is None:
        return None, str(error or "plan_invalid"), relation
    row = plan.to_dict()
    row["authority_relation"] = relation
    row["source_engine_control"] = FAILURE_VERSION
    return row, "plan_ready", relation


def cohort_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    result = metrics(rows)
    closed = [row for row in rows if row.get("status") == "closed"]
    result["gross_expectancy_usdt"] = (
        float(np.mean([row["gross_usdt"] for row in closed])) if closed else None
    )
    return result


def passes_later_splits(by_split: dict[str, dict[str, Any]]) -> bool:
    for name in ("validation", "audit"):
        row = by_split[name]
        if int(row.get("closed") or 0) < 30:
            return False
        if float(row.get("gross_expectancy_usdt") or 0.0) <= 0:
            return False
        if float(row.get("expectancy_usdt") or 0.0) <= 0:
            return False
        if float(row.get("profit_factor") or 0.0) < 1.10:
            return False
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--entry-start", default="2026-05-04T00:00:00Z")
    parser.add_argument("--entry-end", default="2026-07-25T00:00:00Z")
    parser.add_argument("--outcome-end", default="2026-08-02T12:00:00Z")
    parser.add_argument("--registry", type=Path, default=Path("research_lab/reports/current_breakout_exact_replay_v1_20260802_registry.json"))
    parser.add_argument("--settings", type=Path, default=Path("research_lab/reports/current_breakout_exact_replay_v1_20260802_settings.json"))
    parser.add_argument("--universe", type=Path, default=Path("research_lab/reports/current_breakout_exact_replay_v1_20260802_universe.json"))
    parser.add_argument("--kline-root", type=Path, default=Path("data_lake/parquet/binance_um/klines"))
    parser.add_argument("--funding-root", type=Path, default=Path("data_lake/parquet/binance_um/funding"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--events-output", type=Path, required=True)
    args = parser.parse_args()

    start, end, outcome_end = map(iso_ms, (args.entry_start, args.entry_end, args.outcome_end))
    registry, registry_hash = read_json_with_hash(args.registry)
    settings, settings_hash = read_json_with_hash(args.settings)
    universe, universe_hash = read_json_with_hash(args.universe)
    config = breakout_config(registry, FAILURE_VERSION)
    symbols = sorted(set(universe.get("selected_symbols") or []))
    counters: dict[str, int] = {}
    plans: dict[str, dict[str, Any]] = {}
    symbol_data: dict[str, tuple[Any, Any]] = {}
    history = {"5m": start - 2 * DAY_MS, "15m": start - 7 * DAY_MS, "1h": start - 30 * DAY_MS, "4h": start - 45 * DAY_MS}
    for symbol in symbols:
        bars = {tf: load_bars(args.kline_root, symbol, tf, history[tf], outcome_end) for tf in ("5m", "15m", "1h", "4h")}
        if any(frame.empty for frame in bars.values()):
            counters["symbol_input_missing"] = counters.get("symbol_input_missing", 0) + 1
            continue
        bars["1h"]["atr14"] = true_range_atr(bars["1h"], 14)
        funding = load_funding(args.funding_root, symbol, start, outcome_end)
        symbol_data[symbol] = (bars, funding)
        events = find_breakout_events(bars["1h"], config, start, end)
        counters["breakout_events"] = counters.get("breakout_events", 0) + len(events)
        for event in events:
            confirmation_frame = first_rows_after(bars["15m"], int(event["close_time"]), 2)
            if len(confirmation_frame) < 2:
                counters["confirmation_path_incomplete"] = counters.get("confirmation_path_incomplete", 0) + 1
                continue
            confirmations = confirmation_frame.to_dict("records")
            decision = int(confirmations[-1]["close_time"])
            plan, reason, relation = build_failure_plan(
                symbol,
                event,
                confirmations,
                recent_rows(bars["5m"], decision),
                recent_rows(bars["4h"], int(event["close_time"])),
                config,
            )
            counters[f"result:{reason}"] = counters.get(f"result:{reason}", 0) + 1
            if relation:
                counters[f"authority_relation:{relation}"] = counters.get(f"authority_relation:{relation}", 0) + 1
            if plan:
                plans[str(plan["plan_id"])] = plan

    rows: list[dict[str, Any]] = []
    for plan in sorted(plans.values(), key=lambda x: (int(x["event_time_ms"]), x["symbol"])):
        bars, funding = symbol_data[str(plan["symbol"])]
        outcome = simulate_exit(plan, bars["5m"], bars["1h"], funding, settings, 0.0, outcome_end)
        rows.append({
            "schema_version": "breakout_failure_range_reversal_v2_event_v1",
            "stamp": STAMP,
            "strategy_version": V2_VERSION,
            "symbol": plan["symbol"],
            "plan_id": plan["plan_id"],
            "authority_relation": plan["authority_relation"],
            "split": split_name(int(plan["event_time_ms"])),
            **outcome,
        })

    cohorts: dict[str, Any] = {}
    for cohort in ("core_all", "not_breakout_aligned", "opposite_only"):
        selected = [row for row in rows if cohort_match(cohort, row["authority_relation"])]
        by_split = {name: cohort_metrics([row for row in selected if row["split"] == name]) for name in ("train", "validation", "audit")}
        later = [row for row in selected if row["split"] in {"validation", "audit"}]
        combined = cohort_metrics(later)
        combined["bootstrap_ci_expectancy_usdt"] = bootstrap_ci_by_day(
            [(int(row["entry_time"]), float(row["net_usdt"])) for row in later if row.get("status") == "closed"]
        )
        ci_low = combined["bootstrap_ci_expectancy_usdt"].get("low_95")
        cohorts[cohort] = {
            "by_split": by_split,
            "validation_audit_combined": combined,
            "passes_split_economics": passes_later_splits(by_split),
            "passes_combined_ci": ci_low is not None and float(ci_low) > 0,
        }
    passing = [name for name, row in cohorts.items() if row["passes_split_economics"] and row["passes_combined_ci"]]
    report = {
        "schema_version": SCHEMA_VERSION,
        "stamp": STAMP,
        "contract": {
            "hypothesis_spec": "docs/arch/hypotheses/breakout_failure_range_reversal_v2/HypothesisSpecV1.yaml",
            "registry_sha256": registry_hash,
            "settings_sha256": settings_hash,
            "universe_sha256": universe_hash,
            "entry_start": args.entry_start,
            "entry_end": args.entry_end,
            "outcome_end": args.outcome_end,
        },
        "capacity": {"symbols": len(symbol_data), "unique_plans": len(plans), "counters": counters},
        "cohorts": cohorts,
        "passing_cohorts": passing,
        "verdict": "V2_MECHANISM_SURVIVES_DIAGNOSTIC" if passing else "V2_MECHANISM_NOT_SUPPORTED",
    }
    atomic_write(args.output, json.dumps(report, indent=2, sort_keys=True) + "\n")
    atomic_write(args.events_output, "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows))
    print(json.dumps({"verdict": report["verdict"], "plans": len(plans), "passing": passing}, sort_keys=True))


if __name__ == "__main__":
    main()

