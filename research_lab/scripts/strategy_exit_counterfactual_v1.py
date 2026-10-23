#!/usr/bin/env python3
"""Read-only, point-in-time replay of strategy exit alternatives.

This module never imports or calls an exchange client. The first partial 5m bar
after an entry is skipped because its pre-fill price path is unknowable from
OHLC data. Stops win same-bar stop/target collisions, and stop changes computed
from a closed bar apply no earlier than the next bar.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable


STAMP = "NOT_PROMOTION_ELIGIBLE"
MODE = "READ_ONLY_NO_EXCHANGE_WRITE"
COHORT_START = datetime(2026, 7, 30, 21, 0, tzinfo=timezone.utc)
SUPPORTED_ENGINES = {
    "sweep_reclaim_fvg_1h",
    "breakout_acceptance_continuation_1h",
    "breakout_failure_range_reversal_1h",
    "regime_transition_impulse_15m",
}


def dec(value: Any, default: str = "0") -> Decimal:
    try:
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def iso(value: Any) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                rows.append(row)
    return rows


@dataclass(frozen=True)
class Bar:
    open_time: int
    close_time: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal


@dataclass(frozen=True)
class ReplaySpec:
    name: str
    use_trail: bool = True
    tp_fraction: Decimal = Decimal("0")
    full_tp: bool = False
    tight_trail: bool = False


def pnl_per_unit(side: str, entry: Decimal, price: Decimal) -> Decimal:
    return price - entry if side == "long" else entry - price


def hit_stop(side: str, stop: Decimal, bar: Bar) -> bool:
    return stop > 0 and (bar.low <= stop if side == "long" else bar.high >= stop)


def hit_target(side: str, target: Decimal, bar: Bar) -> bool:
    return target > 0 and (bar.high >= target if side == "long" else bar.low <= target)


def better_stop(side: str, candidate: Decimal, current: Decimal) -> bool:
    return candidate > current if side == "long" else candidate < current


def favorable_peak(side: str, old: Decimal, bar: Bar) -> Decimal:
    return max(old, bar.high) if side == "long" else min(old, bar.low)


def true_range_mean(closed_1h: list[Bar], asof_ms: int, period: int) -> Decimal:
    rows = [bar for bar in closed_1h if bar.close_time <= asof_ms]
    rows = rows[-(period + 1) :]
    values: list[Decimal] = []
    for index, bar in enumerate(rows):
        value = bar.high - bar.low
        if index > 0:
            previous_close = rows[index - 1].close
            value = max(value, abs(bar.high - previous_close), abs(bar.low - previous_close))
        values.append(value)
    return sum(values[-period:], Decimal("0")) / Decimal(period) if len(values) >= period else Decimal("0")


def economic_floor_r(entry: Decimal, qty: Decimal, risk: Decimal, cost_pct: Decimal) -> Decimal:
    if min(entry, qty, risk) <= 0:
        return Decimal("0")
    cost_usdt = entry * qty * abs(cost_pct) / Decimal("100")
    return (cost_usdt + Decimal("0.10") + Decimal("0.25")) / (risk * qty)


def policy_for(plan: dict[str, Any], tight: bool) -> dict[str, Any]:
    source = plan.get("exit_policy") if isinstance(plan.get("exit_policy"), dict) else {}
    if not tight:
        return source
    impulse = str(plan.get("engine") or "") == "regime_transition_impulse_15m"
    if impulse:
        floors = [(Decimal("0.8"), Decimal("0.2")), (Decimal("1.2"), Decimal("0.6")), (Decimal("1.8"), Decimal("1.2")), (Decimal("2.5"), Decimal("1.9"))]
    else:
        floors = [(Decimal("1.0"), Decimal("0.25")), (Decimal("1.5"), Decimal("0.8")), (Decimal("2.0"), Decimal("1.4")), (Decimal("2.5"), Decimal("1.9")), (Decimal("3.0"), Decimal("2.4"))]
    return {
        **source,
        "floor_tiers": [{"min_mfe_r": str(trigger), "protected_r": str(lock)} for trigger, lock in floors],
        "mfe_giveback": {"starts_at_r": "2.5", "lock_ratio": "0.75"},
    }


def trail_candidate(
    *,
    side: str,
    entry: Decimal,
    qty: Decimal,
    initial_stop: Decimal,
    current_stop: Decimal,
    peak: Decimal,
    atr: Decimal,
    cost_pct: Decimal,
    policy: dict[str, Any],
    close: Decimal,
) -> Decimal:
    risk = abs(entry - initial_stop)
    if risk <= 0 or atr <= 0:
        return current_stop
    peak_r = pnl_per_unit(side, entry, peak) / risk
    if peak_r < dec(policy.get("activation_r"), "1"):
        return current_stop

    floor_r = Decimal("0")
    for tier in policy.get("floor_tiers") or []:
        if peak_r >= dec(tier.get("min_mfe_r")):
            floor_r = max(floor_r, dec(tier.get("protected_r")))
    floor_r = max(floor_r, economic_floor_r(entry, qty, risk, cost_pct))

    atr_cfg = policy.get("atr") if isinstance(policy.get("atr"), dict) else {}
    atr_price = peak - dec(atr_cfg.get("mult"), "1.65") * atr if side == "long" else peak + dec(atr_cfg.get("mult"), "1.65") * atr
    atr_r = pnl_per_unit(side, entry, atr_price) / risk
    giveback = policy.get("mfe_giveback") if isinstance(policy.get("mfe_giveback"), dict) else {}
    giveback_r = Decimal("0")
    if peak_r >= dec(giveback.get("starts_at_r"), "4"):
        giveback_r = peak_r * dec(giveback.get("lock_ratio"), "0.70")
    current_r = pnl_per_unit(side, entry, current_stop) / risk
    candidate_r = max(current_r, floor_r, atr_r, giveback_r)
    candidate = entry + risk * candidate_r if side == "long" else entry - risk * candidate_r
    min_step = risk * dec(policy.get("min_stop_step_r"), "0.10")
    improves = better_stop(side, candidate, current_stop) and abs(candidate - current_stop) >= min_step
    reachable = candidate < close if side == "long" else candidate > close
    return candidate if improves and reachable else current_stop


def replay(
    *,
    trade: dict[str, Any],
    plan: dict[str, Any],
    bars_5m: list[Bar],
    bars_1h: list[Bar],
    spec: ReplaySpec,
    horizon_hours: int,
) -> dict[str, Any]:
    side = str(trade.get("side") or plan.get("side") or "").lower()
    entry = dec(trade.get("entry_price") or plan.get("entry"))
    qty = abs(dec(trade.get("qty")))
    stop = dec(plan.get("initial_stop") or plan.get("stop"))
    tp1 = dec(plan.get("tp1"))
    opened = iso(trade.get("opened_at"))
    start_ms = int(math.ceil(opened.timestamp() / 300) * 300_000)
    horizon_ms = int((opened + timedelta(hours=horizon_hours)).timestamp() * 1000)
    path = [bar for bar in bars_5m if bar.open_time >= start_ms and bar.close_time <= horizon_ms]
    first_close_ms = start_ms + 299_999
    expected = max(0, ((horizon_ms - first_close_ms) // 300_000) + 1)
    if len(path) < expected:
        return {"excluded": True, "reason": "incomplete_5m_horizon", "bar_count": len(path), "expected_bar_count": expected}
    if any(path[index].open_time - path[index - 1].open_time != 300_000 for index in range(1, len(path))):
        return {"excluded": True, "reason": "5m_gap"}
    if side not in {"long", "short"} or min(entry, qty, stop, tp1) <= 0 or abs(entry - stop) <= 0:
        return {"excluded": True, "reason": "invalid_trade_or_plan"}

    policy = policy_for(plan, spec.tight_trail)
    atr_cfg = policy.get("atr") if isinstance(policy.get("atr"), dict) else {}
    atr_period = int(atr_cfg.get("period") or 14)
    cost_pct = abs(dec(plan.get("estimated_cost_pct"), "0.26"))
    peak = entry
    current_stop = stop
    remaining = Decimal("1")
    gross = Decimal("0")
    tp_hit = False
    exit_reason = "horizon_mark"
    exit_price = path[-1].close

    for bar in path:
        # Conservative OHLC convention: an adverse stop wins an ambiguous bar.
        if hit_stop(side, current_stop, bar):
            gross += pnl_per_unit(side, entry, current_stop) * qty * remaining
            exit_price = current_stop
            exit_reason = "stop"
            remaining = Decimal("0")
            break

        if not tp_hit and (spec.full_tp or spec.tp_fraction > 0) and hit_target(side, tp1, bar):
            fraction = remaining if spec.full_tp else min(remaining, spec.tp_fraction)
            gross += pnl_per_unit(side, entry, tp1) * qty * fraction
            remaining -= fraction
            tp_hit = True
            if remaining <= 0:
                exit_price = tp1
                exit_reason = "tp1_full"
                break

        peak = favorable_peak(side, peak, bar)
        if spec.use_trail:
            atr = true_range_mean(bars_1h, bar.close_time, atr_period)
            current_stop = trail_candidate(
                side=side,
                entry=entry,
                qty=qty * remaining,
                initial_stop=stop,
                current_stop=current_stop,
                peak=peak,
                atr=atr,
                cost_pct=cost_pct,
                policy=policy,
                close=bar.close,
            )

    if remaining > 0:
        gross += pnl_per_unit(side, entry, exit_price) * qty * remaining
    estimated_cost = entry * qty * cost_pct / Decimal("100")
    net = gross - estimated_cost - Decimal("0.10")
    risk_usdt = abs(entry - stop) * qty
    peak_gross = max(Decimal("0"), pnl_per_unit(side, entry, peak) * qty)
    return {
        "excluded": False,
        "model": spec.name,
        "gross_usdt": float(gross),
        "estimated_cost_usdt": float(estimated_cost),
        "funding_buffer_usdt": 0.10,
        "net_usdt": float(net),
        "realized_r": float(net / risk_usdt) if risk_usdt > 0 else None,
        "peak_gross_usdt": float(peak_gross),
        "giveback_usdt": float(max(Decimal("0"), peak_gross - gross)),
        "tp1_hit": tp_hit,
        "exit_reason": exit_reason,
        "exit_price": float(exit_price),
        "bars": len(path),
    }


def load_bars(root: Path, symbol: str, timeframe: str) -> list[Bar]:
    try:
        import pyarrow.parquet as pq
    except ImportError as exc:  # pragma: no cover - deployment dependency check
        raise SystemExit("pyarrow is required; use research_lab/.venv/bin/python3") from exc
    files = sorted(root.glob(f"symbol={symbol}/timeframe={timeframe}/year=*/month=*/data.parquet"))
    rows: list[Bar] = []
    for path in files:
        table = pq.ParquetFile(path).read(columns=["open_time", "close_time", "open", "high", "low", "close"])
        for row in table.to_pylist():
            rows.append(Bar(
                open_time=int(row["open_time"]), close_time=int(row["close_time"]),
                open=dec(row["open"]), high=dec(row["high"]), low=dec(row["low"]), close=dec(row["close"]),
            ))
    unique = {bar.open_time: bar for bar in rows}
    return sorted(unique.values(), key=lambda bar: bar.open_time)


def profit_factor(values: Iterable[float]) -> float | None:
    items = list(values)
    wins = sum(value for value in items if value > 0)
    losses = abs(sum(value for value in items if value < 0))
    return wins / losses if losses else None


def max_drawdown(values: Iterable[float]) -> float:
    equity = peak = 0.0
    drawdown = 0.0
    for value in values:
        equity += value
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    return drawdown


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    values = [float(row["net_usdt"]) for row in rows]
    return {
        "n": len(rows),
        "net_usdt": sum(values),
        "expectancy_usdt": statistics.mean(values) if values else None,
        "median_usdt": statistics.median(values) if values else None,
        "win_rate": sum(value > 0 for value in values) / len(values) if values else None,
        "profit_factor": profit_factor(values),
        "max_drawdown_usdt": max_drawdown(values),
        "giveback_usdt": sum(float(row["giveback_usdt"]) for row in rows),
        "tp1_hits": sum(bool(row["tp1_hit"]) for row in rows),
    }


def write_markdown(path: Path, report: dict[str, Any]) -> None:
    lines = [
        "# Strategy Exit Counterfactual V1",
        "",
        f"- Mode: `{MODE}`",
        f"- Promotion: `{STAMP}`",
        f"- Cohort: `{report['cohort']['start_utc']}`; fixed horizon `{report['cohort']['horizon_hours']}h`",
        f"- Included trades: `{report['cohort']['included_trades']}`; exclusions: `{report['cohort']['excluded_trades']}`",
        "",
        "| Model | n | Net USDT | Exp/trade | PF | Win rate | Giveback | Paired delta vs current |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, summary in report["models"].items():
        pf = "n/a" if summary["profit_factor"] is None else f"{summary['profit_factor']:.3f}"
        delta = summary.get("paired_delta_vs_current_usdt", 0.0)
        lines.append(f"| {name} | {summary['n']} | {summary['net_usdt']:.4f} | {summary['expectancy_usdt']:.4f} | {pf} | {summary['win_rate']:.1%} | {summary['giveback_usdt']:.4f} | {delta:+.4f} |")
    lines += ["", "## Interpretation Limits", "", "- OHLC replay skips the partial entry bar and uses stop-first ordering for same-bar collisions.", "- Costs use each sealed plan's conservative round-trip percentage plus a fixed 0.10 USDT funding buffer.", "- Results are research evidence only and cannot authorize V4 or capital changes.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def run(args: argparse.Namespace) -> dict[str, Any]:
    closed_path = Path(args.closed_trades)
    shadow_path = Path(args.shadow_report)
    parquet_root = Path(args.parquet_root)
    output_json = Path(args.output_json)
    output_md = Path(args.output_md)

    plans = {
        str(row.get("execution_identity")): row.get("plan_snapshot")
        for row in read_json(shadow_path).get("positions", [])
        if row.get("execution_identity") and isinstance(row.get("plan_snapshot"), dict)
    }
    trades = [
        row for row in read_jsonl(closed_path)
        if str(row.get("engine") or "") in SUPPORTED_ENGINES
        and row.get("opened_at") and iso(row["opened_at"]) >= COHORT_START
    ]
    trades.sort(key=lambda row: iso(row["opened_at"]))
    specs = [
        ReplaySpec("current_trail"),
        ReplaySpec("fixed_tp1_full", use_trail=False, full_tp=True),
        ReplaySpec("hybrid_tp1_25_tight_runner", tp_fraction=Decimal("0.25"), tight_trail=True),
        ReplaySpec("tight_trail_no_tp", tight_trail=True),
    ]
    cache: dict[tuple[str, str], list[Bar]] = {}
    rows: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    for trade in trades:
        identity = str(trade.get("execution_identity") or "")
        plan = plans.get(identity)
        if not plan:
            exclusions.append({"execution_identity": identity, "symbol": trade.get("symbol"), "reason": "missing_plan_snapshot"})
            continue
        symbol = str(trade.get("symbol") or "").upper()
        for timeframe in ("5m", "1h"):
            cache.setdefault((symbol, timeframe), load_bars(parquet_root, symbol, timeframe))
        model_rows: list[dict[str, Any]] = []
        for spec in specs:
            result = replay(trade=trade, plan=plan, bars_5m=cache[(symbol, "5m")], bars_1h=cache[(symbol, "1h")], spec=spec, horizon_hours=args.horizon_hours)
            if result.get("excluded"):
                exclusions.append({"execution_identity": identity, "symbol": symbol, "engine": trade.get("engine"), **result})
                model_rows = []
                break
            model_rows.append({
                "execution_identity": identity, "symbol": symbol, "engine": trade.get("engine"),
                "side": trade.get("side"), "opened_at": trade.get("opened_at"), **result,
            })
        rows.extend(model_rows)

    model_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        model_groups[row["model"]].append(row)
    models = {name: aggregate(model_groups.get(name, [])) for name in (spec.name for spec in specs)}
    baseline = models["current_trail"]["net_usdt"]
    for summary in models.values():
        summary["paired_delta_vs_current_usdt"] = summary["net_usdt"] - baseline

    by_engine: dict[str, dict[str, Any]] = {}
    for engine in sorted({str(row["engine"]) for row in rows}):
        by_engine[engine] = {
            spec.name: aggregate([row for row in rows if row["engine"] == engine and row["model"] == spec.name])
            for spec in specs
        }
    used_parquet = sorted({path for symbol, timeframe in cache for path in parquet_root.glob(f"symbol={symbol}/timeframe={timeframe}/year=*/month=*/data.parquet")})
    report = {
        "schema_version": "strategy_exit_counterfactual_v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": MODE,
        "promotion_status": STAMP,
        "cohort": {
            "start_utc": COHORT_START.isoformat(), "horizon_hours": args.horizon_hours,
            "source_trade_count": len(trades), "included_trades": len(model_groups.get("current_trail", [])),
            "excluded_trades": len({row.get("execution_identity") for row in exclusions}),
        },
        "replay_contract": {
            "entry_bar": "skip_partial_first_5m_bar", "same_bar_order": "stop_before_tp",
            "trail_update": "closed_bar_candidate_applies_next_bar", "horizon_exit": "last_5m_close",
            "cost": "plan_estimated_cost_pct_plus_0.10_usdt_funding_buffer",
        },
        "source_hashes": {
            "closed_trades": sha256(closed_path), "shadow_report": sha256(shadow_path),
            "evaluator": sha256(Path(__file__)),
            "parquet_manifest": {str(path.relative_to(parquet_root)): sha256(path) for path in used_parquet},
        },
        "models": models,
        "by_engine": by_engine,
        "exclusions": exclusions,
        "per_trade": rows,
    }
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    write_markdown(output_md, report)
    print(json.dumps({"output_json": str(output_json), "output_md": str(output_md), "cohort": report["cohort"], "models": models}, ensure_ascii=False))
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--closed-trades", required=True)
    parser.add_argument("--shadow-report", required=True)
    parser.add_argument("--parquet-root", required=True)
    parser.add_argument("--output-json", required=True)
    parser.add_argument("--output-md", required=True)
    parser.add_argument("--horizon-hours", type=int, default=12)
    return parser.parse_args()


if __name__ == "__main__":
    run(parse_args())
