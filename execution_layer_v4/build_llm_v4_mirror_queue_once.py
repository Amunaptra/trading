from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
TRADING_ROOT = ROOT.parent
LLM_RUNTIME = TRADING_ROOT / "research_lab" / "rooms" / "llm_signal_trader_lab" / "runtime"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except Exception:
        return None


def read_json(path: Path, default: Any) -> Any:
    try:
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def dec(value: Any, default: str = "0") -> Decimal:
    try:
        if value is None or value == "":
            return Decimal(default)
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return Decimal(default)


def pct_distance(side: str, entry: Decimal, target: Decimal) -> Decimal:
    if entry <= 0 or target <= 0:
        return Decimal("0")
    if side == "short":
        return ((entry - target) / entry) * Decimal("100")
    return ((target - entry) / entry) * Decimal("100")


def risk_pct(side: str, entry: Decimal, stop: Decimal) -> Decimal:
    if entry <= 0 or stop <= 0:
        return Decimal("0")
    if side == "short":
        return ((stop - entry) / entry) * Decimal("100")
    return ((entry - stop) / entry) * Decimal("100")


def net_usdt_est(pct: Decimal, notional: Decimal, cost_buffer: Decimal) -> Decimal:
    return (notional * pct / Decimal("100")) - cost_buffer


def engine_name(timeframe: str, side: str) -> str:
    if timeframe == "4h":
        return f"swing_{side}_4h"
    if timeframe == "1h":
        return f"intraday_{side}_1h"
    return f"intraday_{side}_15m"


def stable_hash(parts: dict[str, Any]) -> str:
    raw = json.dumps(parts, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def signal_time(signal: dict[str, Any], latest: dict[str, Any]) -> str | None:
    return (
        signal.get("generated_at")
        or signal.get("created_at")
        or signal.get("opened_at")
        or latest.get("generated_at")
        or latest.get("updated_at")
    )


def position_to_signal(position: dict[str, Any]) -> dict[str, Any]:
    signal = dict(position)
    signal["id"] = position.get("source_signal_id") or position.get("id")
    signal["generated_at"] = position.get("opened_at")
    signal["created_at"] = position.get("opened_at")
    signal["source_kind"] = "paper_position_pending_entry"
    signal["v4_mirror_source"] = "llm_lab_paper_pending_entry"
    signal["entry"] = position.get("entry")
    signal["stop"] = position.get("stop") or position.get("initial_stop")
    signal["tp1"] = position.get("tp1")
    signal["tp2"] = position.get("tp2")
    signal["effective_notional_usdt"] = position.get("effective_notional_usdt") or position.get("notional")
    for key in (
        "entry_style",
        "setup_type",
        "entry_timing_label",
        "pending_entry_recheck_force",
        "v4_reentry_after_cancel",
        "llm_profile_strength_contract",
        "profile_strength_proof",
        "profile_strength_reason",
        "repeat_entry_edge_reset_contract",
        "llm_structure_stop_contract",
        "structure_stop_proof",
        "structure_stop_reason",
        "overbought_oversold_state",
        "same_direction_chase_allowed",
        "same_direction_chase_blocked_side",
        "reversal_candidate_side",
        "exhaustion_reversal_direction",
        "extreme_chase_guard_reasons",
        "reaction_risk_entry_adjustment",
    ):
        if key in position:
            signal[key] = position.get(key)
    return signal


def is_pullback_style(signal: dict[str, Any]) -> bool:
    recheck = signal.get("pending_entry_recheck_force") if isinstance(signal.get("pending_entry_recheck_force"), dict) else {}
    reentry = signal.get("v4_reentry_after_cancel") if isinstance(signal.get("v4_reentry_after_cancel"), dict) else {}
    entry_style = str(signal.get("entry_style") or "").lower()
    force_reason = str(recheck.get("force_entry_reason") or reentry.get("reason") or signal.get("entry_timing_label") or "").lower()
    if entry_style == "market" and (
        recheck.get("force_entry_style") == "market"
        or recheck.get("continuation_market_upgrade")
        or recheck.get("opposite_reversal_confirmation")
        or "market_upgrade" in force_reason
        or "reversal" in force_reason
    ):
        return False
    words: list[str] = []
    for key in ("entry_style", "setup_type", "entry_timing_label"):
        words.append(str(signal.get(key) or ""))
    for key in ("reason", "policy_reasons", "quality_reasons"):
        value = signal.get(key)
        if isinstance(value, list):
            words.extend(str(x) for x in value)
        else:
            words.append(str(value or ""))
    risk_profile = signal.get("risk_profile") if isinstance(signal.get("risk_profile"), dict) else {}
    contract = signal.get("llm_profile_strength_contract")
    if not isinstance(contract, dict):
        contract = risk_profile.get("llm_profile_strength_contract")
    if isinstance(contract, dict):
        context = contract.get("context") if isinstance(contract.get("context"), dict) else {}
        words.append(str(context.get("entry_style") or ""))
        words.append(str(context.get("formation_timing_state") or ""))
    text = "|".join(words).lower()
    return any(token in text for token in ("pullback", "retest", "wait_retest", "watch_retest", "late_extension"))


def llm_quality_authority_passed(signal: dict[str, Any]) -> bool:
    risk_profile = signal.get("risk_profile") if isinstance(signal.get("risk_profile"), dict) else {}
    contract_mode = signal.get("validator_contract_mode") if isinstance(signal.get("validator_contract_mode"), dict) else {}
    soft_contracts = str(contract_mode.get("strategy_contracts") or "").lower() == "telemetry_only"
    soft_warnings = signal.get("soft_contract_warnings") if isinstance(signal.get("soft_contract_warnings"), list) else []
    if risk_profile and risk_profile.get("allow") is False:
        return False

    contract = signal.get("llm_profile_strength_contract")
    if not isinstance(contract, dict):
        contract = risk_profile.get("llm_profile_strength_contract") if isinstance(risk_profile, dict) else None
    if isinstance(contract, dict) and str(contract.get("proof") or "").lower() == "fail":
        return False

    structure_contract = signal.get("llm_structure_stop_contract")
    if not isinstance(structure_contract, dict):
        structure_contract = risk_profile.get("llm_structure_stop_contract") if isinstance(risk_profile, dict) else None
    if isinstance(structure_contract, dict) and str(structure_contract.get("proof") or "").lower() == "fail":
        return False
    for warning in soft_warnings:
        if not isinstance(warning, dict):
            continue
        if str(warning.get("source") or "") != "llm_structure_stop_contract":
            continue
        payload = warning.get("payload") if isinstance(warning.get("payload"), dict) else {}
        if str(payload.get("proof") or warning.get("proof") or "").lower() == "fail":
            return False

    if soft_contracts and soft_warnings:
        return True

    tier_contract = signal.get("expectancy_tier_contract")
    if not isinstance(tier_contract, dict):
        tier_contract = risk_profile.get("expectancy_tier_contract") if isinstance(risk_profile, dict) else None
    if isinstance(tier_contract, dict):
        if not tier_contract.get("allow", True):
            return False
        tier = str(tier_contract.get("tier") or signal.get("expectancy_tier") or risk_profile.get("expectancy_tier") or "").lower()
        if tier in {"core", "mid"}:
            return True
        if tier == "noise" and (tier_contract.get("positive_memory") or tier_contract.get("exceptional_quality_override")):
            return True
        return False

    return bool(contract or structure_contract)


def llm_strategy_contracts_are_soft(signal: dict[str, Any], cfg: dict[str, Any]) -> bool:
    mode = signal.get("validator_contract_mode") if isinstance(signal.get("validator_contract_mode"), dict) else {}
    if str(mode.get("strategy_contracts") or "").lower() == "telemetry_only":
        return True
    if cfg.get("soft_strategy_contracts") is not None:
        return bool(cfg.get("soft_strategy_contracts"))
    return False


def llm_profile_failure_is_hard(contract: dict[str, Any]) -> bool:
    reason = str(contract.get("reason") or "").lower()
    raw_blockers = contract.get("blockers") or []
    blockers = [str(item).lower() for item in raw_blockers] if isinstance(raw_blockers, list) else []
    text = "|".join([reason] + blockers)
    hard_tokens = (
        "risk_pct_gt_policy_ceiling",
        "invalid_price_geometry",
        "missing_entry_stop_or_tp",
        "no_trade_authority",
        "fallback",
    )
    return any(token in text for token in hard_tokens)


LLM_NO_TRADE_AUTHORITY_TOKENS = {
    "lab_exploration_fallback",
    "llm_returned_no_trade",
    "fallback_has_no_trade_authority",
    "fallback_signal_not_exportable_to_v4",
}


def flatten_text(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, dict):
        out: list[str] = []
        for key, item in value.items():
            out.extend(flatten_text(key))
            out.extend(flatten_text(item))
        return out
    if isinstance(value, (list, tuple, set)):
        out: list[str] = []
        for item in value:
            out.extend(flatten_text(item))
        return out
    return [str(value)]


def llm_no_trade_authority_reason(signal: dict[str, Any]) -> str | None:
    meta = signal.get("raw_llm_meta") if isinstance(signal.get("raw_llm_meta"), dict) else {}
    fallback = meta.get("_lab_exploration_fallback") if isinstance(meta.get("_lab_exploration_fallback"), dict) else {}
    if fallback.get("used") or fallback.get("trade_authority") is False:
        return "fallback_has_no_trade_authority"

    texts: list[str] = []
    for key in (
        "reason",
        "policy_reasons",
        "quality_reasons",
        "invalidation",
        "no_trade_reasons",
        "summary",
        "entry_timing_label",
        "setup_type",
        "entry_style",
    ):
        texts.extend(flatten_text(signal.get(key)))
    texts.extend(flatten_text(meta.get("_lab_exploration_fallback")))
    lowered = "|".join(texts).lower()
    for token in sorted(LLM_NO_TRADE_AUTHORITY_TOKENS):
        if token in lowered:
            return f"llm_no_trade_authority:{token}"
    return None


def watch_lane_gate(signal: dict[str, Any], cfg: dict[str, Any]) -> str | None:
    """Watch terfileri icin secici kapi (2026-07-12 kok neden analizi).

    Kanit (219 kapanis): watch_live_scan tetigi -26$/58, 1h vadesi -43$/87,
    kovalama >=%2 -13$/38 iken selected_candidate +12$/34 ve 4h +24$/22.
    Blanket kesinti yerine toksik kesitler bloklanir; hepsi config'ten ayarli.
    """
    pol = cfg.get("watch_lane_policy") or {}
    rp = signal.get("risk_profile") if isinstance(signal.get("risk_profile"), dict) else {}
    contract = signal.get("llm_profile_strength_contract")
    if not isinstance(contract, dict):
        contract = rp.get("llm_profile_strength_contract")
    ctx = (contract.get("context") if isinstance(contract, dict) else None) or {}
    met = (contract.get("metrics") if isinstance(contract, dict) else None) or {}
    trig = str(ctx.get("watch_trigger_source") or "").strip()
    # Watch tespiti ust-alanla sinirli kalmamali (2026-07-14 kok neden): gercek tetik
    # contract.context.watch_trigger_source ve reason token'larinda da olabilir; kapanan
    # watch islemlerinde ust-seviye watch_candidate null oldugu icin kapi atlaniyordu.
    reason_txt = " ".join(str(x) for x in (signal.get("reason") or [])) if isinstance(signal.get("reason"), list) else str(signal.get("reason") or "")
    is_watch = bool(signal.get("watch_candidate")) or bool(trig) or ("watch_candidate_trigger" in reason_txt.lower()) or ("watch_live_scan" in reason_txt.lower())
    if not is_watch:
        return None
    if not cfg.get("watch_lane_enabled", True):
        return "watch_lane_disabled"
    if not trig:
        if pol.get("block_unknown_trigger", True):
            return "watch_trigger_unknown_blocked"
    elif trig in {str(x) for x in (pol.get("blocked_triggers") or [])}:
        return f"watch_trigger_blocked:{trig}"
    tf = str(signal.get("timeframe") or signal.get("tf") or "").lower().strip()
    if tf in {str(x).lower() for x in (pol.get("blocked_timeframes") or [])}:
        return f"watch_timeframe_blocked:{tf}"
    max_mv = pol.get("max_move_from_watch_pct")
    if max_mv is not None:
        try:
            mv = float(met.get("move_from_watch_pct"))
        except (TypeError, ValueError):
            mv = None
        if mv is not None and mv >= float(max_mv):
            return f"watch_chase_too_far:{mv:.2f}pct"
    return None


def signal_to_plan(
    signal: dict[str, Any],
    latest: dict[str, Any],
    cfg: dict[str, Any],
    windows: dict[str, Any],
    now: datetime,
) -> tuple[dict[str, Any] | None, str]:
    symbol = str(signal.get("symbol") or "").upper().strip()
    timeframe = str(signal.get("timeframe") or signal.get("tf") or "").lower().strip()
    side = str(signal.get("side") or "").lower().strip()
    allowed_timeframes = {
        str(x).lower()
        for x in (cfg.get("allowed_timeframes") or ["15m", "1h", "4h"])
        if str(x or "").strip()
    }
    if not symbol or timeframe not in allowed_timeframes or side not in {"long", "short"}:
        return None, "invalid_symbol_timeframe_side"

    watch_block = watch_lane_gate(signal, cfg)
    if watch_block:
        return None, watch_block

    no_trade_authority = llm_no_trade_authority_reason(signal)
    if no_trade_authority:
        return None, no_trade_authority

    created_at = signal_time(signal, latest)
    created_dt = parse_time(created_at)
    if created_dt is None:
        return None, "missing_signal_time"
    max_age = float(windows.get(timeframe) or windows.get("default") or 180) + float(cfg.get("grace_seconds") or 15)
    age = max(0.0, (now - created_dt).total_seconds())
    if age > max_age:
        return None, f"stale_{round(age, 3)}s_gt_{max_age}s"

    source_kind = str(signal.get("source_kind") or "latest_signal")
    confidence = dec(signal.get("confidence"), "0")
    quality_authority_passed = llm_quality_authority_passed(signal)
    soft_strategy_contracts = llm_strategy_contracts_are_soft(signal, cfg)
    if source_kind != "paper_position_pending_entry" and not quality_authority_passed and not cfg.get("bypass_quality_gate", False):
        min_conf = dec((cfg.get("min_confidence_by_timeframe") or {}).get(timeframe), "0.75")
        if confidence < min_conf:
            return None, f"confidence_too_low:{confidence}<min:{min_conf}"

    risk_profile = signal.get("risk_profile") if isinstance(signal.get("risk_profile"), dict) else {}
    if risk_profile and risk_profile.get("allow") is False:
        if not soft_strategy_contracts and not cfg.get("bypass_quality_gate", False):
            return None, "risk_profile_disallow"
    contract = signal.get("llm_profile_strength_contract")
    if not isinstance(contract, dict):
        contract = risk_profile.get("llm_profile_strength_contract") if isinstance(risk_profile, dict) else None
    if isinstance(contract, dict) and str(contract.get("proof") or "").lower() == "fail":
        if ((not soft_strategy_contracts) or llm_profile_failure_is_hard(contract)) and not cfg.get("bypass_quality_gate", False):
            return None, f"llm_profile_strength_contract_fail:{contract.get('reason') or 'unknown'}"
    structure_contract = signal.get("llm_structure_stop_contract")
    if not isinstance(structure_contract, dict):
        structure_contract = risk_profile.get("llm_structure_stop_contract") if isinstance(risk_profile, dict) else None
    if isinstance(structure_contract, dict) and str(structure_contract.get("proof") or "").lower() == "fail":
        if not cfg.get("bypass_quality_gate", False):
            return None, f"llm_structure_stop_contract_fail:{structure_contract.get('reason') or 'unknown'}"
    for warning in signal.get("soft_contract_warnings") or []:
        if not isinstance(warning, dict):
            continue
        if str(warning.get("source") or "") != "llm_structure_stop_contract":
            continue
        payload = warning.get("payload") if isinstance(warning.get("payload"), dict) else {}
        if str(payload.get("proof") or warning.get("proof") or "").lower() == "fail":
            if not cfg.get("bypass_quality_gate", False):
                return None, f"llm_structure_stop_contract_fail:{payload.get('reason') or warning.get('reason') or 'soft_warning'}"

    entry = dec(signal.get("entry") or signal.get("entry_price"))
    stop = dec(signal.get("stop") or signal.get("initial_stop"))
    tp1 = dec(signal.get("tp1"))
    tp2 = dec(signal.get("tp2"))
    if min(entry, stop, tp1, tp2) <= 0:
        return None, "invalid_price_levels"

    notional = dec(signal.get("effective_notional_usdt") or signal.get("notional") or cfg.get("notional_usdt"), "100")
    cost = dec((cfg.get("cost_buffer_usdt_by_timeframe") or {}).get(timeframe), "0.25")
    tp1_pct = pct_distance(side, entry, tp1)
    tp2_pct = pct_distance(side, entry, tp2)
    rpct = risk_pct(side, entry, stop)
    if min(tp1_pct, tp2_pct, rpct) <= 0:
        return None, "invalid_reward_or_risk_geometry"
    # Execution-safety: spread/komisyon genisligi altindaki stoplar gurultuyle olur;
    # bypass_quality_gate'ten bagimsiz uygulanir (fiyat geometrisi sinifi kontrol).
    min_stop_pct = dec((cfg.get("min_stop_distance_pct_by_timeframe") or {}).get(timeframe), "0.30")
    if rpct < min_stop_pct:
        return None, f"stop_distance_below_min:{rpct:.4f}pct<min:{min_stop_pct}pct"
    tp1_net = net_usdt_est(tp1_pct, notional, cost)
    tp2_net = net_usdt_est(tp2_pct, notional, cost)
    if source_kind != "paper_position_pending_entry" and not cfg.get("bypass_quality_gate", False):
        min_tp1_net = dec((cfg.get("min_tp1_net_usdt_by_timeframe") or {}).get(timeframe), "1.0")
        min_tp2_net = dec((cfg.get("min_tp2_net_usdt_by_timeframe") or {}).get(timeframe), "1.5")
        if tp1_net < min_tp1_net and not soft_strategy_contracts:
            return None, f"tp1_net_too_low:{tp1_net:.6f}<min:{min_tp1_net}"
        if tp2_net < min_tp2_net and not soft_strategy_contracts:
            return None, f"tp2_net_too_low:{tp2_net:.6f}<min:{min_tp2_net}"

    source_id = str(signal.get("id") or signal.get("source_signal_id") or "")
    basis = {
        "source": "llm_lab",
        "symbol": symbol,
        "timeframe": timeframe,
        "side": side,
        "created_at": created_at,
        "entry": str(entry),
        "stop": str(stop),
        "tp1": str(tp1),
        "tp2": str(tp2),
        "id": source_id,
    }
    phash = stable_hash(basis)
    pullback = is_pullback_style(signal)
    pending_limit_expire_by_tf = (
        cfg.get("pending_entry_limit_expire_seconds_by_timeframe")
        if isinstance(cfg.get("pending_entry_limit_expire_seconds_by_timeframe"), dict)
        else {}
    )
    signal_limit_expire_by_tf = (
        cfg.get("signal_limit_expire_seconds_by_timeframe")
        if isinstance(cfg.get("signal_limit_expire_seconds_by_timeframe"), dict)
        else {}
    )
    plan_limit_expire_seconds = None
    if pullback:
        default_pending_expire = {"15m": 60, "1h": 300, "4h": 600}
        default_signal_expire = {"15m": 90, "1h": 450, "4h": 900}
        raw_expire = (
            pending_limit_expire_by_tf.get(timeframe, default_pending_expire.get(timeframe))
            if source_kind == "paper_position_pending_entry"
            else signal_limit_expire_by_tf.get(timeframe, default_signal_expire.get(timeframe))
        )
        try:
            if raw_expire is not None:
                plan_limit_expire_seconds = int(raw_expire)
        except Exception:
            plan_limit_expire_seconds = None
    plan = {
        "schema_version": "llm_v4_mirror_plan_v1",
        "tradeable": True,
        "source_layer": "research_lab.llm_signal_trader_lab",
        "producer": "llm_v4_mirror_queue",
        "v4_mirror_source": "llm_lab_paper_pending_entry" if source_kind == "paper_position_pending_entry" else "llm_lab_signal",
        "v4_execution_safety_only": True,
        "v4_quality_authority": "llm_lab_signal",
        "llm_signal_authority": "paper_pending_entry" if source_kind == "paper_position_pending_entry" else "llm_model_or_watch_signal",
        "llm_trade_authority_guard": {
            "version": "llm_trade_authority_guard_v1",
            "allow": True,
            "reason": "llm_authorized_signal",
            "forbidden_tokens": sorted(LLM_NO_TRADE_AUTHORITY_TOKENS),
        },
        "v4_quality_bypass_reason": "llm_lab_already_passed_llm_risk_policy",
        "v4_confidence_gate_bypassed": bool((source_kind != "paper_position_pending_entry" and quality_authority_passed) or cfg.get("bypass_quality_gate", False)),
        "v4_confidence_gate_bypass_reason": "bypass_quality_gate_config" if cfg.get("bypass_quality_gate", False) else ("llm_quality_authority_passed" if source_kind != "paper_position_pending_entry" and quality_authority_passed else None),
        "symbol": symbol,
        "engine": engine_name(timeframe, side),
        "strategy_source": "llm_lab",
        "llm_lab_engine": f"llm_lab_{timeframe}",
        "timeframe": timeframe,
        "side": side,
        "entry": float(entry),
        "stop": float(stop),
        "initial_stop": float(stop),
        "tp1": float(tp1),
        "tp2": float(tp2),
        "confidence": float(confidence),
        "score": int(min(100, max(0, confidence * Decimal("100")))),
        "risk_level": risk_profile.get("band") or signal.get("risk_level") or "medium",
        "notional_usdt": float(notional),
        "base_notional_usdt": float(notional),
        "effective_notional_usdt": float(notional),
        "partial_tp1_pct": signal.get("partial_tp1_pct") or risk_profile.get("partial_tp1_pct"),
        "entry_type": "LIMIT" if pullback else "MARKET",
        "pullback_required": pullback,
        "limit_expire_seconds": plan_limit_expire_seconds,
        "policy_reasons": signal.get("reason") or signal.get("policy_reasons") or [],
        "quality_reasons": ["llm_lab_quality_authority_bypassed_v4_strategy_filters"],
        "quality_score": 100,
        "entry_style": signal.get("entry_style"),
        "setup_type": signal.get("setup_type"),
        "entry_timing_label": signal.get("entry_timing_label"),
        "reason": signal.get("reason"),
        "invalidation": signal.get("invalidation"),
        "risk_profile": risk_profile,
        "soft_contract_warnings": signal.get("soft_contract_warnings") if isinstance(signal.get("soft_contract_warnings"), list) else [],
        "validator_contract_mode": signal.get("validator_contract_mode") if isinstance(signal.get("validator_contract_mode"), dict) else None,
        "llm_profile_strength_contract": signal.get("llm_profile_strength_contract"),
        "profile_strength_proof": signal.get("profile_strength_proof"),
        "profile_strength_reason": signal.get("profile_strength_reason"),
        "expectancy_tier_contract": signal.get("expectancy_tier_contract") or risk_profile.get("expectancy_tier_contract"),
        "expectancy_tier": signal.get("expectancy_tier") or risk_profile.get("expectancy_tier"),
        "repeat_entry_edge_reset_contract": signal.get("repeat_entry_edge_reset_contract") or risk_profile.get("repeat_entry_edge_reset_contract"),
        "llm_structure_stop_contract": signal.get("llm_structure_stop_contract"),
        "structure_stop_proof": signal.get("structure_stop_proof"),
        "structure_stop_reason": signal.get("structure_stop_reason"),
        "watch_candidate": signal.get("watch_candidate"),
        "overbought_oversold_state": signal.get("overbought_oversold_state"),
        "same_direction_chase_allowed": signal.get("same_direction_chase_allowed"),
        "same_direction_chase_blocked_side": signal.get("same_direction_chase_blocked_side"),
        "reversal_candidate_side": signal.get("reversal_candidate_side"),
        "exhaustion_reversal_direction": signal.get("exhaustion_reversal_direction"),
        "extreme_chase_guard_reasons": signal.get("extreme_chase_guard_reasons"),
        "reaction_risk_entry_adjustment": signal.get("reaction_risk_entry_adjustment"),
        "pullback_entry_adjustment": signal.get("pullback_entry_adjustment"),
        "pending_entry_recheck_force": signal.get("pending_entry_recheck_force"),
        "v4_reentry_after_cancel": signal.get("v4_reentry_after_cancel"),
        "created_at": created_at,
        "source_signal_created_at": created_at,
        "v4_freshness_reference_at": created_at,
        "v4_freshness_reference_source": "llm_signal_generated_at",
        "source_plan_hash": phash,
        "source_plan_hash_version": "llm_v4_mirror_source_hash_v1",
        "execution_identity": f"llm_v4:{phash}",
        "execution_identity_version": "llm_v4_mirror_identity_v1",
        "llm_signal_age_seconds": round(age, 3),
        "tp1_pct": float(tp1_pct),
        "tp2_pct": float(tp2_pct),
        "risk_pct": float(rpct),
        "tp1_net_usdt_est": float(tp1_net),
        "tp2_net_usdt_est": float(tp2_net),
        "llm_telemetry": {
            "model": latest.get("model"),
            "market_bias": latest.get("market_bias"),
            "summary": latest.get("summary"),
            "reason": signal.get("reason"),
            "invalidation": signal.get("invalidation"),
            "risk_profile": risk_profile,
            "entry_style": signal.get("entry_style"),
            "profile_strength_proof": signal.get("profile_strength_proof"),
            "profile_strength_reason": signal.get("profile_strength_reason"),
            "llm_profile_strength_contract": signal.get("llm_profile_strength_contract"),
            "expectancy_tier_contract": signal.get("expectancy_tier_contract") or risk_profile.get("expectancy_tier_contract"),
            "expectancy_tier": signal.get("expectancy_tier") or risk_profile.get("expectancy_tier"),
            "repeat_entry_edge_reset_contract": signal.get("repeat_entry_edge_reset_contract") or risk_profile.get("repeat_entry_edge_reset_contract"),
            "structure_stop_proof": signal.get("structure_stop_proof"),
            "structure_stop_reason": signal.get("structure_stop_reason"),
            "llm_structure_stop_contract": signal.get("llm_structure_stop_contract"),
            "overbought_oversold_state": signal.get("overbought_oversold_state"),
            "reaction_risk_entry_adjustment": signal.get("reaction_risk_entry_adjustment"),
            "pullback_entry_adjustment": signal.get("pullback_entry_adjustment"),
            "source_signal_id": source_id,
        },
        "source_signal": {
            "created_at": created_at,
            "source": "llm_signal_trader_lab",
            "id": source_id,
        },
    }
    return plan, "accepted"


def main() -> int:
    settings = read_json(ROOT / "config" / "settings.json", {})
    cfg = settings.get("llm_v4_mirror") if isinstance(settings.get("llm_v4_mirror"), dict) else {}
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    queue_path = Path(cfg.get("queue_path") or runtime / "llm_v4_mirror_queue.json")
    if not cfg.get("enabled", False):
        payload = {"schema_version": "llm_v4_mirror_queue_v1", "updated_at": utc_now(), "enabled": False, "count": 0, "tradeable_plans": [], "plans": []}
        atomic_write(queue_path, payload)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    latest_path = Path(cfg.get("latest_signals_path") or LLM_RUNTIME / "llm_signals_latest.json")
    paper_positions_path = Path(cfg.get("paper_positions_path") or LLM_RUNTIME / "paper_positions.json")
    latest = read_json(latest_path, {})
    signals = latest.get("signals") if isinstance(latest, dict) else []
    signals = [x for x in signals or [] if isinstance(x, dict)]
    positions_payload = read_json(paper_positions_path, {})
    paper_positions = positions_payload.get("positions") if isinstance(positions_payload, dict) else []
    paper_signals = [
        position_to_signal(x)
        for x in (paper_positions or [])
        if (
            isinstance(x, dict)
            and str(x.get("status") or "").lower() == "pending_entry"
            and not x.get("v4_entry_client_id")
            and not x.get("v4_cancel_requested")  # 2026-07-15: cancel-isaretli pending resubmit edilmesin (rearm bayragi temizler)
        )
    ]
    windows = (
        cfg.get("freshness_windows_seconds_by_timeframe")
        if isinstance(cfg.get("freshness_windows_seconds_by_timeframe"), dict)
        else settings.get("entry_window_seconds_by_timeframe")
    )
    if not isinstance(windows, dict):
        windows = {}
    now = datetime.now(timezone.utc)
    plans: list[dict[str, Any]] = []
    skipped: dict[str, int] = {}
    seen: set[str] = set()
    seen_signal_keys: set[str] = set()
    for signal in signals + paper_signals:
        plan, reason = signal_to_plan(signal, latest, cfg, windows, now)
        if plan is None:
            skipped[reason] = skipped.get(reason, 0) + 1
            continue
        identity = str(plan.get("execution_identity") or plan.get("source_plan_hash") or "")
        signal_key = "|".join(
            str(plan.get(k) or "")
            for k in ("source_signal_id", "symbol", "timeframe", "side")
        )
        if identity in seen:
            skipped["duplicate_identity"] = skipped.get("duplicate_identity", 0) + 1
            continue
        if signal_key.strip("|") and signal_key in seen_signal_keys:
            skipped["duplicate_source_signal"] = skipped.get("duplicate_source_signal", 0) + 1
            continue
        seen.add(identity)
        if signal_key.strip("|"):
            seen_signal_keys.add(signal_key)
        plan["mirror_queue_built_at"] = now.isoformat()
        plans.append(plan)

    payload = {
        "schema_version": "llm_v4_mirror_queue_v1",
        "updated_at": utc_now(),
        "enabled": True,
        "source_path": str(latest_path),
        "paper_positions_path": str(paper_positions_path),
        "count": len(plans),
        "input_signals": len(signals),
        "input_paper_positions": len(paper_signals),
        "skipped": skipped,
        "tradeable_plans": plans,
        "plans": plans,
    }
    atomic_write(queue_path, payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
