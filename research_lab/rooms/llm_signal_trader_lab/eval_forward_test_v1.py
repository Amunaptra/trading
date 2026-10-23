#!/usr/bin/env python3
"""Forward-test evaluator for the post-2026-07-14 LLM policy cohort."""
from __future__ import annotations

import collections
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

START = datetime(2026, 7, 23, 10, 7, 9, tzinfo=timezone.utc)  # KILIT reset: cold-start rehydrate + compact funnel read-model
BASELINE_EXP_USDT = -0.164
MIN_N = 60
SOURCE = "LLM"
CLOSED = Path("/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades.jsonl")


def number(row: dict[str, Any], key: str) -> float | None:
    try:
        return float(row.get(key))
    except (TypeError, ValueError):
        return None


def net(row: dict[str, Any]) -> float | None:
    value = row.get("net_pnl_usdt")
    if value is None:
        value = row.get("realized_pnl_usdt")
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_time(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def trade_identity(row: dict[str, Any]) -> str:
    return str(row.get("execution_identity") or row.get("id") or "")


def load_cohort(
    path: Path = CLOSED,
    start: datetime = START,
    source: str = SOURCE,
) -> tuple[list[dict[str, Any]], int]:
    """Load canonical LLM closes and discard duplicate execution identities."""
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    duplicates = 0
    with path.open(encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except (TypeError, json.JSONDecodeError):
                continue
            if not isinstance(row, dict) or str(row.get("source_label")) != source:
                continue
            opened_at = parse_time(row.get("opened_at"))
            pnl = net(row)
            if not opened_at or opened_at < start or pnl is None:
                continue
            identity = trade_identity(row)
            if identity and identity in seen:
                duplicates += 1
                continue
            if identity:
                seen.add(identity)
            rows.append(row)
    return rows, duplicates


def trigger(row: dict[str, Any]) -> str:
    reason = row.get("reason")
    text = " ".join(map(str, reason or [])) if isinstance(reason, list) else str(reason or "")
    if "watch_reversal_break" in text:
        return "reversal_break"
    if "watch_candidate_trigger" in text:
        return "candidate_chase"
    if "watch_live_scan" in text:
        return "live_scan"
    return "other"


def profile_proof(row: dict[str, Any]) -> str:
    direct = row.get("profile_strength_proof")
    if direct:
        return str(direct)
    contract = row.get("llm_profile_strength_contract")
    if not isinstance(contract, dict):
        profile = row.get("risk_profile") if isinstance(row.get("risk_profile"), dict) else {}
        contract = profile.get("llm_profile_strength_contract")
    return str(contract.get("proof") if isinstance(contract, dict) else "unknown")


def spread_bps(row: dict[str, Any]) -> float | None:
    contract = row.get("llm_profile_strength_contract")
    if not isinstance(contract, dict):
        profile = row.get("risk_profile") if isinstance(row.get("risk_profile"), dict) else {}
        contract = profile.get("llm_profile_strength_contract")
    metrics = contract.get("metrics") if isinstance(contract, dict) else None
    try:
        return float(metrics.get("spread_bps")) if isinstance(metrics, dict) else None
    except (TypeError, ValueError):
        return None


def profile_contract(row: dict[str, Any]) -> dict[str, Any]:
    contract = row.get("llm_profile_strength_contract")
    if isinstance(contract, dict):
        return contract
    profile = row.get("risk_profile") if isinstance(row.get("risk_profile"), dict) else {}
    nested = profile.get("llm_profile_strength_contract")
    return nested if isinstance(nested, dict) else {}


def trend_relation(row: dict[str, Any]) -> str:
    contract = profile_contract(row)
    warnings = " ".join(map(str, contract.get("warnings") or [])).lower()
    favorable = " ".join(map(str, contract.get("favorable_evidence") or [])).lower()
    profile = row.get("risk_profile") if isinstance(row.get("risk_profile"), dict) else {}
    reasons = " ".join(map(str, profile.get("reasons") or [])).lower()
    if "trend_conflict" not in warnings and "trend_conflict" not in reasons:
        return "aligned_or_neutral"
    if "reversal_override" in favorable or "reversal_override" in reasons:
        return "counter_trend_reversal_override"
    return "counter_trend_no_override"


def giveback_bucket(row: dict[str, Any]) -> str:
    peak = number(row, "peak_r")
    realized = number(row, "realized_r")
    if peak is None or realized is None:
        return "unknown"
    if realized < 0 and peak >= 0.8:
        return "peak_0.8R_then_loss"
    if realized < 0 and peak >= 0.5:
        return "peak_0.5R_then_loss"
    if realized < 0:
        return "loss_without_0.5R"
    giveback = peak - realized
    if giveback >= 0.75:
        return "win_giveback_ge_0.75R"
    if giveback >= 0.25:
        return "win_giveback_0.25_to_0.75R"
    return "win_giveback_lt_0.25R"


def print_distribution(rows: list[dict[str, Any]], label: str, key_fn: Any) -> None:
    grouped: dict[str, list[float]] = collections.defaultdict(list)
    for row in rows:
        pnl = net(row)
        if pnl is not None:
            grouped[str(key_fn(row))].append(pnl)
    print(f"  -- {label}:")
    for key, values in sorted(grouped.items(), key=lambda item: sum(item[1]) / len(item[1])):
        wins = sum(1 for value in values if value > 0)
        print(
            f"       {key:16} n={len(values):3} exp={sum(values)/len(values):+6.3f} "
            f"net={sum(values):+7.2f} win={100*wins/len(values):3.0f}%"
        )


def main(path: Path = CLOSED, now: datetime | None = None) -> int:
    rows, duplicates = load_cohort(path)
    current = now or datetime.now(timezone.utc)
    days = (current - START).total_seconds() / 86400.0
    print(f"=== ILERI-TEST v3 (source={SOURCE}, start {START.date()}, {days:.1f} gun) ===")
    if duplicates:
        print(f"  duplicate execution identity atlandi: {duplicates}")
    if not rows:
        print("  kohort n=0 (henuz LLM kapanisi yok)")
        print(f"  KARAR: BEKLE (asgari n={MIN_N} gerek)")
        return 0

    pnl_values = [net(row) for row in rows]
    clean_pnl = [value for value in pnl_values if value is not None]
    total = sum(clean_pnl)
    expectancy = total / len(rows)
    wins = sum(1 for value in clean_pnl if value > 0)
    commission = sum(number(row, "commission_usdt") or 0 for row in rows)
    print(
        f"  n={len(rows)} net={total:+.2f} USDT exp={expectancy:+.3f}/islem "
        f"win={100*wins/len(rows):.0f}% komisyon={commission:+.2f}"
    )
    print(f"  baseline exp={BASELINE_EXP_USDT:+.3f} -> degisim={expectancy-BASELINE_EXP_USDT:+.3f}")

    print_distribution(rows, "TIMEFRAME", lambda row: row.get("timeframe"))
    print_distribution(rows, "SIDE", lambda row: row.get("side"))
    print_distribution(rows, "ENTRY_STYLE", lambda row: row.get("entry_style"))
    print_distribution(rows, "TRIGGER", trigger)
    print_distribution(rows, "PROFILE_PASS/FAIL", profile_proof)
    print_distribution(rows, "TREND_RELATION", trend_relation)
    print_distribution(rows, "MFE_GIVEBACK", giveback_bucket)
    print_distribution(rows, "STOP_SOURCE", lambda row: row.get("stop_source") or "not_stop")

    mfe = [value for row in rows if (value := number(row, "peak_r")) is not None]
    realized_r = [value for row in rows if (value := number(row, "realized_r")) is not None]
    slippage = [value for row in rows if (value := number(row, "slippage_pct")) is not None]
    spreads = [value for row in rows if (value := spread_bps(row)) is not None]
    mae = [value for row in rows if (value := number(row, "mae_r")) is not None]
    gave_back = sum(1 for row in rows if (number(row, "peak_r") or 0) >= 0.5 and (net(row) or 0) < 0)
    if mfe:
        print(f"  -- MFE(peak_r): ort={sum(mfe)/len(mfe):+.2f} | 0.5R+ gorup zarar kapayan: {gave_back}")
    if realized_r:
        print(f"  -- realized_R: ort={sum(realized_r)/len(realized_r):+.2f} min={min(realized_r):+.2f} max={max(realized_r):+.2f}")
    if slippage:
        print(f"  -- slippage%: ort={sum(slippage)/len(slippage):.3f} max={max(slippage):.3f}")
    if spreads:
        print(f"  -- entry spread bps: ort={sum(spreads)/len(spreads):.2f} max={max(spreads):.2f}")
    if mae:
        mae_complete = sum(1 for row in rows if row.get("mae_observation_complete") is True)
        print(
            f"  -- MAE(observed_r): kapsama={len(mae)}/{len(rows)} "
            f"tam={mae_complete}/{len(rows)} ort={sum(mae)/len(mae):+.2f} min={min(mae):+.2f}"
        )
    else:
        print("  VERI BOSLUGU: MAE henuz yeni excursion telemetrisiyle gozlenmedi.")
    funding_complete = [row for row in rows if row.get("funding_attribution_complete") is True]
    funding = [number(row, "funding_fee_usdt") or 0.0 for row in funding_complete]
    if funding_complete:
        print(
            f"  -- funding: kapsama={len(funding_complete)}/{len(rows)} "
            f"toplam={sum(funding):+.4f} USDT source=binance_income_history"
        )
    if len(funding_complete) < len(rows):
        print(f"  VERI BOSLUGU: funding attribution eksik={len(rows)-len(funding_complete)}/{len(rows)}")

    if len(rows) < MIN_N:
        print(f"  KARAR: YETERSIZ ORNEK (n={len(rows)}<{MIN_N}) - sure dolsa da karar verilmez")
    elif expectancy >= 0.0:
        print("  KARAR: PASS - edge makul, devam/olcekle")
    elif expectancy > -0.15:
        print("  KARAR: MARGINAL - iyilesme var fakat breakeven degil")
    else:
        print("  KARAR: FAIL - edge yok; tuning dur, devrimsel yeniden kurulum")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
