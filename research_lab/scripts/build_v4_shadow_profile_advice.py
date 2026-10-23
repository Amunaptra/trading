from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

ROOT = Path("/srv/ai-server/trading")
RUNTIME = ROOT / "execution_layer_v4/runtime"
SHADOW_POSITIONS = ROOT / "signal_layer/runtime/shadow_positions.json"
REPORTS = ROOT / "research_lab/reports"
OUT = REPORTS / "v4_shadow_profile_advice.json"
OUT_MD = REPORTS / "v4_shadow_profile_advice.md"
DASHBOARD_OUT = ROOT / "signal_layer/dashboard/reports/v4_shadow_profile_advice.json"
DASHBOARD_MD = ROOT / "signal_layer/dashboard/reports/v4_shadow_profile_advice.md"

WINDOWS = {
    "last_24h": timedelta(hours=24),
    "last_48h": timedelta(hours=48),
    "clean_period": None,
}

TELEMETRY_FIELDS = [
    "engine",
    "timeframe",
    "side",
    "entry_timing_label",
    "htf_1h_location_zone",
    "htf_1h_trade_alignment",
    "setup_entry_intent",
]

POSTMORTEM_STRESS_COST_USDT = 0.20
ALLOW_MIN_COUNT = 3
ALLOW_MIN_WINRATE_PCT = 55.0
ALLOW_MIN_AVG_NET_USDT = 0.50
ALLOW_MIN_PROFIT_FACTOR = 1.25
ALLOW_MAX_STOP_RATE_PCT = 60.0
RISK_REDUCE_MIN_WINRATE_PCT = 45.0


def utc_now_dt() -> datetime:
    return datetime.now(timezone.utc)


def utc_now() -> str:
    return utc_now_dt().isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for line in path.read_text(errors="ignore").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except Exception:
            continue
        if isinstance(item, dict):
            rows.append(item)
    return rows


def parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def dec(value: Any) -> float:
    try:
        return float(value)
    except Exception:
        return 0.0


def pct(part: float, whole: float) -> float:
    return round((part / whole) * 100.0, 3) if whole else 0.0


def pnl_metric_value(row: dict[str, Any]) -> float:
    for key in ("net_pnl_usdt", "realized_pct_est", "realized_pct_model", "realized_pct"):
        if row.get(key) not in (None, ""):
            return dec(row.get(key))
    if bool(row.get("is_win")):
        return abs(dec(row.get("max_favorable_pct"))) or 0.01
    if bool(row.get("is_loss")):
        value = abs(dec(row.get("max_adverse_pct"))) or abs(dec(row.get("locked_pct"))) or 0.01
        return -value
    return 0.0


def norm(value: Any) -> str:
    if value is None or value == "":
        return "-"
    return str(value)


def is_shadow_mirror_obj(obj: Any) -> bool:
    if not isinstance(obj, dict):
        return False
    if norm(obj.get("source_label")).lower() == "shadow":
        return True
    text = json.dumps(obj, ensure_ascii=False).lower()
    return any(
        marker in text
        for marker in (
            "shadow_v4_mirror_plan_v1",
            "shadow_v4_mirror_queue",
            "shadow_opened_event",
            "v4_mirror_source",
        )
    )


def intent_indexes(intents: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    by_exec: dict[str, dict[str, Any]] = {}
    by_plan: dict[str, dict[str, Any]] = {}
    for row in intents:
        exec_id = str(row.get("execution_identity") or "")
        if exec_id:
            by_exec[exec_id] = row
        for key in (row.get("plan_hash"), str(row.get("source_plan_hash") or "").replace("sha256:", "")):
            if key:
                by_plan[str(key)] = row
    return by_exec, by_plan


def intent_for(row: dict[str, Any], by_exec: dict[str, dict[str, Any]], by_plan: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return by_exec.get(str(row.get("execution_identity") or "")) or by_plan.get(str(row.get("plan_hash") or "")) or {}


def classify_source(row: dict[str, Any], intent: dict[str, Any] | None) -> str:
    if is_shadow_mirror_obj(row) or is_shadow_mirror_obj(intent or {}):
        return "shadow_mirror"
    return "non_mirror_signal_layer"


def get_field(row: dict[str, Any], intent: dict[str, Any], key: str) -> Any:
    if row.get(key) not in (None, ""):
        return row.get(key)
    if intent.get(key) not in (None, ""):
        return intent.get(key)
    source_intent = row.get("source_intent") if isinstance(row.get("source_intent"), dict) else {}
    if source_intent.get(key) not in (None, ""):
        return source_intent.get(key)
    return None


def group_key(row: dict[str, Any], intent: dict[str, Any], include_entry_type: bool) -> str:
    parts = [
        norm(get_field(row, intent, "engine")),
        norm(get_field(row, intent, "timeframe")),
        norm(get_field(row, intent, "side")),
    ]
    if include_entry_type:
        parts.append(norm(get_field(row, intent, "entry_type")))
    return "|".join(parts)


def telemetry_key(row: dict[str, Any], intent: dict[str, Any]) -> str:
    return "|".join(norm(get_field(row, intent, key)) for key in TELEMETRY_FIELDS)


def telemetry_parts(row: dict[str, Any], intent: dict[str, Any]) -> dict[str, str]:
    return {key: norm(get_field(row, intent, key)) for key in TELEMETRY_FIELDS}


def summarize(items: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, Any]:
    pnls = [pnl_metric_value(row) for row, _ in items]
    net = sum(pnls)
    win_values = [value for value in pnls if value > 0]
    loss_values = [value for value in pnls if value < 0]
    wins = len(win_values)
    losses = len(loss_values)
    flats = len([value for value in pnls if value == 0])
    outcomes = Counter(str(row.get("outcome") or "-") for row, _ in items)
    entry_types = Counter(norm(get_field(row, intent, "entry_type")) for row, intent in items)
    count = len(items)
    gross_win = sum(win_values)
    gross_loss = abs(sum(loss_values))
    avg_win = gross_win / wins if wins else 0.0
    avg_loss = gross_loss / losses if losses else 0.0
    stop_count = sum(outcomes.get(name, 0) for name in ("stop", "profit_lock_loss", "protective_market_close"))
    tp_count = sum(outcomes.get(name, 0) for name in ("tp2", "profit_lock", "tp1", "be_stop"))
    stressed_net = net - (count * POSTMORTEM_STRESS_COST_USDT)
    return {
        "count": count,
        "pnl_metric": "net_pnl_usdt_or_shadow_realized_pct",
        "net_pnl_usdt": round(net, 8),
        "avg_net_pnl_usdt": round(net / count, 8) if count else 0.0,
        "wins": wins,
        "losses": losses,
        "flat": flats,
        "winrate_pct": pct(wins, wins + losses),
        "gross_win_usdt": round(gross_win, 8),
        "gross_loss_usdt": round(gross_loss, 8),
        "avg_win_usdt": round(avg_win, 8),
        "avg_loss_usdt": round(avg_loss, 8),
        "payoff_ratio": round(avg_win / avg_loss, 6) if avg_loss else 0.0,
        "profit_factor": round(gross_win / gross_loss, 6) if gross_loss else (999.0 if gross_win > 0 else 0.0),
        "stress_cost_per_trade_usdt": POSTMORTEM_STRESS_COST_USDT,
        "stressed_net_pnl_usdt": round(stressed_net, 8),
        "stressed_avg_net_pnl_usdt": round(stressed_net / count, 8) if count else 0.0,
        "stop_like_count": stop_count,
        "stop_like_rate_pct": pct(stop_count, count),
        "positive_exit_count": tp_count,
        "positive_exit_rate_pct": pct(tp_count, count),
        "outcomes": dict(outcomes),
        "entry_types": dict(entry_types),
    }


def read_shadow_closed_rows() -> list[tuple[dict[str, Any], dict[str, Any], str, datetime | None]]:
    payload = read_json(SHADOW_POSITIONS, {})
    raw_positions = payload.get("positions") if isinstance(payload, dict) else {}
    if isinstance(raw_positions, dict):
        rows = list(raw_positions.values())
    elif isinstance(raw_positions, list):
        rows = raw_positions
    else:
        rows = []
    out: list[tuple[dict[str, Any], dict[str, Any], str, datetime | None]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        status = str(row.get("status") or "").lower()
        entry_status = str(row.get("entry_status") or "").lower()
        if status in {"active", "open", "pending_entry"} or entry_status == "pending":
            continue
        if not row.get("engine") or not row.get("timeframe") or not row.get("side"):
            continue
        closed_at = parse_ts(row.get("updated_at") or row.get("closed_at") or row.get("expired_at") or row.get("opened_at"))
        normalized = dict(row)
        plan = row.get("plan") if isinstance(row.get("plan"), dict) else {}
        normalized.setdefault("source_label", "shadow")
        normalized.setdefault("source_system", "shadow_tracker")
        normalized.setdefault("entry_type", row.get("entry_type") or plan.get("entry_type"))
        out.append((normalized, {}, "shadow_mirror", closed_at))
    return out


def edge_decision(summary: dict[str, Any] | None, min_count: int) -> tuple[str, list[str]]:
    if not summary or summary.get("count", 0) < min_count:
        return "insufficient_evidence", [f"n<{min_count}"]
    n = int(summary["count"])
    net = float(summary["net_pnl_usdt"])
    wr = float(summary["winrate_pct"])
    avg = float(summary["avg_net_pnl_usdt"])
    stressed_net = float(summary.get("stressed_net_pnl_usdt") or 0.0)
    stressed_avg = float(summary.get("stressed_avg_net_pnl_usdt") or 0.0)
    profit_factor = float(summary.get("profit_factor") or 0.0)
    stop_rate = float(summary.get("stop_like_rate_pct") or 0.0)
    reasons = [
        f"n={n}",
        f"net={net}",
        f"avg={avg}",
        f"wr={wr}",
        f"stressed_net={stressed_net}",
        f"stressed_avg={stressed_avg}",
        f"pf={profit_factor}",
        f"stop_rate={stop_rate}",
    ]
    if (
        net > 0
        and stressed_net > 0
        and wr >= ALLOW_MIN_WINRATE_PCT
        and avg >= ALLOW_MIN_AVG_NET_USDT
        and profit_factor >= ALLOW_MIN_PROFIT_FACTOR
        and stop_rate <= ALLOW_MAX_STOP_RATE_PCT
    ):
        return "allow_export_candidate", reasons + ["postmortem_positive_edge_survives_stress"]
    if net > 0 and stressed_net >= 0 and wr >= RISK_REDUCE_MIN_WINRATE_PCT:
        return "risk_reduce_candidate", reasons + ["postmortem_weak_positive_edge_requires_size_reduction"]
    if net <= -5.0 or (stressed_net < 0 and net < 0) or (wr < 35.0 and net < 0):
        return "block_export_candidate", reasons + ["negative_edge"]
    if net < 0:
        return "observe_only_candidate", reasons + ["weak_negative_edge"]
    return "observe_only_candidate", reasons + ["flat_or_unclear_edge"]


def legacy_profile_action(native: dict[str, Any] | None, mirror: dict[str, Any] | None) -> tuple[str, list[str]]:
    reasons: list[str] = []
    if mirror:
        reasons.append(f"mirror_n={mirror['count']}:net={mirror['net_pnl_usdt']}:wr={mirror['winrate_pct']}")
    if native:
        reasons.append(f"native_n={native['count']}:net={native['net_pnl_usdt']}:wr={native['winrate_pct']}")
    if mirror and mirror["count"] >= 3 and mirror["net_pnl_usdt"] > 0 and mirror["winrate_pct"] >= 55:
        if native and native["count"] >= 3 and native["net_pnl_usdt"] < 0:
            return "shadow_like_risk_reduce_candidate", reasons + ["native_underperforms_positive_shadow_profile"]
        return "shadow_like_normal_candidate", reasons + ["positive_shadow_profile"]
    if native and native["count"] >= 3 and native["net_pnl_usdt"] < 0:
        return "native_negative_profile_observe_or_reduce", reasons + ["native_profile_negative"]
    return "insufficient_profile_evidence", reasons or ["no_profile_match"]


def candidate_advice(row: dict[str, Any], mirror_loose: dict[str, Any], native_loose: dict[str, Any], telemetry_decisions: dict[str, Any]) -> dict[str, Any]:
    intent = row.get("source_intent") if isinstance(row.get("source_intent"), dict) else {}
    key = group_key(row, intent, include_entry_type=False)
    tkey = telemetry_key(row, intent)
    mirror = mirror_loose.get(key)
    native = native_loose.get(key)
    action, reasons = legacy_profile_action(native, mirror)
    tdecision = telemetry_decisions.get(tkey) or {}
    return {
        "symbol": row.get("symbol"),
        "engine": row.get("engine"),
        "timeframe": row.get("timeframe"),
        "side": row.get("side"),
        "entry_type": row.get("entry_type"),
        "profile_key": key,
        "telemetry_profile_key": tkey,
        "telemetry_parts": telemetry_parts(row, intent),
        "shadow_profile_action": action,
        "shadow_profile_reasons": reasons,
        "edge_export_action": tdecision.get("action", "insufficient_evidence"),
        "edge_export_reasons": tdecision.get("reasons", ["no_telemetry_profile_match"]),
        "behavior_change": "none_report_only",
    }


def window_filter(rows: list[tuple[dict[str, Any], dict[str, Any], str, datetime | None]], now: datetime, window: timedelta | None, cutoff: datetime | None) -> list[tuple[dict[str, Any], dict[str, Any], str]]:
    out: list[tuple[dict[str, Any], dict[str, Any], str]] = []
    for row, intent, source, closed_at in rows:
        if closed_at is None:
            continue
        if cutoff and closed_at < cutoff:
            continue
        if window is not None and closed_at < now - window:
            continue
        out.append((row, intent, source))
    return out


def build_window_report(items: list[tuple[dict[str, Any], dict[str, Any], str]]) -> dict[str, Any]:
    source_groups: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
    loose_groups: dict[str, dict[str, list[tuple[dict[str, Any], dict[str, Any]]]]] = {
        "shadow_mirror": defaultdict(list),
        "non_mirror_signal_layer": defaultdict(list),
    }
    exact_groups: dict[str, dict[str, list[tuple[dict[str, Any], dict[str, Any]]]]] = {
        "shadow_mirror": defaultdict(list),
        "non_mirror_signal_layer": defaultdict(list),
    }
    telemetry_groups: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
    telemetry_examples: dict[str, dict[str, Any]] = {}

    for row, intent, source in items:
        source_groups[source].append((row, intent))
        loose_groups[source][group_key(row, intent, include_entry_type=False)].append((row, intent))
        exact_groups[source][group_key(row, intent, include_entry_type=True)].append((row, intent))
        if source == "shadow_mirror":
            tkey = telemetry_key(row, intent)
            telemetry_groups[tkey].append((row, intent))
            telemetry_examples.setdefault(tkey, telemetry_parts(row, intent))

    mirror_loose = {key: summarize(value) for key, value in loose_groups["shadow_mirror"].items()}
    native_loose = {key: summarize(value) for key, value in loose_groups["non_mirror_signal_layer"].items()}
    mirror_exact = {key: summarize(value) for key, value in exact_groups["shadow_mirror"].items()}
    native_exact = {key: summarize(value) for key, value in exact_groups["non_mirror_signal_layer"].items()}

    telemetry_profiles: dict[str, Any] = {}
    telemetry_decisions: dict[str, Any] = {}
    for key, values in telemetry_groups.items():
        summary = summarize(values)
        action, reasons = edge_decision(summary, min_count=ALLOW_MIN_COUNT)
        payload = {
            "profile_key": key,
            "parts": telemetry_examples.get(key, {}),
            "summary": summary,
            "action": action,
            "reasons": reasons,
            "behavior_change": "none_report_only",
        }
        telemetry_profiles[key] = payload
        telemetry_decisions[key] = {"action": action, "reasons": reasons}

    loose_edge_decisions: dict[str, Any] = {}
    for key, summary in mirror_loose.items():
        action, reasons = edge_decision(summary, min_count=ALLOW_MIN_COUNT)
        loose_edge_decisions[key] = {
            "action": action,
            "reasons": reasons,
            "summary": summary,
            "decision_source": "loose_shadow_profile_postmortem",
        }

    actions: list[dict[str, Any]] = []
    for key in sorted(set(mirror_loose) | set(native_loose)):
        action, reasons = legacy_profile_action(native_loose.get(key), mirror_loose.get(key))
        actions.append(
            {
                "profile_key": key,
                "action": action,
                "reasons": reasons,
                "mirror": mirror_loose.get(key),
                "native": native_loose.get(key),
                "behavior_change": "none_report_only",
            }
        )

    return {
        "closed_count": len(items),
        "source_summary": {source: summarize(rows) for source, rows in source_groups.items()},
        "loose_profiles": {"shadow_mirror": mirror_loose, "non_mirror_signal_layer": native_loose},
        "exact_profiles": {"shadow_mirror": mirror_exact, "non_mirror_signal_layer": native_exact},
        "profile_actions": actions,
        "telemetry_profiles": telemetry_profiles,
        "telemetry_action_counts": dict(Counter(row["action"] for row in telemetry_profiles.values())),
        "telemetry_decisions": telemetry_decisions,
        "loose_edge_decisions": loose_edge_decisions,
    }


def main() -> int:
    REPORTS.mkdir(parents=True, exist_ok=True)
    DASHBOARD_OUT.parent.mkdir(parents=True, exist_ok=True)
    cutoff_payload = read_json(RUNTIME / "v4_trusted_closed_cutoff.json", {})
    cutoff = parse_ts(cutoff_payload.get("cutoff_utc"))
    closed = read_jsonl(RUNTIME / "closed_trades.jsonl")
    intents = read_jsonl(RUNTIME / "order_intents.jsonl")
    by_exec, by_plan = intent_indexes(intents)

    now = utc_now_dt()
    all_rows: list[tuple[dict[str, Any], dict[str, Any], str, datetime | None]] = []
    for row in closed:
        closed_at = parse_ts(row.get("closed_at"))
        intent = intent_for(row, by_exec, by_plan)
        source = classify_source(row, intent)
        if source == "shadow_mirror":
            continue
        all_rows.append((row, intent, source, closed_at))
    shadow_closed_rows = read_shadow_closed_rows()
    all_rows.extend(shadow_closed_rows)

    windows: dict[str, Any] = {}
    for name, delta in WINDOWS.items():
        items = window_filter(all_rows, now, delta, cutoff if name == "clean_period" else None)
        windows[name] = build_window_report(items)

    clean = windows["clean_period"]
    latest = windows["last_24h"]
    candidates_payload = read_json(RUNTIME / "execution_candidates.json", {})
    candidates = candidates_payload.get("candidates") if isinstance(candidates_payload, dict) else []
    candidates = [row for row in candidates or [] if isinstance(row, dict)]
    candidate_rows = [
        candidate_advice(
            row,
            clean["loose_profiles"]["shadow_mirror"],
            clean["loose_profiles"]["non_mirror_signal_layer"],
            latest["telemetry_decisions"],
        )
        for row in candidates
    ]

    shadow_24 = latest["source_summary"].get("shadow_mirror", summarize([]))
    health_status = "ok"
    health_reasons: list[str] = []
    if shadow_24["count"] >= 5 and shadow_24["net_pnl_usdt"] <= -5:
        health_status = "critical"
        health_reasons.append("shadow_24h_net_below_minus_5")
    if shadow_24["count"] >= 5 and shadow_24["winrate_pct"] < 35:
        health_status = "critical"
        health_reasons.append("shadow_24h_winrate_below_35")
    if not health_reasons:
        health_reasons.append("no_shadow_health_alarm")

    report = {
        "schema_version": "v4_shadow_profile_advice_v3_signal_postmortem",
        "generated_at": utc_now(),
        "mode": "report_only_no_execution_change",
        "cutoff_utc": cutoff.isoformat() if cutoff else None,
        "profile_key_contract": {
            "legacy_profile_key": "engine|timeframe|side plus optional entry_type",
            "telemetry_profile_key": "|".join(TELEMETRY_FIELDS),
            "future_export_contract": "shadow mirror export may consume edge_export_action from this read-model; this report itself changes no execution behavior",
        },
        "postmortem_contract": {
            "source": "shadow source uses signal_layer/runtime/shadow_positions.json closed rows; native comparison uses V4 closed trades joined with order intents",
            "decision_basis": "closed-trade net expectancy, win/loss distribution, outcome mix, and stress-adjusted net after extra friction",
            "stress_cost_per_trade_usdt": POSTMORTEM_STRESS_COST_USDT,
            "pnl_metric": "V4 rows use net_pnl_usdt; Shadow rows use realized_pct_est/model when net_pnl_usdt is absent",
            "allow_export_candidate": {
                "min_count": ALLOW_MIN_COUNT,
                "min_winrate_pct": ALLOW_MIN_WINRATE_PCT,
                "min_avg_net_usdt": ALLOW_MIN_AVG_NET_USDT,
                "min_profit_factor": ALLOW_MIN_PROFIT_FACTOR,
                "max_stop_like_rate_pct": ALLOW_MAX_STOP_RATE_PCT,
                "requires_stressed_net_positive": True,
            },
            "risk_reduce_candidate": {
                "min_winrate_pct": RISK_REDUCE_MIN_WINRATE_PCT,
                "requires_stressed_net_non_negative": True,
                "export_behavior": "not exported until export-side notional reduction is implemented",
            },
            "flat_or_unfilled_records": "kept in reports but do not create positive edge by themselves",
        },
        "summary": {
            "health_status": health_status,
            "health_reasons": health_reasons,
            "last_24h_shadow": shadow_24,
            "last_48h_shadow": windows["last_48h"]["source_summary"].get("shadow_mirror", summarize([])),
            "clean_period_shadow": clean["source_summary"].get("shadow_mirror", summarize([])),
            "candidate_action_counts": dict(Counter(row["edge_export_action"] for row in candidate_rows)),
            "shadow_closed_rows_loaded": len(shadow_closed_rows),
        },
        "windows": windows,
        "loose_profiles": clean["loose_profiles"],
        "exact_profiles": clean["exact_profiles"],
        "profile_actions": clean["profile_actions"],
        "current_candidate_advice": candidate_rows,
    }

    text = json.dumps(report, ensure_ascii=False, indent=2)
    OUT.write_text(text, encoding="utf-8")
    DASHBOARD_OUT.write_text(text, encoding="utf-8")

    lines = [
        "# V4 Shadow Profile Advice",
        "",
        f"- generated_at: {report['generated_at']}",
        f"- mode: {report['mode']}",
        f"- health_status: {health_status}",
        f"- health_reasons: {', '.join(health_reasons)}",
        f"- postmortem_stress_cost_per_trade_usdt: {POSTMORTEM_STRESS_COST_USDT}",
        f"- last_24h_shadow: n={shadow_24['count']} net={shadow_24['net_pnl_usdt']} wr={shadow_24['winrate_pct']}%",
        "",
        "## Last 24h Telemetry Profiles",
    ]
    profiles = sorted(
        latest["telemetry_profiles"].values(),
        key=lambda row: row["summary"]["net_pnl_usdt"],
    )
    for row in profiles:
        s = row["summary"]
        lines.append(
            "- "
            f"{row['action']} n={s['count']} net={s['net_pnl_usdt']} "
            f"stressed={s.get('stressed_net_pnl_usdt')} wr={s['winrate_pct']}% "
            f"pf={s.get('profit_factor')} stop_rate={s.get('stop_like_rate_pct')}% "
            f"key={row['profile_key']}"
        )
    lines.extend(["", "## Current Candidate Advice"])
    for row in candidate_rows:
        lines.append(f"- {row['symbol']} {row['engine']} {row['timeframe']} {row['side']}: {row['edge_export_action']} ({'; '.join(row['edge_export_reasons'])})")
    md = "\n".join(lines) + "\n"
    OUT_MD.write_text(md, encoding="utf-8")
    DASHBOARD_MD.write_text(md, encoding="utf-8")

    print(json.dumps({"ok": True, "out": str(OUT), "dashboard_out": str(DASHBOARD_OUT), "summary": report["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
