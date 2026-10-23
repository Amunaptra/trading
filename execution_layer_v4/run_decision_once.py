#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from strategy_source_contracts import (  # noqa: E402
    STRATEGY_CONTRACTS,
    matches_v4_strategy_contract as v4_source_contract_matches,
)
from trade_policy import TradePolicy  # noqa: E402


POLICY_VERSION = "execution_v4_policy_from_raw_signals_v1"
SANITIZER_VERSION = "execution_v4_sanitizer_v1_no_signal_phase_gate"
DECISION_VERSION = "execution_v4_decision_v1_limit_first"
PRO_SCALP_SANITIZER_VERSION = "experimental_filter_v9_1_pro_scalp_relaxed_target_20260511"

PRO_SCALP_ENGINES = {
    "pro_scalp_long_5m",
    "pro_scalp_short_5m",
}

ALLOWED_ENGINES = {
    "pro_scalp_long_5m",
    "pro_scalp_short_5m",
    "intraday_long_15m",
    "intraday_short_15m",
    "swing_long_4h",
    "swing_short_4h",
}

STRATEGY_ALLOWED_ENGINES = {
    row["engine"]
    for row in STRATEGY_CONTRACTS.values()
}

RULES = {
    "pro_scalp_long_5m": {"min_tp1_r": 1.10, "min_tp2_r": 2.00, "min_tp1_pct": 0.25, "min_tp2_pct": 0.50, "max_risk_pct": 0.90},
    "pro_scalp_short_5m": {"min_tp1_r": 1.05, "min_tp2_r": 1.75, "min_tp1_pct": 0.25, "min_tp2_pct": 0.45, "max_risk_pct": 1.00},
    "intraday_long_15m": {"min_tp1_r": 1.20, "min_tp2_r": 2.50, "min_tp1_pct": 1.00, "min_tp2_pct": 2.00, "max_risk_pct": 1.50},
    "intraday_short_15m": {"min_tp1_r": 1.20, "min_tp2_r": 2.50, "min_tp1_pct": 1.00, "min_tp2_pct": 2.00, "max_risk_pct": 1.50},
    "swing_long_4h": {"min_tp1_r": 1.50, "min_tp2_r": 3.00, "min_tp1_pct": 2.00, "min_tp2_pct": 4.00, "max_risk_pct": 4.00},
    "swing_short_4h": {"min_tp1_r": 1.50, "min_tp2_r": 3.00, "min_tp1_pct": 2.00, "min_tp2_pct": 4.00, "max_risk_pct": 4.00},
}

STRATEGY_RULES = {
    engine: {
        "min_tp1_r": 1.20,
        "min_tp2_r": 2.00,
        "min_tp1_pct": 0.30,
        "min_tp2_pct": 0.60,
        "max_risk_pct": 3.50,
    }
    for engine in STRATEGY_ALLOWED_ENGINES
}

QUALITY_MIN_SCORE = 75
METRIC_COMPARISON_EPSILON = 1e-9

PRO_SCALP_RULES = {
    "strict_min_tp1_pct": 0.75,
    "relaxed_min_tp1_pct": 0.35,
    "min_tp2_pct": 1.60,
    "min_tp1_r": 1.20,
    "min_tp2_r": 2.50,
    "max_risk_pct": 1.00,
    "min_quality_score": 80,
}

DEFAULT_OPERATIONAL_RESEARCH_POLICY = {
    "enabled": False,
    "version": "v1_intraday_long_negative_continuation_block",
    "apply_to_engines": ["intraday_long_15m"],
    "apply_to_behavior_labels": ["late_momentum", "aggressive_extension"],
    "block_when_label_in": ["weak_negative", "negative"],
    "block_when_action_in": ["tighten_or_decay_candidate", "risk_reduce_candidate"],
    "required_continuation_flags": ["late_long_far_from_ema9"],
    "any_continuation_flags": ["near_donchian_high", "overheated_rsi"],
    "min_continuation_risk_score": 2,
}

DEFAULT_LONG_QUALITY_POLICY = {
    "enabled": False,
    "version": "v1_long_quality_guard",
    "apply_to_engines": ["intraday_long_15m", "pro_scalp_long_5m"],
    "require_primary_trend_bull": True,
    "require_1h_trend_bull": True,
    "max_conflict_count": 0,
    "block_dump_risk": True,
    "block_bearish_impulse_risk": True,
    "hot_rsi_threshold": 70.0,
    "late_extension_donchian_min": 0.92,
    "late_extension_volume_override_min": 1.80,
    "scalp_require_15m_alignment_or_reclaim": True,
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def append_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def tail_lines(path: Path, max_lines: int = 5000, chunk_size: int = 65536) -> list[str]:
    if not path.exists():
        return []
    data = b""
    with path.open("rb") as handle:
        handle.seek(0, 2)
        pos = handle.tell()
        while pos > 0 and data.count(b"\n") <= max_lines:
            read_size = min(chunk_size, pos)
            pos -= read_size
            handle.seek(pos)
            data = handle.read(read_size) + data
    return data.decode("utf-8", errors="replace").splitlines()[-max_lines:]


def load_signal_source(settings: dict[str, Any]) -> dict[str, Any]:
    native_cfg = settings.get("native_signal_execution") if isinstance(settings.get("native_signal_execution"), dict) else {}
    if native_cfg.get("enabled") is False:
        source_mode = str(settings.get("raw_signal_source") or "latest_signals")
        return {
            "updated_at": utc_now(),
            "count": 0,
            "signals": [],
            "source_mode": f"{source_mode}:native_signal_execution_disabled",
            "source_path": settings.get("v3_tradeable_plans_path")
            if source_mode in {"tradeable_plans", "v3_tradeable_plans"}
            else settings.get("signal_latest_signals_path"),
            "prebuilt_plans": True,
            "native_signal_execution": {
                "enabled": False,
                "reason": native_cfg.get("reason") or "v4_accepts_shadow_and_llm_mirror_only",
            },
        }
    source_mode = str(settings.get("raw_signal_source") or "latest_signals")
    if source_mode in {"tradeable_plans", "v3_tradeable_plans"}:
        path = Path(settings.get("v3_tradeable_plans_path") or "")
        payload = read_json(path, {})
        rows = (payload.get("tradeable_plans") or payload.get("plans") or payload.get("rows") or []) if isinstance(payload, dict) else []
        rows = [x for x in rows or [] if isinstance(x, dict)]
        return {
            "updated_at": payload.get("updated_at") if isinstance(payload, dict) else None,
            "count": len(rows),
            "signals": rows,
            "source_mode": "tradeable_plans",
            "source_path": str(path),
            "prebuilt_plans": True,
        }
    if source_mode != "decisions_jsonl_latest_cycle":
        payload = read_json(Path(settings["signal_latest_signals_path"]), {})
        rows = payload.get("signals") if isinstance(payload, dict) else []
        rows = [x for x in rows or [] if isinstance(x, dict)]
        return {
            "updated_at": payload.get("updated_at") if isinstance(payload, dict) else None,
            "count": len(rows),
            "signals": rows,
            "source_mode": "latest_signals",
            "source_path": settings.get("signal_latest_signals_path"),
        }

    status = read_json(Path(settings["signal_engine_status_path"]), {})
    started_at = status.get("started_at") if isinstance(status, dict) else None
    updated_at = status.get("updated_at") if isinstance(status, dict) else None
    decisions_path = Path(settings["signal_decisions_jsonl_path"])
    rows: list[dict[str, Any]] = []
    for line in tail_lines(decisions_path, int(settings.get("decision_jsonl_tail_lines", 5000))):
        try:
            row = json.loads(line)
        except Exception:
            continue
        if not isinstance(row, dict):
            continue
        created_at = str(row.get("created_at") or "")
        if started_at and created_at < str(started_at):
            continue
        if not str(row.get("state") or "").endswith("_ready"):
            continue
        rows.append(row)
    return {
        "updated_at": updated_at,
        "started_at": started_at,
        "count": len(rows),
        "signals": rows,
        "source_mode": "decisions_jsonl_latest_cycle",
        "source_path": str(decisions_path),
        "engine_names": status.get("engine_names") if isinstance(status, dict) else [],
    }


def public_get(base_url: str, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    query = urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v is not None})
    url = base_url.rstrip("/") + path + (("?" + query) if query else "")
    req = urllib.request.Request(url, headers={"User-Agent": "execution-layer-v4/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8")
            return {"ok": True, "http_status": resp.status, "data": json.loads(body) if body else None}
    except Exception as exc:
        return {"ok": False, "http_status": None, "error": str(exc)}


def exchange_info(settings: dict[str, Any]) -> dict[str, Any]:
    path = Path(settings["exchange_info_cache_path"])
    cached = read_json(path, default={})
    if path.exists() and isinstance(cached, dict) and cached.get("symbols"):
        if time.time() - path.stat().st_mtime <= int(settings.get("exchange_info_cache_seconds", 7200)):
            return cached
    res = public_get(settings["public_base_url"], "/fapi/v1/exchangeInfo")
    if res.get("ok"):
        data = res["data"]
        data["_v4_cached_at"] = utc_now()
        atomic_write(path, data)
        return data
    return cached if isinstance(cached, dict) else {}


def symbol_index(exchange_info_payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out = {}
    for row in exchange_info_payload.get("symbols") or []:
        if not isinstance(row, dict) or not row.get("symbol"):
            continue
        out[row["symbol"]] = {
            "status": row.get("status"),
            "contract_type": row.get("contractType"),
            "quote_asset": row.get("quoteAsset"),
            "margin_asset": row.get("marginAsset"),
        }
    return out


def premium_prices(settings: dict[str, Any], symbols: set[str]) -> dict[str, Decimal]:
    res = public_get(settings["public_base_url"], "/fapi/v1/premiumIndex")
    prices = {}
    if not res.get("ok") or not isinstance(res.get("data"), list):
        return prices
    for row in res["data"]:
        sym = str(row.get("symbol") or "").upper()
        if sym in symbols:
            try:
                price = Decimal(str(row.get("markPrice")))
            except Exception:
                continue
            if price > 0:
                prices[sym] = price
    return prices


def as_decimal(value: Any, default: str = "0") -> Decimal:
    try:
        if value is None or value == "":
            return Decimal(default)
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def as_float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except Exception:
        return None


def metrics(plan: dict[str, Any]) -> tuple[dict[str, float] | None, str | None]:
    side = str(plan.get("side") or "").lower()
    entry = as_decimal(plan.get("entry"))
    stop = as_decimal(plan.get("stop"))
    tp1 = as_decimal(plan.get("tp1"))
    tp2 = as_decimal(plan.get("tp2"))
    if entry <= 0 or stop <= 0 or tp1 <= 0 or tp2 <= 0:
        return None, "missing_entry_stop_tp"
    if side == "long":
        risk, tp1_dist, tp2_dist = entry - stop, tp1 - entry, tp2 - entry
    elif side == "short":
        risk, tp1_dist, tp2_dist = stop - entry, entry - tp1, entry - tp2
    else:
        return None, "invalid_side"
    if risk <= 0:
        return None, "invalid_stop_side"
    if tp1_dist <= 0 or tp2_dist <= 0:
        return None, "invalid_tp_side"
    return {
        "risk_pct": float((risk / entry) * Decimal("100")),
        "tp1_pct": float((tp1_dist / entry) * Decimal("100")),
        "tp2_pct": float((tp2_dist / entry) * Decimal("100")),
        "tp1_r": float(tp1_dist / risk),
        "tp2_r": float(tp2_dist / risk),
    }, None


def quality_score(plan: dict[str, Any], m: dict[str, float]) -> tuple[int, list[str]]:
    engine = str(plan.get("engine") or "")
    risk_level = str(plan.get("risk_level") or "").lower()
    side = str(plan.get("side") or "").lower()
    score = 50
    reasons = []
    if m["tp1_r"] >= 1.0: score += 7; reasons.append("tp1_r_ok")
    if m["tp1_r"] >= 1.5: score += 5; reasons.append("tp1_r_strong")
    if m["tp2_r"] >= 2.0: score += 8; reasons.append("tp2_r_ok")
    if m["tp2_r"] >= 3.0: score += 6; reasons.append("tp2_r_strong")
    if m["tp2_r"] >= 4.0: score += 3; reasons.append("tp2_r_very_strong")
    if m["tp1_pct"] >= 0.40: score += 8; reasons.append("tp1_pct_tradeable")
    if m["tp2_pct"] >= 0.80: score += 8; reasons.append("tp2_pct_tradeable")
    if m["tp2_pct"] >= 1.50: score += 5; reasons.append("tp2_pct_strong")
    if m["risk_pct"] <= 0.30: score += 5; reasons.append("tight_risk")
    elif m["risk_pct"] <= 0.80: score += 3; reasons.append("normal_risk")
    elif m["risk_pct"] <= 1.50: reasons.append("wide_but_allowed_risk")
    elif m["risk_pct"] > 2.50: score -= 8; reasons.append("very_wide_risk")
    if m["risk_pct"] < 0.08: score -= 10; reasons.append("risk_too_tiny_noise_zone")
    if m["tp1_pct"] < 0.30: score -= 15; reasons.append("tp1_pct_too_tiny_noise_zone")
    if m["tp2_pct"] < 0.60: score -= 10; reasons.append("tp2_pct_too_tiny_noise_zone")
    if risk_level == "low": score += 8; reasons.append("low_risk")
    elif risk_level == "medium": reasons.append("medium_risk")
    elif risk_level == "high": score -= 25; reasons.append("high_risk_penalty")
    if engine.startswith("pro_scalp_"): score += 4; reasons.append("pro_scalp_candidate")
    elif engine in {"swing_long_4h", "swing_short_4h"}: score += 3; reasons.append("swing_candidate")
    if side == "short": score -= 2; reasons.append("short_side_small_penalty")
    return max(0, min(100, int(round(score)))), reasons


def sanitize(plans: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    kept, moved = [], []
    counts: Counter[str] = Counter()
    for plan in plans:
        engine = str(plan.get("engine") or "")
        strategy_plan = is_strategy_v4_plan(plan)
        allowed_engines = STRATEGY_ALLOWED_ENGINES if strategy_plan else ALLOWED_ENGINES
        if engine not in allowed_engines:
            reason = f"qg_v4_engine_block:{engine}"
            moved.append({**plan, "v4_block_reason": reason})
            counts[reason] += 1
            continue
        m, err = metrics(plan)
        if err:
            reason = f"qg_v4_metrics_{err}"
            moved.append({**plan, "v4_block_reason": reason})
            counts[reason] += 1
            continue
        rules = STRATEGY_RULES.get(engine) if strategy_plan else RULES.get(engine)
        score, reasons = quality_score(plan, m)
        blocked_reason = None
        for name, value, limit, op in [
            ("risk_pct_too_high", m["risk_pct"], rules["max_risk_pct"], ">"),
            ("tp1_r_too_low", m["tp1_r"], rules["min_tp1_r"], "<"),
            ("tp2_r_too_low", m["tp2_r"], rules["min_tp2_r"], "<"),
            ("tp1_pct_too_low", m["tp1_pct"], rules["min_tp1_pct"], "<"),
            ("tp2_pct_too_low", m["tp2_pct"], rules["min_tp2_pct"], "<"),
        ]:
            if (
                op == ">"
                and value - limit > METRIC_COMPARISON_EPSILON
            ) or (
                op == "<"
                and limit - value > METRIC_COMPARISON_EPSILON
            ):
                blocked_reason = f"qg_v4_{name}:{round(value, 6)}{'>' if op == '>' else '<'}limit:{limit}"
                counts[f"qg_v4_{name}"] += 1
                break
        if blocked_reason is None and score < QUALITY_MIN_SCORE:
            blocked_reason = f"qg_v4_score_too_low:{score}<min:{QUALITY_MIN_SCORE}"
            counts["qg_v4_score_too_low"] += 1
        enriched = {
            **plan,
            **m,
            "quality_score": score,
            "quality_score_authority": "generic_geometry_v1",
            "quality_reasons": reasons,
            "sanitizer_version": SANITIZER_VERSION,
        }
        if blocked_reason:
            moved.append({**enriched, "v4_block_reason": blocked_reason})
        else:
            kept.append(enriched)
    return kept, moved, {"kept": len(kept), "moved": len(moved), "block_counts": dict(counts)}


def sanitize_shadow_mirror_execution_plans(plans: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    kept, moved = [], []
    counts: Counter[str] = Counter()
    for plan in plans:
        m, err = metrics(plan)
        if err:
            reason = f"shadow_mirror_invalid_execution_plan_metrics:{err}"
            moved.append({**plan, "v4_block_reason": reason})
            counts[reason] += 1
            continue
        mirror_source = str(plan.get("v4_mirror_source") or "")
        is_llm = mirror_source in {"llm_lab_signal", "llm_lab_paper_open"} or str(plan.get("producer") or "") == "llm_v4_mirror_queue"
        quality_authority = "llm_lab_signal" if is_llm else "shadow_opened_event"
        bypass_reason = "llm_lab_already_passed_llm_risk_policy" if is_llm else "shadow_already_opened_after_signal_layer_filters"
        quality_reason = (
            "llm_lab_quality_authority_bypassed_v4_quality_filters"
            if is_llm
            else "shadow_opened_quality_authority_bypassed_v4_quality_filters"
        )
        kept.append(
            {
                **plan,
                **m,
                "quality_score": plan.get("quality_score") or 100,
                # OPERATION INVARIANT - DO NOT CHANGE WITHOUT A NEW INCIDENT RECORD:
                # Shadow already opened this trade after its own signal-layer
                # filters. V4 must not route this lane back through strategy or
                # quality gates; V4 is execution+safety only for this source.
                "quality_reasons": list(plan.get("quality_reasons") or []) + [quality_reason],
                "sanitizer_version": f"{SANITIZER_VERSION}_shadow_mirror_execution_safety_only",
                "v4_execution_safety_only": True,
                "v4_quality_authority": quality_authority,
                "v4_quality_bypass_reason": bypass_reason,
            }
        )
    return kept, moved, {"kept": len(kept), "moved": len(moved), "block_counts": dict(counts)}


def disabled_engine_names(settings: dict[str, Any]) -> set[str]:
    controls = settings.get("engine_controls") if isinstance(settings.get("engine_controls"), dict) else {}
    disabled: set[str] = set()
    for name in controls.get("disabled_engines") or []:
        engine = str(name or "")
        if not engine:
            continue
        disabled.add(engine)
    return disabled


def apply_admin_engine_controls(plans: list[dict[str, Any]], settings: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    # OPERATION INVARIANT - SHADOW MIRROR CONTRACT:
    # Admin UI engine_controls is a kill switch for V4-native/signal-layer
    # execution plans only. Shadow-opened mirror plans are controlled by the
    # separate shadow_v4_mirror.enabled switch and then pass only the V4
    # execution-safety layer. Do not re-couple engine_controls to mirror plans.
    disabled = disabled_engine_names(settings)
    if not disabled:
        mirror_bypassed = sum(1 for plan in plans if is_shadow_v4_mirror_plan(plan))
        return plans, [], {
            "enabled": True,
            "scope": "v4_native_only_shadow_mirror_uses_shadow_v4_mirror_enabled",
            "disabled_engines": [],
            "kept": len(plans),
            "blocked": 0,
            "mirror_bypassed": mirror_bypassed,
            "block_counts": {},
        }
    kept: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    mirror_bypassed = 0
    for plan in plans:
        if is_shadow_v4_mirror_plan(plan):
            engine = str(plan.get("engine") or "")
            timeframe = str(plan.get("timeframe") or "")
            if engine in disabled and engine in PRO_SCALP_ENGINES and timeframe == "5m":
                # OPERATION INVARIANT - PRO_SCALP 5M GLOBAL ADMIN BLOCK:
                # Shadow mirror bypass remains valid for normal 15m/4h shadow
                # trades, but pro_scalp 5m engines are explicitly admin-blocked
                # and must not leak through the mirror execution-safety lane.
                reason = f"admin_engine_disabled_shadow_mirror_pro_scalp_5m:{engine}"
                blocked.append({**plan, "tradeable": False, "v4_block_reason": reason})
                counts[reason] += 1
                continue
            mirror_bypassed += 1
            kept.append({**plan, "admin_engine_control_bypassed": True, "admin_engine_control_bypass_reason": "shadow_v4_mirror_uses_separate_admin_toggle"})
            continue
        engine = str(plan.get("engine") or "")
        if engine in disabled:
            reason = f"admin_engine_disabled:{engine}"
            blocked.append({**plan, "tradeable": False, "v4_block_reason": reason})
            counts[reason] += 1
        else:
            kept.append(plan)
    return kept, blocked, {
        "enabled": True,
        "scope": "v4_native_only_shadow_mirror_uses_shadow_v4_mirror_enabled",
        "disabled_engines": sorted(disabled),
        "kept": len(kept),
        "blocked": len(blocked),
        "mirror_bypassed": mirror_bypassed,
        "block_counts": dict(counts),
    }


def parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        text = str(value)
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def fnum(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except Exception:
        return None


def norm(value: Any) -> str:
    return str(value or "").strip().lower()


def is_pro_scalp(plan_or_signal: dict[str, Any]) -> bool:
    return str(plan_or_signal.get("engine") or "") in PRO_SCALP_ENGINES


def is_shadow_v4_mirror_plan(plan: dict[str, Any]) -> bool:
    mirror_source = str(plan.get("v4_mirror_source") or "")
    producer = str(plan.get("producer") or "")
    schema = str(plan.get("schema_version") or "")
    return (
        mirror_source in {"shadow_opened_event", "llm_lab_signal", "llm_lab_paper_open"}
        or producer in {"shadow_v4_mirror_queue", "llm_v4_mirror_queue"}
        or schema in {"shadow_v4_mirror_plan_v1", "llm_v4_mirror_plan_v1"}
    )


def is_llm_v4_mirror_plan(plan: dict[str, Any]) -> bool:
    mirror_source = str(plan.get("v4_mirror_source") or "")
    producer = str(plan.get("producer") or "")
    schema = str(plan.get("schema_version") or "")
    return (
        mirror_source in {"llm_lab_signal", "llm_lab_paper_open", "llm_lab_paper_pending_entry"}
        or producer == "llm_v4_mirror_queue"
        or schema == "llm_v4_mirror_plan_v1"
    )


def matches_strategy_v4_contract(plan: dict[str, Any]) -> bool:
    return v4_source_contract_matches(plan)


def is_strategy_v4_plan(plan: dict[str, Any]) -> bool:
    return bool(
        plan.get("_v4_source_channel") == "strategy_v4_source"
        and matches_strategy_v4_contract(plan)
    )


def shadow_mirror_entry_type_from_telemetry(plan: dict[str, Any]) -> tuple[str, str]:
    """Return the order type for Shadow-mirror plans from signal telemetry only.

    OPERATION INVARIANT - DO NOT CHANGE WITHOUT A NEW INCIDENT RECORD:
    Mirror plans approved by their source authority must not be converted by
    the admin global entry_mode. Pullback/late-extension telemetry means LIMIT;
    otherwise the already-approved signal is immediate and uses MARKET. V4
    still runs execution safety, but not quality/policy re-judgement.
    """
    raw_entry_type = str(plan.get("entry_type") or plan.get("order_type") or "").upper().strip()
    reasons = plan.get("policy_reasons") or []
    if isinstance(reasons, str):
        reasons = [reasons]
    reason_text = "|".join(str(x) for x in reasons).lower()
    entry = as_decimal(plan.get("entry"))
    original_entry = as_decimal(plan.get("original_entry") or plan.get("raw_entry"))
    timing_label = str(plan.get("entry_timing_label") or "").lower().strip()

    if raw_entry_type == "LIMIT":
        return "LIMIT", "shadow_telemetry_entry_type_limit"
    if bool(plan.get("pullback_required")):
        return "LIMIT", "shadow_telemetry_pullback_required"
    if "pullback_entry_applied" in reason_text:
        return "LIMIT", "shadow_telemetry_pullback_entry_applied"
    if timing_label in {"late_extension", "exhaustion_reversal_risk"}:
        return "LIMIT", f"shadow_telemetry_entry_timing_{timing_label}"
    if entry is not None and original_entry is not None and original_entry != 0:
        if abs((entry - original_entry) / original_entry) > Decimal("0.0001"):
            return "LIMIT", "shadow_telemetry_entry_differs_from_original"
    return "MARKET", "shadow_telemetry_immediate_signal"


def features_of(plan: dict[str, Any]) -> dict[str, Any]:
    src = plan.get("source_signal") or {}
    features = plan.get("features") or src.get("features") or {}
    return features if isinstance(features, dict) else {}


def pro_scalp_quality_score(plan: dict[str, Any], m: dict[str, float]) -> tuple[int, list[str]]:
    risk_level = norm(plan.get("risk_level"))
    side = norm(plan.get("side"))
    features = features_of(plan)
    bias_1h = features.get("bias_1h") if isinstance(features.get("bias_1h"), dict) else {}

    score = 50
    reasons: list[str] = []

    if m["tp1_pct"] >= 1.00:
        score += 12; reasons.append("tp1_pct_1_plus")
    if m["tp2_pct"] >= 2.00:
        score += 12; reasons.append("tp2_pct_2_plus")
    if m["tp1_r"] >= 1.20:
        score += 8; reasons.append("tp1_r_ok")
    if m["tp2_r"] >= 2.50:
        score += 8; reasons.append("tp2_r_ok")
    if m["tp2_r"] >= 4.0:
        score += 4; reasons.append("tp2_r_strong")

    if m["risk_pct"] <= 0.50:
        score += 6; reasons.append("tight_risk")
    elif m["risk_pct"] <= 1.00:
        score += 3; reasons.append("risk_allowed")
    else:
        score -= 15; reasons.append("risk_too_wide")

    if risk_level == "low":
        score += 6; reasons.append("low_risk")
    elif risk_level == "medium":
        reasons.append("medium_risk")
    elif risk_level == "high":
        score -= 20; reasons.append("high_risk_penalty")

    volume_state = norm(features.get("volume_state"))
    if volume_state in {"high", "spike"}:
        score += 8; reasons.append(f"volume_{volume_state}")
    else:
        score -= 6; reasons.append(f"volume_not_strong:{volume_state}")

    trend_5m = norm(features.get("trend_state"))
    trend_1h = norm(bias_1h.get("trend_state"))
    slope10 = fnum(features.get("slope10_pct")) or 0.0
    b1h_slope10 = fnum(bias_1h.get("slope10_pct")) or 0.0
    breakout_up = bool(features.get("breakout_up20"))
    breakout_down = bool(features.get("breakout_down20"))
    candle_pressure = fnum(features.get("candle_pressure"))
    body_pct = fnum(features.get("body_pct"))

    if side == "long":
        if trend_5m == "bull" or breakout_up:
            score += 8; reasons.append("long_5m_context_ok")
        else:
            score -= 15; reasons.append("long_5m_range_no_breakout")
        if slope10 > 0:
            score += 6; reasons.append("long_slope10_positive")
        else:
            score -= 10; reasons.append("long_slope10_not_positive")
        if trend_1h == "bull" or b1h_slope10 > 0:
            score += 6; reasons.append("long_1h_support")
        else:
            score -= 8; reasons.append("long_1h_no_support")
        if candle_pressure is not None and candle_pressure >= 0.45:
            score += 4; reasons.append("long_candle_pressure_ok")
        else:
            score -= 6; reasons.append("long_candle_pressure_weak")
    elif side == "short":
        if trend_5m == "bear" or breakout_down:
            score += 8; reasons.append("short_5m_context_ok")
        else:
            score -= 15; reasons.append("short_5m_range_no_breakdown")
        if slope10 < 0:
            score += 6; reasons.append("short_slope10_negative")
        else:
            score -= 10; reasons.append("short_slope10_not_negative")
        if trend_1h == "bear" or b1h_slope10 < 0:
            score += 6; reasons.append("short_1h_support")
        else:
            score -= 8; reasons.append("short_1h_no_support")
        if candle_pressure is not None and candle_pressure <= 0.55:
            score += 3; reasons.append("short_candle_pressure_ok")
        else:
            score -= 4; reasons.append("short_candle_pressure_weak")

    if body_pct is not None and body_pct < 0.20:
        score -= 6; reasons.append("body_too_weak")

    score += 2; reasons.append("pro_scalp_candidate")
    return max(0, min(100, int(round(score)))), reasons


def pro_scalp_sanitize(plans: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    kept, blocked = [], []
    counts: Counter[str] = Counter()
    for plan in plans:
        if not is_pro_scalp(plan):
            reason = f"exp_engine_not_in_strict_5m_set:{plan.get('engine')}"
            blocked.append({**plan, "v4_block_reason": reason, "pro_scalp_sanitizer_version": PRO_SCALP_SANITIZER_VERSION})
            counts[reason] += 1
            continue
        m, err = metrics(plan)
        if err:
            reason = f"exp_metrics_{err}"
            blocked.append({**plan, "v4_block_reason": reason, "pro_scalp_sanitizer_version": PRO_SCALP_SANITIZER_VERSION})
            counts[reason] += 1
            continue
        score, reasons = pro_scalp_quality_score(plan, m)
        reason = None
        checks = [
            ("exp_risk_pct_too_high", m["risk_pct"], PRO_SCALP_RULES["max_risk_pct"], ">"),
            ("exp_tp1_pct_below_relaxed", m["tp1_pct"], PRO_SCALP_RULES["relaxed_min_tp1_pct"], "<"),
            ("exp_tp2_pct_too_low", m["tp2_pct"], PRO_SCALP_RULES["min_tp2_pct"], "<"),
            ("exp_tp1_r_too_low", m["tp1_r"], PRO_SCALP_RULES["min_tp1_r"], "<"),
            ("exp_tp2_r_too_low", m["tp2_r"], PRO_SCALP_RULES["min_tp2_r"], "<"),
        ]
        for name, value, limit, op in checks:
            if (op == ">" and value > limit) or (op == "<" and value < limit):
                reason = f"{name}:{round(value, 6)}{'>' if op == '>' else '<'}limit:{limit}"
                counts[name] += 1
                break
        if reason is None and score < PRO_SCALP_RULES["min_quality_score"]:
            reason = f"exp_quality_score_too_low:{score}<limit:{PRO_SCALP_RULES['min_quality_score']}"
            counts["exp_quality_score_too_low"] += 1
        enriched = {
            **plan,
            **m,
            "quality_score": score,
            "quality_reasons": reasons,
            "experimental_filter_policy": PRO_SCALP_SANITIZER_VERSION,
            "quality_gate_version": PRO_SCALP_SANITIZER_VERSION,
            "pro_scalp_sanitizer_version": PRO_SCALP_SANITIZER_VERSION,
            "experimental_paper": True,
            "main_performance_allowed": False,
            "real_order_allowed": False,
        }
        if reason:
            blocked.append({**enriched, "v4_block_reason": reason, "shadow_only": True, "tradeable": False})
        else:
            strict = m["tp1_pct"] >= PRO_SCALP_RULES["strict_min_tp1_pct"]
            lane = "strict" if strict else "relaxed_tp1_shadow"
            kept.append({
                **enriched,
                "tradeable": True,
                "shadow_only": False,
                "pro_scalp_lane": lane,
                "relaxed_shadow_lane": not strict,
                "relaxed_shadow_tradeable": not strict,
            })
    return kept, blocked, {
        "version": PRO_SCALP_SANITIZER_VERSION,
        "input": len(plans),
        "kept": len(kept),
        "blocked": len(blocked),
        "rules": PRO_SCALP_RULES,
        "block_counts": dict(counts),
    }


def candle_phase_seconds(dt: datetime, timeframe: str) -> int | None:
    seconds = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400}.get(str(timeframe).lower())
    if not seconds:
        return None
    return int(dt.timestamp()) % seconds


def candle_open_time(dt: datetime, timeframe: str) -> datetime | None:
    seconds = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400}.get(str(timeframe).lower())
    if not seconds:
        return None
    ts = int(dt.timestamp())
    return datetime.fromtimestamp(ts - (ts % seconds), tz=timezone.utc)


def seconds_between(start: datetime | None, end: datetime | None) -> float | None:
    if start is None or end is None:
        return None
    return round((end - start).total_seconds(), 3)


def signal_created_at(plan: dict[str, Any]) -> datetime | None:
    source_signal = plan.get("source_signal") if isinstance(plan.get("source_signal"), dict) else {}
    if is_shadow_v4_mirror_plan(plan):
        # OPERATION INVARIANT - DO NOT CHANGE WITHOUT A NEW INCIDENT RECORD:
        # For shadow_opened_event plans, freshness is measured from Shadow open
        # time, not the older source signal time. Source time is audit identity.
        values = (
            plan.get("v4_freshness_reference_at"),
            plan.get("opened_at"),
            plan.get("time"),
            plan.get("mirror_queue_built_at"),
            plan.get("created_at"),
            plan.get("source_signal_created_at"),
            source_signal.get("created_at"),
        )
    else:
        values = (
            plan.get("source_signal_created_at"),
            source_signal.get("created_at"),
            plan.get("forecast_source_updated_at"),
            plan.get("created_at"),
        )
    for value in values:
        parsed = parse_time(value)
        if parsed is not None:
            return parsed
    return None


def normalize_source_hash(value: Any) -> str:
    raw = str(value or "").strip()
    if raw.startswith("sha256:"):
        return raw.split(":", 1)[1]
    return raw


def source_plan_hash(row: dict[str, Any]) -> str:
    source_plan = row.get("source_plan") if isinstance(row.get("source_plan"), dict) else {}
    return normalize_source_hash(
        row.get("source_plan_hash")
        or row.get("plan_hash")
        or source_plan.get("source_plan_hash")
        or source_plan.get("plan_hash")
    )


def source_identity_key(row: dict[str, Any]) -> str:
    source_hash = source_plan_hash(row)
    if source_hash:
        return "hash:" + source_hash
    execution_identity = str(row.get("execution_identity") or "").strip()
    if execution_identity:
        return "exec:" + execution_identity
    return "|".join(
        str(row.get(k) or "")
        for k in ("symbol", "engine", "timeframe", "side", "source_signal_created_at", "created_at")
    )


def merge_strategy_v4_source(
    raw_payload: dict[str, Any],
    settings: dict[str, Any],
    trigger_source: str | None = None,
) -> dict[str, Any]:
    source_cfg = settings.get("strategy_v4_source") if isinstance(settings.get("strategy_v4_source"), dict) else {}
    raw_payload = dict(raw_payload)
    base_rows = raw_payload.get("signals") if isinstance(raw_payload.get("signals"), list) else []
    base_rows = [
        {key: value for key, value in row.items() if key != "_v4_source_channel"}
        for row in base_rows
        if isinstance(row, dict)
    ]
    raw_payload["signals"] = base_rows
    raw_payload["count"] = len(base_rows)
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    queue_path = Path(source_cfg.get("queue_path") or runtime / "strategy_v4_queue.json")
    source_meta: dict[str, Any] = {
        "enabled": bool(source_cfg.get("enabled", False)),
        "path": str(queue_path),
        "count": 0,
        "merged": 0,
    }
    if not source_meta["enabled"]:
        raw_payload["strategy_v4_source"] = source_meta
        return raw_payload

    effective_trigger = str(trigger_source or os.environ.get("V4_TRIGGER_SOURCE") or "legacy").lower()
    source_meta["trigger_source"] = effective_trigger
    if effective_trigger != "strategy":
        source_meta["reason"] = "trigger_source_mismatch"
        raw_payload["strategy_v4_source"] = source_meta
        return raw_payload

    native_cfg = settings.get("native_signal_execution") if isinstance(settings.get("native_signal_execution"), dict) else {}
    if native_cfg.get("enabled") is True:
        source_meta["reason"] = "native_signal_execution_conflict"
        raw_payload["strategy_v4_source"] = source_meta
        return raw_payload

    queue_payload = read_json(queue_path, {})
    generated_at = parse_time(queue_payload.get("generated_at")) if isinstance(queue_payload, dict) else None
    max_age = int(source_cfg.get("max_queue_age_seconds", 90) or 90)
    age_seconds = seconds_between(generated_at, datetime.now(timezone.utc)) if generated_at else None
    source_meta.update(
        {
            "generated_at": queue_payload.get("generated_at") if isinstance(queue_payload, dict) else None,
            "age_seconds": age_seconds,
            "max_queue_age_seconds": max_age,
        }
    )
    if (
        not isinstance(queue_payload, dict)
        or queue_payload.get("schema_version") != "strategy_v4_queue_v1"
        or queue_payload.get("source_layer") != "strategy_layer"
        or queue_payload.get("producer") != "strategy_layer/build_v4_queue_once.py"
    ):
        source_meta["reason"] = "invalid_queue_schema"
        raw_payload["strategy_v4_source"] = source_meta
        return raw_payload
    if queue_payload.get("execution_enabled") is not True:
        source_meta["reason"] = "queue_execution_disabled"
        raw_payload["strategy_v4_source"] = source_meta
        return raw_payload
    if age_seconds is None or age_seconds < 0 or age_seconds > max_age:
        source_meta["reason"] = "queue_stale_or_invalid_time"
        raw_payload["strategy_v4_source"] = source_meta
        return raw_payload

    queue_rows = queue_payload.get("tradeable_plans") or []
    queue_rows = [
        {**row, "_v4_source_channel": "strategy_v4_source"}
        for row in queue_rows
        if isinstance(row, dict)
        and matches_strategy_v4_contract(
            {**row, "_v4_source_channel": "strategy_v4_source"}
        )
    ]
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in queue_rows + [item for item in base_rows if isinstance(item, dict)]:
        key = source_identity_key(row)
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        merged.append(row)

    raw_payload["signals"] = merged
    raw_payload["count"] = len(merged)
    raw_payload["prebuilt_plans"] = True
    raw_payload["source_mode"] = str(raw_payload.get("source_mode") or "tradeable_plans") + "+strategy_v4_source"
    source_meta.update(
        {
            "count": len(queue_rows),
            "merged": max(0, len(merged) - len(base_rows)),
            "reason": "merged",
        }
    )
    raw_payload["strategy_v4_source"] = source_meta
    return raw_payload


def merge_shadow_v4_mirror(raw_payload: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    mirror_cfg = settings.get("shadow_v4_mirror") if isinstance(settings.get("shadow_v4_mirror"), dict) else {}
    if not mirror_cfg.get("enabled", True):
        return raw_payload

    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    queue_path = Path(mirror_cfg.get("queue_path") or runtime / "shadow_v4_mirror_queue.json")
    queue_payload = read_json(queue_path, {})
    mirror_rows = (
        queue_payload.get("tradeable_plans")
        or queue_payload.get("plans")
        or queue_payload.get("rows")
        or []
    ) if isinstance(queue_payload, dict) else []
    mirror_rows = [
        {key: value for key, value in row.items() if key != "_v4_source_channel"}
        for row in mirror_rows or []
        if isinstance(row, dict)
    ]
    if not mirror_rows:
        raw_payload["shadow_v4_mirror"] = {
            "enabled": True,
            "path": str(queue_path),
            "count": 0,
            "merged": 0,
        }
        return raw_payload

    base_rows = raw_payload.get("signals") if isinstance(raw_payload.get("signals"), list) else []
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in mirror_rows + [x for x in base_rows if isinstance(x, dict)]:
        if is_shadow_v4_mirror_plan(row):
            row = {
                **row,
                "v4_execution_safety_only": True,
                "v4_quality_authority": "shadow_opened_event",
                "v4_quality_bypass_reason": "shadow_already_opened_after_signal_layer_filters",
            }
        key = source_identity_key(row)
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        merged.append(row)

    raw_payload = dict(raw_payload)
    raw_payload["signals"] = merged
    raw_payload["count"] = len(merged)
    raw_payload["source_mode"] = str(raw_payload.get("source_mode") or "tradeable_plans") + "+shadow_v4_mirror"
    raw_payload["shadow_v4_mirror"] = {
        "enabled": True,
        "path": str(queue_path),
        "updated_at": queue_payload.get("updated_at") if isinstance(queue_payload, dict) else None,
        "count": len(mirror_rows),
        "merged": max(0, len(merged) - len(base_rows)),
        "stale_skipped": queue_payload.get("stale_skipped") if isinstance(queue_payload, dict) else None,
        "invalid_skipped": queue_payload.get("invalid_skipped") if isinstance(queue_payload, dict) else None,
    }
    return raw_payload


def merge_llm_v4_mirror(raw_payload: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    mirror_cfg = settings.get("llm_v4_mirror") if isinstance(settings.get("llm_v4_mirror"), dict) else {}
    if not mirror_cfg.get("enabled", False):
        return raw_payload

    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    queue_path = Path(mirror_cfg.get("queue_path") or runtime / "llm_v4_mirror_queue.json")
    queue_payload = read_json(queue_path, {})
    mirror_rows = (
        queue_payload.get("tradeable_plans")
        or queue_payload.get("plans")
        or queue_payload.get("rows")
        or []
    ) if isinstance(queue_payload, dict) else []
    mirror_rows = [
        {key: value for key, value in row.items() if key != "_v4_source_channel"}
        for row in mirror_rows or []
        if isinstance(row, dict)
    ]
    if not mirror_rows:
        raw_payload["llm_v4_mirror"] = {
            "enabled": True,
            "path": str(queue_path),
            "count": 0,
            "merged": 0,
            "skipped": queue_payload.get("skipped") if isinstance(queue_payload, dict) else None,
        }
        return raw_payload

    base_rows = raw_payload.get("signals") if isinstance(raw_payload.get("signals"), list) else []
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in mirror_rows + [x for x in base_rows if isinstance(x, dict)]:
        if is_shadow_v4_mirror_plan(row):
            authority = str(row.get("v4_quality_authority") or "llm_lab_signal")
            row = {
                **row,
                "v4_execution_safety_only": True,
                "v4_quality_authority": authority,
                "v4_quality_bypass_reason": str(row.get("v4_quality_bypass_reason") or "llm_lab_already_passed_llm_risk_policy"),
            }
        key = source_identity_key(row)
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        merged.append(row)

    raw_payload = dict(raw_payload)
    raw_payload["signals"] = merged
    raw_payload["count"] = len(merged)
    raw_payload["source_mode"] = str(raw_payload.get("source_mode") or "tradeable_plans") + "+llm_v4_mirror"
    raw_payload["llm_v4_mirror"] = {
        "enabled": True,
        "path": str(queue_path),
        "updated_at": queue_payload.get("updated_at") if isinstance(queue_payload, dict) else None,
        "count": len(mirror_rows),
        "merged": max(0, len(merged) - len(base_rows)),
        "input_signals": queue_payload.get("input_signals") if isinstance(queue_payload, dict) else None,
        "skipped": queue_payload.get("skipped") if isinstance(queue_payload, dict) else None,
    }
    return raw_payload


def shadow_v4_transfer_contract(
    raw_payload: dict[str, Any],
    raw_signals: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    sanitizer_moved: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    source_rows = [row for row in raw_signals if isinstance(row, dict)]
    candidate_rows = [row for row in candidates if isinstance(row, dict)]
    rejected_rows = [row for row in rejected if isinstance(row, dict)]
    sanitizer_rows = [row for row in (sanitizer_moved or []) if isinstance(row, dict)]

    source_hashes = [normalize_source_hash(row.get("source_plan_hash") or row.get("plan_hash")) for row in source_rows]
    candidate_hashes = [source_plan_hash(row) for row in candidate_rows]
    rejected_hashes = [source_plan_hash(row) for row in rejected_rows]
    sanitizer_hashes = [source_plan_hash(row) for row in sanitizer_rows]
    source_hash_set = {h for h in source_hashes if h}
    candidate_hash_set = {h for h in candidate_hashes if h}
    rejected_hash_set = {h for h in rejected_hashes if h}
    sanitizer_hash_set = {h for h in sanitizer_hashes if h}

    candidate_by_hash = {source_plan_hash(row): row for row in candidate_rows if source_plan_hash(row)}
    rejected_by_hash = {source_plan_hash(row): row for row in rejected_rows if source_plan_hash(row)}
    sanitizer_by_hash = {source_plan_hash(row): row for row in sanitizer_rows if source_plan_hash(row)}

    missing_identity = [
        {
            "symbol": row.get("symbol"),
            "engine": row.get("engine"),
            "timeframe": row.get("timeframe"),
            "side": row.get("side"),
        }
        for row in source_rows
        if not normalize_source_hash(row.get("source_plan_hash") or row.get("plan_hash"))
    ]
    accounted_hash_set = candidate_hash_set | rejected_hash_set | sanitizer_hash_set
    missing_in_decision = sorted(source_hash_set - accounted_hash_set)
    extra_in_decision = sorted((candidate_hash_set | rejected_hash_set | sanitizer_hash_set) - source_hash_set)

    disposition_rows: list[dict[str, Any]] = []
    disposition_counts: Counter[str] = Counter()
    for row in source_rows:
        source_hash = normalize_source_hash(row.get("source_plan_hash") or row.get("plan_hash"))
        disposition = "missing_identity"
        decision_row: dict[str, Any] | None = None
        reasons: list[str] = []
        reason_source = "identity_contract"
        if source_hash:
            if source_hash in candidate_by_hash:
                disposition = "execution_candidate"
                decision_row = candidate_by_hash[source_hash]
                reason_source = "v4_decision_candidate"
                reasons = ["accepted_by_v4_decision"]
            elif source_hash in rejected_by_hash:
                disposition = "execution_rejected"
                decision_row = rejected_by_hash[source_hash]
                reason_source = "v4_decision_rejection"
                reasons = [str(x) for x in (decision_row.get("reasons") or [])]
            elif source_hash in sanitizer_by_hash:
                disposition = "sanitizer_blocked"
                decision_row = sanitizer_by_hash[source_hash]
                reason_source = "v4_sanitizer"
                block_reason = decision_row.get("v4_block_reason")
                reasons = [str(block_reason)] if block_reason else ["v4_sanitizer_moved_without_reason"]
            else:
                disposition = "missing_in_v4_decision"
                reason_source = "transfer_contract"
                reasons = ["source_plan_not_found_in_candidate_rejection_or_sanitizer_outputs"]

        disposition_counts[disposition] += 1
        slippage = decision_row.get("slippage_policy") if isinstance(decision_row, dict) else {}
        research_policy = decision_row.get("research_policy") if isinstance(decision_row, dict) else {}
        long_quality_policy = decision_row.get("long_quality_policy") if isinstance(decision_row, dict) else {}
        latency = decision_row.get("latency") if isinstance(decision_row, dict) else {}
        disposition_rows.append(
            {
                "symbol": row.get("symbol"),
                "engine": row.get("engine"),
                "timeframe": row.get("timeframe"),
                "side": row.get("side"),
                "source_plan_hash": row.get("source_plan_hash") or row.get("plan_hash"),
                "execution_identity": row.get("execution_identity"),
                "source_signal_created_at": row.get("source_signal_created_at"),
                "disposition": disposition,
                "reason_source": reason_source,
                "reasons": reasons[:20],
                "entry_type": decision_row.get("entry_type") if isinstance(decision_row, dict) else None,
                "entry_adverse_drift_pct": decision_row.get("entry_adverse_drift_pct") if isinstance(decision_row, dict) else None,
                "slippage_bucket": slippage.get("bucket") if isinstance(slippage, dict) else None,
                "slippage_allow": slippage.get("allow") if isinstance(slippage, dict) else None,
                "research_policy_reason": research_policy.get("reason") if isinstance(research_policy, dict) else None,
                "long_quality_reason": long_quality_policy.get("reason") if isinstance(long_quality_policy, dict) else None,
                "signal_age_to_decision_seconds": latency.get("signal_age_to_decision_seconds") if isinstance(latency, dict) else None,
                "decision_phase_seconds": latency.get("decision_phase_seconds") if isinstance(latency, dict) else None,
            }
        )

    status = "ok"
    if missing_identity:
        status = "identity_missing"
    elif missing_in_decision or extra_in_decision:
        status = "mismatch"

    return {
        "updated_at": utc_now(),
        "schema_version": "shadow_v4_transfer_contract_v1",
        "status": status,
        "source": {
            "mode": raw_payload.get("source_mode"),
            "path": raw_payload.get("source_path"),
            "updated_at": raw_payload.get("updated_at"),
            "count": len(source_rows),
        },
        "counts": {
            "source_rows": len(source_rows),
            "source_with_identity": len(source_hash_set),
            "candidates": len(candidate_rows),
            "candidates_with_source_identity": len(candidate_hash_set),
            "rejected": len(rejected_rows),
            "rejected_with_source_identity": len(rejected_hash_set),
            "sanitizer_blocked": len(sanitizer_rows),
            "sanitizer_blocked_with_source_identity": len(sanitizer_hash_set),
            "missing_identity": len(missing_identity),
            "missing_in_decision": len(missing_in_decision),
            "extra_in_decision": len(extra_in_decision),
        },
        "disposition_counts": dict(disposition_counts),
        "dispositions": disposition_rows[:500],
        "missing_identity": missing_identity[:50],
        "missing_in_decision": missing_in_decision[:50],
        "extra_in_decision": extra_in_decision[:50],
        "sample": [
            {
                "symbol": row.get("symbol"),
                "engine": row.get("engine"),
                "timeframe": row.get("timeframe"),
                "side": row.get("side"),
                "source_plan_hash": row.get("source_plan_hash"),
                "execution_identity": row.get("execution_identity"),
                "source_signal_created_at": row.get("source_signal_created_at"),
            }
            for row in source_rows[:20]
        ],
    }


def build_latest_execution_decision_events(
    updated_at: str,
    report: dict[str, Any],
    candidates: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    run_started_at = report.get("run_started_at")
    signal_source_updated_at = report.get("signal_source_updated_at")
    for stage_rows, state in ((candidates, "EXECUTION_CANDIDATE"), (rejected, "REJECTED")):
        for row in stage_rows:
            if not isinstance(row, dict):
                continue
            plan = row.get("source_plan") if isinstance(row.get("source_plan"), dict) else {}
            rows.append(
                {
                    "schema_version": "execution_v4_decision_event_v1",
                    "source_layer": "execution_v4",
                    "producer": "run_decision_once.py",
                    "event_at": updated_at,
                    "run_started_at": run_started_at,
                    "signal_source_updated_at": signal_source_updated_at,
                    "symbol": row.get("symbol"),
                    "engine": row.get("engine"),
                    "timeframe": row.get("timeframe"),
                    "side": row.get("side"),
                    "entry": plan.get("entry"),
                    "stop": plan.get("stop"),
                    "tp1": plan.get("tp1"),
                    "tp2": plan.get("tp2"),
                    "source_signal_created_at": row.get("source_signal_created_at") or plan.get("source_signal_created_at"),
                    "execution_identity": row.get("execution_identity"),
                    "execution_identity_version": row.get("execution_identity_version"),
                    "source_plan_hash": row.get("source_plan_hash") or row.get("plan_hash"),
                    "tradeable": True,
                    "shadow_only": False,
                    "quality_score": row.get("quality_score"),
                    "risk_level": plan.get("risk_level"),
                    "policy_reasons": plan.get("policy_reasons") or [],
                    "policy_blocks": plan.get("policy_blocks") or [],
                    "research_policy_primary": ((row.get("research_policy") or {}).get("reason") if isinstance(row.get("research_policy"), dict) else None),
                    "forecast_source_updated_at": row.get("forecast_source_updated_at"),
                    "forecast_state": row.get("forecast_state"),
                    "forecast_direction": row.get("forecast_direction"),
                    "forecast_score": row.get("forecast_score"),
                    "forecast_confidence": row.get("forecast_confidence"),
                    "forecast_conflict": row.get("forecast_conflict"),
                    "forecast_risk_note": row.get("forecast_risk_note"),
                    "forecast_alignment": row.get("forecast_alignment"),
                    "forecast_aggressive_direction": row.get("forecast_aggressive_direction"),
                    "forecast_aggressive_return_pct": row.get("forecast_aggressive_return_pct"),
                    "forecast_moderate_direction": row.get("forecast_moderate_direction"),
                    "forecast_moderate_return_pct": row.get("forecast_moderate_return_pct"),
                    "stage": "decision",
                    "state": state,
                    "reasons": row.get("reasons") or [],
                    "entry_type": row.get("entry_type"),
                    "current_mark_price": row.get("current_mark_price"),
                    "entry_adverse_drift_pct": row.get("entry_adverse_drift_pct"),
                    "latency": row.get("latency") if isinstance(row.get("latency"), dict) else {},
                }
            )
    return {
        "updated_at": updated_at,
        "generated_at": updated_at,
        "schema_version": "execution_v4_latest_decision_events_v1",
        "count": len(rows),
        "events": rows[:500],
    }


def build_latest_tradeable_plan_dispositions(
    updated_at: str,
    report: dict[str, Any],
    transfer_contract: dict[str, Any],
) -> dict[str, Any]:
    run_started_at = report.get("run_started_at")
    signal_source_updated_at = report.get("signal_source_updated_at")
    rows: list[dict[str, Any]] = []
    for row in transfer_contract.get("dispositions") or []:
        if not isinstance(row, dict):
            continue
        rows.append(
            {
                "schema_version": "execution_v4_tradeable_plan_disposition_v1",
                "source_layer": "execution_v4",
                "producer": "run_decision_once.py",
                "event_at": updated_at,
                "run_started_at": run_started_at,
                "signal_source_updated_at": signal_source_updated_at,
                "execution_identity": row.get("execution_identity"),
                "execution_identity_version": "execution_identity_v1_signal_origin",
                "symbol": row.get("symbol"),
                "engine": row.get("engine"),
                "timeframe": row.get("timeframe"),
                "side": row.get("side"),
                "source_signal_created_at": row.get("source_signal_created_at"),
                "state": row.get("disposition"),
                "stage": "decision",
                "reasons": row.get("reasons") or [],
                "matched_decision_event": row.get("disposition") in {"execution_candidate", "execution_rejected", "sanitizer_blocked"},
                "entry_type": row.get("entry_type"),
                "entry_adverse_drift_pct": row.get("entry_adverse_drift_pct"),
                "slippage_bucket": row.get("slippage_bucket"),
                "slippage_allow": row.get("slippage_allow"),
                "research_policy_reason": row.get("research_policy_reason"),
                "long_quality_reason": row.get("long_quality_reason"),
                "signal_age_to_decision_seconds": row.get("signal_age_to_decision_seconds"),
                "decision_phase_seconds": row.get("decision_phase_seconds"),
                "reason_source": row.get("reason_source"),
                "source_plan_hash": row.get("source_plan_hash"),
            }
        )
    return {
        "updated_at": updated_at,
        "generated_at": updated_at,
        "schema_version": "execution_v4_latest_tradeable_plan_dispositions_v1",
        "count": len(rows),
        "dispositions": rows[:500],
    }


def build_chronos_consensus(source: dict[str, Any]) -> dict[str, Any]:
    existing = source.get("chronos_consensus")
    if isinstance(existing, dict):
        out = dict(existing)
        out.setdefault("schema_version", "chronos_consensus_v1")
        out.setdefault("mode", "observe_only")
        out.setdefault("hard_gate", False)
        return out

    direction = source.get("forecast_direction")
    state = source.get("forecast_state")
    side = source.get("side")
    available = bool(state or direction)
    side_aligned = None
    if direction and side:
        side_aligned = str(direction).lower() == str(side).lower()
    return {
        "schema_version": "chronos_consensus_v1",
        "source": "signal_layer.forecast_fields",
        "mode": "observe_only",
        "available": available,
        "decision": direction,
        "state": state,
        "alignment": source.get("forecast_alignment"),
        "confidence": source.get("forecast_confidence"),
        "score": source.get("forecast_score"),
        "conflict": source.get("forecast_conflict"),
        "model_a_direction": source.get("forecast_aggressive_direction"),
        "model_b_direction": source.get("forecast_moderate_direction"),
        "source_updated_at": source.get("forecast_source_updated_at"),
        "signal_side": side,
        "side_aligned": side_aligned,
        "hard_gate": False,
        "note": "Carried for audit only; V4 does not rerun Chronos here.",
    }


def adverse_drift_pct(side: str, entry: Decimal, current: Decimal) -> Decimal | None:
    if entry <= 0 or current <= 0:
        return None
    raw = ((current - entry) / entry) * Decimal("100")
    return raw if side == "long" else -raw


def strong_a_setup(plan: dict[str, Any], settings: dict[str, Any]) -> tuple[bool, list[str]]:
    policy = settings.get("slippage_policy") or {}
    strong = policy.get("strong_a") or {}
    min_quality = float(str(strong.get("min_quality_score", 90)))
    min_confidence = float(str(strong.get("min_confidence", 0.90)))
    allowed_risk_levels = {str(x).lower() for x in (strong.get("allowed_risk_levels") or ["low"])}

    quality = float(plan.get("quality_score") or 0)
    confidence = float(plan.get("confidence") or 0)
    risk_level = str(plan.get("risk_level") or "").lower()
    reasons: list[str] = []

    if quality >= min_quality:
        reasons.append(f"quality_score_gte_{min_quality}")
    else:
        reasons.append(f"quality_score_lt_{min_quality}")
    if confidence >= min_confidence:
        reasons.append(f"confidence_gte_{min_confidence}")
    else:
        reasons.append(f"confidence_lt_{min_confidence}")
    if risk_level in allowed_risk_levels:
        reasons.append(f"risk_level_allowed_{risk_level}")
    else:
        reasons.append(f"risk_level_blocked_{risk_level}")
    return quality >= min_quality and confidence >= min_confidence and risk_level in allowed_risk_levels, reasons


def slippage_policy_for_candidate(
    plan: dict[str, Any],
    settings: dict[str, Any],
    drift: Decimal | None,
    entry_type: str,
) -> dict[str, Any]:
    policy = settings.get("slippage_policy") or {}
    enabled = bool(policy.get("enabled", False))
    entry_mode = str(settings.get("entry_mode") or "").lower()
    allow_limit_override = bool(policy.get("allow_limit_override", True))
    block_market_above_max = bool(policy.get("block_market_above_a_setup_max_pct", True))
    reduced_multiplier = Decimal(str(policy.get("reduced_risk_multiplier", 0.70)))
    a_only_multiplier = Decimal(str(policy.get("a_setup_risk_multiplier", 0.50)))
    normal_max = Decimal(str(policy.get("normal_max_pct", "0.15")))
    reduced_max = Decimal(str(policy.get("reduced_max_pct", "0.35")))
    a_setup_max = Decimal(str(policy.get("a_setup_max_pct", "0.60")))

    out: dict[str, Any] = {
        "enabled": enabled,
        "entry_type": entry_type,
        "entry_mode": entry_mode,
        "drift_pct": str(drift) if drift is not None else None,
        "bucket": "disabled",
        "risk_multiplier": "1",
        "allow": True,
        "override_applied": False,
        "reasons": [],
    }
    if not enabled:
        out["reasons"] = ["slippage_policy_disabled"]
        return out
    if drift is None:
        out["bucket"] = "unknown"
        out["reasons"] = ["slippage_drift_unknown"]
        return out

    is_limit = entry_type.upper() == "LIMIT"
    is_market = entry_type.upper() == "MARKET"
    is_strong_a, a_reasons = strong_a_setup(plan, settings)
    out["strong_a_setup"] = is_strong_a
    out["strong_a_reasons"] = a_reasons

    if drift < normal_max:
        out["bucket"] = "normal"
        out["reasons"] = [f"slippage_lt_{normal_max}"]
        return out

    if drift < reduced_max:
        out["bucket"] = "reduced"
        out["risk_multiplier"] = str(reduced_multiplier)
        out["reasons"] = [f"slippage_between_{normal_max}_{reduced_max}", "reduce_risk"]
        return out

    if drift < a_setup_max:
        out["bucket"] = "a_only"
        out["risk_multiplier"] = str(a_only_multiplier)
        if is_strong_a:
            out["reasons"] = [f"slippage_between_{reduced_max}_{a_setup_max}", "strong_a_setup_allow"]
            return out
        if is_limit and allow_limit_override:
            out["override_applied"] = True
            out["reasons"] = [f"slippage_between_{reduced_max}_{a_setup_max}", "limit_override_allow"]
            return out
        out["allow"] = False
        out["reasons"] = [f"slippage_between_{reduced_max}_{a_setup_max}", "strong_a_setup_required_not_met"]
        return out

    out["bucket"] = "blocked"
    out["risk_multiplier"] = str(a_only_multiplier)
    if is_limit and allow_limit_override:
        out["bucket"] = "limit_only"
        out["override_applied"] = True
        out["reasons"] = [f"slippage_gte_{a_setup_max}", "limit_override_allow_high_drift"]
        return out
    if is_market and block_market_above_max:
        out["allow"] = False
        out["reasons"] = [f"slippage_gte_{a_setup_max}", "market_block_above_max"]
        return out
    out["reasons"] = [f"slippage_gte_{a_setup_max}", "high_drift_observe_only"]
    return out


def str_list(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    return [str(v) for v in values if str(v or "").strip()]


def operational_research_policy_config(settings: dict[str, Any]) -> dict[str, Any]:
    cfg = settings.get("operational_research_policy")
    if not isinstance(cfg, dict):
        return dict(DEFAULT_OPERATIONAL_RESEARCH_POLICY)
    merged = dict(DEFAULT_OPERATIONAL_RESEARCH_POLICY)
    merged.update(cfg)
    return merged


def long_quality_policy_config(settings: dict[str, Any]) -> dict[str, Any]:
    cfg = settings.get("long_quality_policy")
    if not isinstance(cfg, dict):
        return dict(DEFAULT_LONG_QUALITY_POLICY)
    merged = dict(DEFAULT_LONG_QUALITY_POLICY)
    merged.update(cfg)
    return merged


def boolish(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return False


def continuation_matches(plan: dict[str, Any]) -> list[dict[str, Any]]:
    emulation = plan.get("main_continuation_policy_emulation")
    matches = emulation.get("matches") if isinstance(emulation, dict) else []
    return [m for m in matches or [] if isinstance(m, dict)]


def evaluate_operational_research_policy(plan: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    cfg = operational_research_policy_config(settings)
    base = {
        "mode": "observe_only",
        "runtime_apply": False,
        "matched": False,
        "reason": "operational_research_policy_disabled",
        "effect": "none",
    }
    if not cfg.get("enabled"):
        return base

    engine = str(plan.get("engine") or "")
    if engine not in {str(x) for x in cfg.get("apply_to_engines") or []}:
        return {
            "mode": cfg.get("version"),
            "runtime_apply": True,
            "matched": False,
            "reason": "engine_not_targeted",
            "effect": "none",
        }

    behavior_label = str(plan.get("continuation_behavior_label") or "")
    allowed_behaviors = {str(x) for x in cfg.get("apply_to_behavior_labels") or []}
    if allowed_behaviors and behavior_label not in allowed_behaviors:
        return {
            "mode": cfg.get("version"),
            "runtime_apply": True,
            "matched": False,
            "reason": "continuation_behavior_not_targeted",
            "effect": "none",
            "continuation_behavior_label": behavior_label,
        }

    flags = {str(x) for x in str_list(plan.get("continuation_risk_flags"))}
    required_flags = {str(x) for x in cfg.get("required_continuation_flags") or []}
    any_flags = {str(x) for x in cfg.get("any_continuation_flags") or []}
    risk_score = int(plan.get("continuation_risk_score") or 0)

    if required_flags and not required_flags.issubset(flags):
        return {
            "mode": cfg.get("version"),
            "runtime_apply": True,
            "matched": False,
            "reason": "required_continuation_flags_missing",
            "effect": "none",
            "continuation_behavior_label": behavior_label,
            "continuation_risk_flags": sorted(flags),
            "continuation_risk_score": risk_score,
        }

    if any_flags and not (flags & any_flags):
        return {
            "mode": cfg.get("version"),
            "runtime_apply": True,
            "matched": False,
            "reason": "no_secondary_continuation_flag_match",
            "effect": "none",
            "continuation_behavior_label": behavior_label,
            "continuation_risk_flags": sorted(flags),
            "continuation_risk_score": risk_score,
        }

    min_risk_score = int(cfg.get("min_continuation_risk_score", 0) or 0)
    if risk_score < min_risk_score:
        return {
            "mode": cfg.get("version"),
            "runtime_apply": True,
            "matched": False,
            "reason": "continuation_risk_score_below_min",
            "effect": "none",
            "continuation_behavior_label": behavior_label,
            "continuation_risk_flags": sorted(flags),
            "continuation_risk_score": risk_score,
        }

    allowed_labels = {str(x) for x in cfg.get("block_when_label_in") or []}
    allowed_actions = {str(x) for x in cfg.get("block_when_action_in") or []}
    for match in continuation_matches(plan):
        label = str(match.get("label") or "")
        action = str(match.get("action") or "")
        if label in allowed_labels and action in allowed_actions:
            return {
                "mode": cfg.get("version"),
                "runtime_apply": True,
                "matched": True,
                "reason": "negative_continuation_block",
                "effect": "block_candidate",
                "source": "main_continuation_policy_emulation",
                "match_label": label,
                "match_action": action,
                "continuation_behavior_label": behavior_label,
                "continuation_risk_flags": sorted(flags),
                "continuation_risk_score": risk_score,
                "reasons": [
                    f"continuation_behavior:{behavior_label}",
                    f"continuation_match_label:{label}",
                    f"continuation_match_action:{action}",
                ] + [f"continuation_flag:{flag}" for flag in sorted(flags)],
            }

    return {
        "mode": cfg.get("version"),
        "runtime_apply": True,
        "matched": False,
        "reason": "no_negative_continuation_match",
        "effect": "none",
        "continuation_behavior_label": behavior_label,
        "continuation_risk_flags": sorted(flags),
        "continuation_risk_score": risk_score,
    }


def evaluate_long_quality_policy(plan: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    cfg = long_quality_policy_config(settings)
    base = {
        "mode": "observe_only",
        "runtime_apply": False,
        "matched": False,
        "reason": "long_quality_policy_disabled",
        "effect": "none",
    }
    if not cfg.get("enabled"):
        return base

    side = str(plan.get("side") or "").lower()
    engine = str(plan.get("engine") or "")
    if side != "long":
        return {
            "mode": cfg.get("version"),
            "runtime_apply": True,
            "matched": False,
            "reason": "side_not_targeted",
            "effect": "none",
        }
    if engine not in {str(x) for x in cfg.get("apply_to_engines") or []}:
        return {
            "mode": cfg.get("version"),
            "runtime_apply": True,
            "matched": False,
            "reason": "engine_not_targeted",
            "effect": "none",
        }

    source_signal = plan.get("source_signal") if isinstance(plan.get("source_signal"), dict) else {}
    features = source_signal.get("features") if isinstance(source_signal.get("features"), dict) else {}
    if not features:
        return {
            "mode": cfg.get("version"),
            "runtime_apply": True,
            "matched": False,
            "reason": "missing_source_features",
            "effect": "none",
        }

    trend_state = str(features.get("trend_state") or "")
    bias_1h = features.get("bias_1h") if isinstance(features.get("bias_1h"), dict) else {}
    bias_15m = features.get("bias_15m") if isinstance(features.get("bias_15m"), dict) else {}
    bias_1h_trend = str(bias_1h.get("trend_state") or "")
    bias_15m_trend = str(bias_15m.get("trend_state") or "")
    conflict_count = int(features.get("conflict_count") or 0)
    dump_risk = boolish(features.get("dump_risk"))
    bearish_impulse_risk = boolish(features.get("bearish_impulse_risk"))
    long_guard = boolish(features.get("long_v4_quality_guard"))
    momentum_reclaim = boolish(features.get("momentum_reclaim"))
    reclaim_from_low = boolish(features.get("reclaim_from_low"))
    continuation_pullback = boolish(features.get("continuation_pullback"))
    liquidity_sweep = boolish(features.get("liquidity_sweep"))
    rsi14 = as_float(features.get("rsi14"))
    volume_ratio = as_float(features.get("volume_ratio20"))
    donchian_position = as_float(features.get("donchian_position20"))
    breakout_up = boolish(features.get("breakout_up20"))

    reasons: list[str] = []
    if cfg.get("require_primary_trend_bull") and trend_state != "bull":
        reasons.append(f"primary_trend_not_bull:{trend_state or 'unknown'}")
    if cfg.get("require_1h_trend_bull") and bias_1h_trend != "bull":
        reasons.append(f"bias_1h_not_bull:{bias_1h_trend or 'unknown'}")
    max_conflict_count = int(cfg.get("max_conflict_count", 0) or 0)
    if conflict_count > max_conflict_count:
        reasons.append(f"conflict_count_gt_{max_conflict_count}:{conflict_count}")
    if cfg.get("block_dump_risk") and dump_risk:
        reasons.append("dump_risk_true")
    if cfg.get("block_bearish_impulse_risk") and bearish_impulse_risk:
        reasons.append("bearish_impulse_risk_true")

    hot_rsi = as_float(cfg.get("hot_rsi_threshold"))
    late_extension_donchian_min = as_float(cfg.get("late_extension_donchian_min"))
    late_extension_volume_override_min = as_float(cfg.get("late_extension_volume_override_min"))
    if (
        hot_rsi is not None
        and late_extension_donchian_min is not None
        and rsi14 is not None
        and donchian_position is not None
        and rsi14 >= hot_rsi
        and donchian_position >= late_extension_donchian_min
    ):
        volume_override_ok = bool(breakout_up and volume_ratio is not None and late_extension_volume_override_min is not None and volume_ratio >= late_extension_volume_override_min)
        if not volume_override_ok:
            reasons.append(
                f"late_extension_hot_rsi:{round(rsi14, 2)}_donchian:{round(donchian_position, 4)}"
            )

    if cfg.get("scalp_require_15m_alignment_or_reclaim") and engine == "pro_scalp_long_5m":
        reclaim_ok = any((long_guard, momentum_reclaim, reclaim_from_low, continuation_pullback, liquidity_sweep))
        if bias_15m_trend not in {"bull", "range"} and not reclaim_ok:
            reasons.append(f"scalp_bias_15m_not_supportive:{bias_15m_trend or 'unknown'}")

    if not reasons:
        return {
            "mode": cfg.get("version"),
            "runtime_apply": True,
            "matched": False,
            "reason": "long_quality_ok",
            "effect": "none",
            "trend_state": trend_state,
            "bias_1h_trend": bias_1h_trend,
            "bias_15m_trend": bias_15m_trend,
            "conflict_count": conflict_count,
        }

    return {
        "mode": cfg.get("version"),
        "runtime_apply": True,
        "matched": True,
        "reason": "long_quality_block",
        "effect": "block_candidate",
        "reasons": reasons,
        "trend_state": trend_state,
        "bias_1h_trend": bias_1h_trend,
        "bias_15m_trend": bias_15m_trend,
        "conflict_count": conflict_count,
    }


def research_overlay(plans: list[dict[str, Any]], policy_payload: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    rows = policy_payload.get("plans") if isinstance(policy_payload.get("plans"), list) else []
    matched = 0
    missing = 0
    runtime_apply = 0
    block_candidate = 0
    reasons: Counter[str] = Counter()
    for plan in plans:
        ctx = plan.get("research_context")
        if not isinstance(ctx, dict):
            plan["v4_research_policy"] = {"mode": "observe_only", "runtime_apply": False, "matched": False, "reason": "missing_research_context"}
            missing += 1
        else:
            policy_result = evaluate_operational_research_policy(plan, settings)
            plan["v4_research_policy"] = policy_result
            if policy_result.get("runtime_apply"):
                runtime_apply += 1
            if policy_result.get("matched"):
                matched += 1
            if policy_result.get("effect") == "block_candidate":
                block_candidate += 1
            reason = str(policy_result.get("reason") or "")
            if reason:
                reasons[reason] += 1
    return {
        "policy_rows_total": len(rows),
        "plans": len(plans),
        "matched": matched,
        "missing_context": missing,
        "runtime_apply": runtime_apply > 0,
        "runtime_apply_count": runtime_apply,
        "block_candidate_count": block_candidate,
        "reason_counts": dict(reasons),
    }


def native_signal_telemetry_policy(plan: dict[str, Any], settings: dict[str, Any], execution_safety_only: bool) -> dict[str, Any]:
    cfg = settings.get("native_signal_telemetry_blocks") if isinstance(settings.get("native_signal_telemetry_blocks"), dict) else {}
    if execution_safety_only:
        return {"enabled": bool(cfg.get("enabled", True)), "runtime_apply": False, "matched": False, "effect": "none", "reason": "execution_safety_only_mirror_bypass"}
    if not cfg.get("enabled", True):
        return {"enabled": False, "runtime_apply": False, "matched": False, "effect": "none", "reason": "disabled"}

    block_intents = set(cfg.get("block_setup_entry_intents") or ["location_risk_observe_or_shadow_only_candidate"])
    block_alignments = set(cfg.get("block_htf_1h_trade_alignments") or ["unfavorable"])
    block_late_extension_unfavorable = bool(cfg.get("block_late_extension_with_unfavorable_htf", True))
    block_retest = bool(cfg.get("block_early_formation_requires_retest", True))

    setup_intent = str(plan.get("setup_entry_intent") or "")
    htf_alignment = str(plan.get("htf_1h_trade_alignment") or "")
    entry_timing = str(plan.get("entry_timing_label") or "")
    reasons: list[str] = []

    if setup_intent in block_intents:
        reasons.append(f"native_telemetry_setup_entry_intent_block:{setup_intent}")
    if htf_alignment in block_alignments:
        reasons.append(f"native_telemetry_htf_1h_trade_alignment_block:{htf_alignment}")
    if block_late_extension_unfavorable and entry_timing == "late_extension" and htf_alignment in block_alignments:
        reasons.append("native_telemetry_late_extension_unfavorable_htf_block")
    if block_retest and bool(plan.get("early_formation_requires_retest")):
        reasons.append("native_telemetry_early_formation_requires_retest_block")

    return {
        "enabled": True,
        "runtime_apply": bool(reasons),
        "matched": bool(reasons),
        "effect": "block_candidate" if reasons else "none",
        "reason": "native_signal_source_telemetry_block" if reasons else "no_native_telemetry_block",
        "reasons": reasons,
        "setup_entry_intent": setup_intent or None,
        "htf_1h_trade_alignment": htf_alignment or None,
        "entry_timing_label": entry_timing or None,
    }


def decide(plans: list[dict[str, Any]], settings: dict[str, Any], sym_index: dict[str, dict[str, Any]], prices: dict[str, Decimal], source_updated_at: str | None, run_started_at: datetime) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    accepted, rejected = [], []
    now = datetime.now(timezone.utc)
    allowed_tfs = set(settings.get("allowed_timeframes") or [])
    mirror_cfg = settings.get("llm_v4_mirror") if isinstance(settings.get("llm_v4_mirror"), dict) else {}
    llm_allowed_tfs = {
        str(x).lower()
        for x in (mirror_cfg.get("allowed_timeframes") or [])
        if str(x or "").strip()
    }
    strategy_cfg = settings.get("strategy_v4_source") if isinstance(settings.get("strategy_v4_source"), dict) else {}
    strategy_allowed_tfs = {
        str(x).lower()
        for x in (strategy_cfg.get("allowed_timeframes") or [])
        if str(x or "").strip()
    }
    windows = settings.get("entry_window_seconds_by_timeframe") or {}
    drift_limits = settings.get("max_entry_adverse_drift_pct_by_timeframe") or {}
    expiry = settings.get("entry_limit_expire_seconds_by_timeframe") or {}
    strategy_windows = strategy_cfg.get("entry_window_seconds_by_timeframe") or {}
    strategy_drift_limits = strategy_cfg.get("max_entry_adverse_drift_pct_by_timeframe") or {}
    strategy_expiry = strategy_cfg.get("entry_limit_expire_seconds_by_timeframe") or {}
    src_time = parse_time(source_updated_at)
    for plan in plans:
        reasons = []
        symbol = str(plan.get("symbol") or "").upper()
        timeframe = str(plan.get("timeframe") or "").lower()
        side = str(plan.get("side") or "").lower()
        strategy_plan = is_strategy_v4_plan(plan)
        allowed_for_plan = set(allowed_tfs)
        if is_llm_v4_mirror_plan(plan):
            allowed_for_plan |= llm_allowed_tfs
        if strategy_plan:
            allowed_for_plan |= strategy_allowed_tfs
        if timeframe not in allowed_for_plan:
            reasons.append(f"unsupported_timeframe_{timeframe}")
        phase = candle_phase_seconds(now, timeframe)
        candle_open = candle_open_time(now, timeframe)
        window_source = strategy_windows if strategy_plan else windows
        drift_source = strategy_drift_limits if strategy_plan else drift_limits
        expiry_source = strategy_expiry if strategy_plan else expiry
        window = int(
            plan.get("entry_window_seconds")
            or window_source.get(timeframe, 0)
            or 0
        )
        src_phase = candle_phase_seconds(src_time, timeframe) if src_time else None
        sig_time = signal_created_at(plan)
        signal_age_to_start = seconds_between(sig_time, run_started_at)
        signal_age_to_decision = seconds_between(sig_time, now)
        if window:
            if sig_time is not None:
                if signal_age_to_start is not None and signal_age_to_start > window:
                    reasons.append(f"signal_age_to_v4_start_expired_{signal_age_to_start}s_gt_{window}s")
                if signal_age_to_decision is not None and signal_age_to_decision > window:
                    reasons.append(f"signal_age_to_decision_expired_{signal_age_to_decision}s_gt_{window}s")
            else:
                if phase is not None and phase > window:
                    reasons.append(f"submit_candle_phase_expired_{phase}s_gt_{window}s")
                if src_phase is not None and src_phase > window:
                    reasons.append(f"source_candle_phase_expired_{src_phase}s_gt_{window}s")
        rule = sym_index.get(symbol)
        if not rule:
            reasons.append("symbol_not_found_in_exchange_info")
        else:
            if rule.get("status") != "TRADING": reasons.append(f"symbol_not_tradable_status_{rule.get('status')}")
            if rule.get("contract_type") != "PERPETUAL": reasons.append(f"unsupported_contract_type_{rule.get('contract_type')}")
            if rule.get("quote_asset") != "USDT": reasons.append(f"unsupported_quote_asset_{rule.get('quote_asset')}")
            if rule.get("margin_asset") != "USDT": reasons.append(f"unsupported_margin_asset_{rule.get('margin_asset')}")
        entry = as_decimal(plan.get("entry"))
        current = prices.get(symbol)
        drift = adverse_drift_pct(side, entry, current or Decimal("0"))
        max_drift = Decimal(str(drift_source.get(timeframe, "0")))
        policy_reasons = plan.get("policy_reasons") or []
        pullback = "pullback_entry_applied" in policy_reasons or bool(plan.get("pullback_required"))
        entry_execution_model = str(plan.get("entry_execution_model") or "")
        if is_shadow_v4_mirror_plan(plan):
            entry_type, entry_type_reason = shadow_mirror_entry_type_from_telemetry(plan)
            entry_type_source = "shadow_telemetry"
            admin_entry_mode_ignored = True
        elif strategy_plan:
            entry_type = str(plan.get("entry_type") or "").upper().strip()
            if entry_type not in {"LIMIT", "MARKET"}:
                reasons.append(f"strategy_entry_type_invalid:{entry_type or 'missing'}")
                entry_type = "LIMIT"
            entry_type_reason = f"strategy_contract_{entry_type.lower()}"
            entry_type_source = "strategy_contract"
            admin_entry_mode_ignored = True
        else:
            entry_type = "LIMIT" if settings.get("entry_mode") == "limit_first" or pullback else "MARKET"
            entry_type_reason = "admin_limit_first_or_pullback" if entry_type == "LIMIT" else "admin_market_or_default"
            entry_type_source = "admin_entry_mode"
            admin_entry_mode_ignored = False
        passive_strategy_limit = bool(
            strategy_plan
            and entry_execution_model == "passive_retest_gtx"
            and entry_type == "LIMIT"
        )
        bounded_ioc = bool(
            strategy_plan
            and entry_execution_model == "bounded_marketable_ioc"
            and entry_type == "LIMIT"
        )
        if strategy_plan and entry_execution_model not in {
            "passive_retest_gtx",
            "bounded_marketable_ioc",
        }:
            reasons.append(
                f"strategy_entry_execution_model_invalid:{entry_execution_model or 'missing'}"
            )
        if passive_strategy_limit and entry is not None and current is not None:
            if (side == "long" and current <= entry) or (side == "short" and current >= entry):
                reasons.append("strategy_passive_entry_already_crossed")
        execution_entry = (
            current
            if (entry_type == "MARKET" or bounded_ioc)
            and current is not None
            and current > 0
            else entry
        )
        slippage_policy = slippage_policy_for_candidate(
            plan,
            settings,
            drift,
            "MARKET" if bounded_ioc else entry_type,
        )
        execution_safety_only = bool(plan.get("v4_execution_safety_only"))
        native_telemetry_policy = native_signal_telemetry_policy(plan, settings, execution_safety_only)
        research_policy = plan.get("v4_research_policy") if isinstance(plan.get("v4_research_policy"), dict) else {}
        long_quality_policy = (
            {
                "mode": "execution_safety_only",
                "runtime_apply": False,
                "matched": False,
                "reason": "shadow_opened_quality_authority",
                "effect": "none",
            }
            if execution_safety_only
            else evaluate_long_quality_policy(plan, settings)
        )
        if not execution_safety_only and research_policy.get("runtime_apply") and research_policy.get("effect") == "block_candidate":
            reasons.append(f"research_policy_block:{research_policy.get('reason')}")
            reasons.extend(str(x) for x in (research_policy.get("reasons") or []))
        if not execution_safety_only and long_quality_policy.get("runtime_apply") and long_quality_policy.get("effect") == "block_candidate":
            reasons.append(f"long_quality_block:{long_quality_policy.get('reason')}")
            reasons.extend(str(x) for x in (long_quality_policy.get("reasons") or []))
        if native_telemetry_policy.get("runtime_apply") and native_telemetry_policy.get("effect") == "block_candidate":
            reasons.append(f"native_telemetry_block:{native_telemetry_policy.get('reason')}")
            reasons.extend(str(x) for x in (native_telemetry_policy.get("reasons") or []))
        if (entry_type == "MARKET" or bounded_ioc) and max_drift > 0 and drift is not None and drift > max_drift:
            reasons.append(f"entry_adverse_drift_pct_{drift.quantize(Decimal('0.0001'))}_gt_{max_drift}%")
        if not slippage_policy.get("allow", True):
            reasons.extend(str(x) for x in (slippage_policy.get("reasons") or []))
        chronos_consensus = build_chronos_consensus(plan)
        row = {
            "symbol": symbol,
            "side": side,
            "engine": plan.get("engine"),
            "timeframe": timeframe,
            "entry_type": entry_type,
            "entry_execution_model": entry_execution_model or None,
            "entry_type_source": entry_type_source,
            "entry_type_reason": entry_type_reason,
            "admin_entry_mode_ignored": admin_entry_mode_ignored,
            "entry_price": str(execution_entry),
            "planned_entry_price": str(entry),
            "current_mark_price": str(current) if current is not None else None,
            "entry_adverse_drift_pct": str(drift) if drift is not None else None,
            "limit_expire_seconds": plan.get("limit_expire_seconds") or expiry_source.get(timeframe),
            "slippage_policy": slippage_policy,
            "native_telemetry_policy": native_telemetry_policy,
            "research_policy": research_policy,
            "long_quality_policy": long_quality_policy,
            "chronos_consensus": chronos_consensus,
            "latency": {
                "candle_open_at": candle_open.isoformat() if candle_open else None,
                "signal_source_updated_at": source_updated_at,
                "v4_started_at": run_started_at.isoformat(),
                "v4_decision_at": now.isoformat(),
                "source_phase_seconds": src_phase,
                "decision_phase_seconds": phase,
                "signal_created_at": sig_time.isoformat() if sig_time else None,
                "signal_age_to_v4_start_seconds": signal_age_to_start,
                "signal_age_to_decision_seconds": signal_age_to_decision,
                "source_to_v4_start_seconds": seconds_between(src_time, run_started_at),
                "source_to_decision_seconds": seconds_between(src_time, now),
                "candle_open_to_source_seconds": seconds_between(candle_open, src_time),
                "candle_open_to_v4_start_seconds": seconds_between(candle_open, run_started_at),
                "candle_open_to_decision_seconds": seconds_between(candle_open, now),
            },
            "reasons": reasons,
            "source_plan": plan,
            "v4_execution_safety_only": execution_safety_only,
            "v4_quality_authority": plan.get("v4_quality_authority"),
            "v4_quality_bypass_reason": plan.get("v4_quality_bypass_reason"),
        }
        if reasons:
            row["state"] = "REJECTED"
            rejected.append(row)
        else:
            row["state"] = "EXECUTION_CANDIDATE"
            accepted.append(row)
    return accepted, rejected, {
        "accepted": len(accepted),
        "rejected": len(rejected),
        "entry_modes": dict(Counter(x["entry_type"] for x in accepted)),
        "slippage_buckets": dict(Counter((x.get("slippage_policy") or {}).get("bucket", "unknown") for x in accepted + rejected)),
        "research_policy_blocks": dict(Counter((x.get("research_policy") or {}).get("reason", "none") for x in accepted + rejected if (x.get("research_policy") or {}).get("effect") == "block_candidate")),
        "long_quality_blocks": dict(Counter((x.get("long_quality_policy") or {}).get("reason", "none") for x in accepted + rejected if (x.get("long_quality_policy") or {}).get("effect") == "block_candidate")),
        "native_telemetry_blocks": dict(Counter((x.get("native_telemetry_policy") or {}).get("reason", "none") for x in accepted + rejected if (x.get("native_telemetry_policy") or {}).get("effect") == "block_candidate")),
    }


def main() -> int:
    run_started_at = datetime.now(timezone.utc)
    settings = read_json(ROOT / "config" / "settings.json", {})
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    reports = Path(settings.get("reports_dir") or ROOT / "reports")
    runtime.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)

    raw_payload = merge_llm_v4_mirror(
        merge_shadow_v4_mirror(
            merge_strategy_v4_source(
                load_signal_source(settings),
                settings,
                os.environ.get("V4_TRIGGER_SOURCE"),
            ),
            settings,
        ),
        settings,
    )
    raw_signals = raw_payload.get("signals") if isinstance(raw_payload, dict) else []
    raw_signals = [x for x in raw_signals or [] if isinstance(x, dict)]
    atomic_write(runtime / "raw_signals_snapshot.json", raw_payload)

    policy = TradePolicy()
    if raw_payload.get("prebuilt_plans"):
        policy_plans = raw_signals
    else:
        policy_plans = policy.build_plans(raw_signals)
    policy_plans_before_admin_count = len(policy_plans)
    policy_plans, admin_engine_blocked, admin_engine_stats = apply_admin_engine_controls(policy_plans, settings)
    shadow_mirror_policy_plans = [p for p in policy_plans if is_shadow_v4_mirror_plan(p)]
    non_mirror_policy_plans = [p for p in policy_plans if not is_shadow_v4_mirror_plan(p)]
    pro_scalp_policy_plans = [p for p in non_mirror_policy_plans if is_pro_scalp(p)]
    main_policy_plans = [p for p in non_mirror_policy_plans if not is_pro_scalp(p)]
    initial_tradeable = [p for p in main_policy_plans if p.get("tradeable") is True]
    initial_shadow = [p for p in main_policy_plans if p.get("tradeable") is not True]
    policy_payload = {
        "updated_at": utc_now(),
        "version": POLICY_VERSION,
        "source_updated_at": raw_payload.get("updated_at"),
        "source_count": len(raw_signals),
        "total_plans_before_admin_engine_controls": policy_plans_before_admin_count,
        "total_plans": len(policy_plans),
        "main_plans": len(main_policy_plans),
        "pro_scalp_plans": len(pro_scalp_policy_plans),
        "tradeable_count": len(initial_tradeable),
        "shadow_count": len(initial_shadow),
        "admin_engine_controls": admin_engine_stats,
        "plans": policy_plans,
        "tradeable_plans": initial_tradeable,
        "shadow_only_plans": initial_shadow + pro_scalp_policy_plans + admin_engine_blocked,
        "admin_engine_blocked_plans": admin_engine_blocked,
        "pro_scalp_plans": pro_scalp_policy_plans,
    }
    atomic_write(runtime / "policy_plans.json", policy_payload)

    policy_plan = read_json(Path(settings["research_policy_plan_path"]), {})
    research_summary = research_overlay(initial_tradeable, policy_plan if isinstance(policy_plan, dict) else {}, settings)
    atomic_write(runtime / "research_overlay.json", {"updated_at": utc_now(), "summary": research_summary, "plans": initial_tradeable})

    mirror_sanitized, mirror_moved, mirror_sanitizer_stats = sanitize_shadow_mirror_execution_plans(shadow_mirror_policy_plans)
    main_sanitized, main_moved, sanitizer_stats = sanitize(initial_tradeable)
    pro_sanitized, pro_blocked, pro_scalp_stats = pro_scalp_sanitize(pro_scalp_policy_plans)
    sanitized = mirror_sanitized + main_sanitized + pro_sanitized
    moved = admin_engine_blocked + mirror_moved + main_moved + pro_blocked
    sanitized_payload = {
        "updated_at": utc_now(),
        "version": SANITIZER_VERSION,
        "source_count": len(raw_signals),
        "count": len(sanitized),
        "tradeable_plans": sanitized,
        "shadow_only_plans": initial_shadow + moved,
        "admin_engine_controls": admin_engine_stats,
        "shadow_mirror_execution_safety_only": mirror_sanitizer_stats,
        "sanitizer_stats": sanitizer_stats,
        "pro_scalp_sanitizer": pro_scalp_stats,
    }
    atomic_write(runtime / "sanitized_plans.json", sanitized_payload)

    ex_info = exchange_info(settings)
    idx = symbol_index(ex_info)
    prices = premium_prices(settings, {str(p.get("symbol") or "").upper() for p in sanitized})
    candidates, rejected, decision_stats = decide(sanitized, settings, idx, prices, raw_payload.get("updated_at"), run_started_at)
    transfer_contract = shadow_v4_transfer_contract(raw_payload, raw_signals, candidates, rejected, moved)
    v3_payload = read_json(Path(settings["v3_tradeable_plans_path"]), {})
    report = {
        "updated_at": utc_now(),
        "run_started_at": run_started_at.isoformat(),
        "version": DECISION_VERSION,
        "mode": settings.get("mode"),
        "entry_mode": settings.get("entry_mode"),
        "trigger_source": str(os.environ.get("V4_TRIGGER_SOURCE") or "legacy"),
        "source": {
            "mode": raw_payload.get("source_mode"),
            "path": raw_payload.get("source_path"),
            "raw_signals_started_at": raw_payload.get("started_at"),
            "raw_signals_updated_at": raw_payload.get("updated_at"),
            "raw_signal_count": len(raw_signals),
            "engine_names": raw_payload.get("engine_names") or [],
            "strategy_v4_source": raw_payload.get("strategy_v4_source"),
            "shadow_v4_mirror": raw_payload.get("shadow_v4_mirror"),
            "llm_v4_mirror": raw_payload.get("llm_v4_mirror"),
        },
        "latency_summary": {
            "candidate_count": len(candidates),
            "rejected_count": len(rejected),
            "candidate_latency": [
                {
                    "symbol": row.get("symbol"),
                    "engine": row.get("engine"),
                    "timeframe": row.get("timeframe"),
                    **(row.get("latency") or {}),
                }
                for row in candidates
            ],
            "rejected_latency": [
                {
                    "symbol": row.get("symbol"),
                    "engine": row.get("engine"),
                    "timeframe": row.get("timeframe"),
                    "reasons": row.get("reasons"),
                    **(row.get("latency") or {}),
                }
                for row in rejected
            ],
        },
        "policy": {
            "total_plans_before_admin_engine_controls": policy_plans_before_admin_count,
            "total_plans": len(policy_plans),
            "shadow_mirror_plans": len(shadow_mirror_policy_plans),
            "main_plans": len(main_policy_plans),
            "pro_scalp_plans": len(pro_scalp_policy_plans),
            "initial_tradeable": len(initial_tradeable),
            "initial_shadow": len(initial_shadow),
            "admin_engine_controls": admin_engine_stats,
        },
        "research_overlay_summary": research_summary,
        "shadow_mirror_execution_safety_only": mirror_sanitizer_stats,
        "sanitizer": sanitizer_stats,
        "pro_scalp_sanitizer": pro_scalp_stats,
        "decision": decision_stats,
        "shadow_v4_transfer_contract": transfer_contract,
        "execution_candidates": candidates,
        "execution_rejections": rejected,
        "v3_comparison": {
            "v3_updated_at": v3_payload.get("updated_at") if isinstance(v3_payload, dict) else None,
            "v3_tradeable_count": len(v3_payload.get("tradeable_plans") or []) if isinstance(v3_payload, dict) else None,
            "v3_symbols": [p.get("symbol") for p in (v3_payload.get("tradeable_plans") or [])] if isinstance(v3_payload, dict) else [],
            "v4_candidate_symbols": [p.get("symbol") for p in candidates],
        },
    }
    atomic_write(runtime / "execution_candidates.json", {"updated_at": report["updated_at"], "candidates": candidates, "rejected": rejected})
    atomic_write(runtime / "shadow_v4_transfer_contract.json", transfer_contract)
    atomic_write(reports / "latest_shadow_v4_transfer_contract.json", transfer_contract)
    latest_decision_events = build_latest_execution_decision_events(report["updated_at"], report, candidates, rejected)
    latest_dispositions = build_latest_tradeable_plan_dispositions(report["updated_at"], report, transfer_contract)
    atomic_write(runtime / "latest_execution_decision_events.json", latest_decision_events)
    atomic_write(runtime / "latest_tradeable_plan_dispositions.json", latest_dispositions)
    append_jsonl(runtime / "execution_decision_events.jsonl", latest_decision_events.get("events") or [])
    append_jsonl(runtime / "tradeable_plan_disposition_events.jsonl", latest_dispositions.get("dispositions") or [])
    atomic_write(runtime / "decision_report.json", report)
    atomic_write(reports / "latest_decision_report.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
