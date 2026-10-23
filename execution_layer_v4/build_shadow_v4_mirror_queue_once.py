from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
TRADING_ROOT = ROOT.parent
TELEMETRY_PROFILE_FIELDS = (
    "engine",
    "timeframe",
    "side",
    "entry_timing_label",
    "htf_1h_location_zone",
    "htf_1h_trade_alignment",
    "setup_entry_intent",
)


def loose_profile_key(row: dict[str, Any]) -> str:
    return "|".join(norm(row.get(key)) for key in ("engine", "timeframe", "side"))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        text = str(value).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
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


def tail_jsonl(path: Path, max_lines: int) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-max_lines:]
    rows: list[dict[str, Any]] = []
    for line in lines:
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except Exception:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def normalize_hash(value: Any) -> str:
    raw = str(value or "").strip()
    if raw.startswith("sha256:"):
        return raw.split(":", 1)[1]
    return raw


def event_key(row: dict[str, Any]) -> str:
    return (
        normalize_hash(row.get("source_plan_hash"))
        or str(row.get("execution_identity") or "").strip()
        or "|".join(
            str(row.get(k) or "")
            for k in ("symbol", "engine", "timeframe", "side", "source_signal_created_at", "opened_at")
        )
    )


def event_to_plan(row: dict[str, Any]) -> dict[str, Any]:
    plan = dict(row)
    plan.pop("event", None)
    plan["tradeable"] = True
    plan["schema_version"] = "shadow_v4_mirror_plan_v1"
    plan["source_layer"] = "signal_layer"
    plan["producer"] = "shadow_v4_mirror_queue"
    plan["v4_mirror_source"] = "shadow_opened_event"
    # OPERATION INVARIANT - DO NOT CHANGE WITHOUT A NEW INCIDENT RECORD:
    # Shadow-approved open events use Shadow opened/event time for V4 freshness.
    # The original source signal time stays for audit identity only; using it as
    # the freshness clock can make valid Shadow opens look stale before V4 acts.
    shadow_opened_at = row.get("opened_at") or row.get("time")
    plan["created_at"] = shadow_opened_at or row.get("source_signal_created_at")
    plan["v4_freshness_reference_at"] = shadow_opened_at or row.get("source_signal_created_at")
    plan["v4_freshness_reference_source"] = "shadow_opened_at" if shadow_opened_at else "source_signal_created_at"
    plan["source_signal"] = {
        "created_at": row.get("source_signal_created_at") or row.get("opened_at") or row.get("time"),
        "source": "shadow_v4_mirror_event",
    }
    if row.get("initial_stop") and not row.get("stop"):
        plan["stop"] = row.get("initial_stop")
    return plan


def norm(value: Any) -> str:
    if value is None or value == "":
        return "-"
    return str(value)


def telemetry_profile_key(row: dict[str, Any]) -> str:
    return "|".join(norm(row.get(key)) for key in TELEMETRY_PROFILE_FIELDS)


def load_edge_filter(settings: dict[str, Any], mirror_cfg: dict[str, Any], now: datetime) -> dict[str, Any]:
    cfg = mirror_cfg.get("edge_profile_filter") if isinstance(mirror_cfg.get("edge_profile_filter"), dict) else {}
    enabled = bool(cfg.get("enabled", False))
    allowed_actions = cfg.get("allowed_actions")
    if not isinstance(allowed_actions, list) or not allowed_actions:
        allowed_actions = ["allow_export_candidate"]
    report_path = Path(
        cfg.get("report_path")
        or settings.get("shadow_v4_edge_report_path")
        or TRADING_ROOT / "research_lab/reports/v4_shadow_profile_advice.json"
    )
    max_age_seconds = float(cfg.get("max_report_age_seconds") or 900)
    fail_open = bool(cfg.get("fail_open", False))
    result = {
        "enabled": enabled,
        "report_path": str(report_path),
        "allowed_actions": allowed_actions,
        "max_report_age_seconds": max_age_seconds,
        "fail_open": fail_open,
        "report_ok": False,
        "report_age_seconds": None,
        "generated_at": None,
        "decisions": {},
        "loose_decisions": {},
        "load_reason": "disabled",
    }
    if not enabled:
        return result
    report = read_json(report_path, {})
    generated_at = parse_time(report.get("generated_at")) if isinstance(report, dict) else None
    result["generated_at"] = generated_at.isoformat() if generated_at else None
    if generated_at is None:
        result["load_reason"] = "missing_or_invalid_report_generated_at"
        return result
    age = (now - generated_at).total_seconds()
    if age < 0:
        age = 0
    result["report_age_seconds"] = round(age, 3)
    if age > max_age_seconds:
        result["load_reason"] = f"stale_report_{round(age, 3)}s_gt_{max_age_seconds}s"
        return result
    windows = report.get("windows") if isinstance(report.get("windows"), dict) else {}
    last_24h = windows.get("last_24h") if isinstance(windows.get("last_24h"), dict) else {}
    decisions = last_24h.get("telemetry_decisions") if isinstance(last_24h.get("telemetry_decisions"), dict) else {}
    if not isinstance(decisions, dict):
        decisions = {}
    loose_decisions = last_24h.get("loose_edge_decisions") if isinstance(last_24h.get("loose_edge_decisions"), dict) else {}
    if not isinstance(loose_decisions, dict):
        loose_decisions = {}
    result["decisions"] = decisions
    result["loose_decisions"] = loose_decisions
    result["report_ok"] = True
    result["load_reason"] = "ok"
    return result


def edge_filter_allows(row: dict[str, Any], edge_filter: dict[str, Any]) -> tuple[bool, str, dict[str, Any]]:
    if not edge_filter.get("enabled"):
        return True, "edge_profile_filter_disabled", {}
    key = telemetry_profile_key(row)
    loose_key = loose_profile_key(row)
    meta = {
        "telemetry_profile_key": key,
        "loose_profile_key": loose_key,
        "edge_report_path": edge_filter.get("report_path"),
        "edge_report_generated_at": edge_filter.get("generated_at"),
        "edge_report_age_seconds": edge_filter.get("report_age_seconds"),
    }
    if not edge_filter.get("report_ok"):
        reason = f"edge_profile_report_unavailable:{edge_filter.get('load_reason')}"
        return bool(edge_filter.get("fail_open")), reason, meta
    decision = edge_filter.get("decisions", {}).get(key)
    if not isinstance(decision, dict):
        loose_decision = edge_filter.get("loose_decisions", {}).get(loose_key)
        if not isinstance(loose_decision, dict):
            return False, "edge_profile_no_match", meta
        action = str(loose_decision.get("action") or "insufficient_evidence")
        reasons = loose_decision.get("reasons") if isinstance(loose_decision.get("reasons"), list) else []
        meta["edge_export_action"] = action
        meta["edge_export_reasons"] = reasons
        meta["edge_decision_source"] = loose_decision.get("decision_source") or "loose_shadow_profile_postmortem"
        if action in set(edge_filter.get("allowed_actions") or []):
            return True, f"edge_profile_allowed_loose:{action}", meta
        return False, f"edge_profile_blocked_loose:{action}", meta
    action = str(decision.get("action") or "insufficient_evidence")
    reasons = decision.get("reasons") if isinstance(decision.get("reasons"), list) else []
    meta["edge_export_action"] = action
    meta["edge_export_reasons"] = reasons
    if action in set(edge_filter.get("allowed_actions") or []):
        return True, f"edge_profile_allowed:{action}", meta
    return False, f"edge_profile_blocked:{action}", meta


def diagnostic_sample(row: dict[str, Any], reason: str, **extra: Any) -> dict[str, Any]:
    sample = {
        "symbol": row.get("symbol"),
        "engine": row.get("engine"),
        "timeframe": row.get("timeframe"),
        "side": row.get("side"),
        "status": row.get("status"),
        "entry": row.get("entry"),
        "entry_type": row.get("entry_type"),
        "opened_at": row.get("opened_at"),
        "time": row.get("time"),
        "source_signal_created_at": row.get("source_signal_created_at"),
        "source_plan_hash": row.get("source_plan_hash"),
        "execution_identity": row.get("execution_identity"),
        "entry_timing_label": row.get("entry_timing_label"),
        "htf_1h_location_zone": row.get("htf_1h_location_zone"),
        "htf_1h_trade_alignment": row.get("htf_1h_trade_alignment"),
        "setup_entry_intent": row.get("setup_entry_intent"),
        "telemetry_profile_key": telemetry_profile_key(row),
        "reason": reason,
    }
    sample.update(extra)
    return sample


def main() -> int:
    settings = read_json(ROOT / "config" / "settings.json", {})
    mirror_cfg = settings.get("shadow_v4_mirror") if isinstance(settings.get("shadow_v4_mirror"), dict) else {}
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    events_path = Path(
        mirror_cfg.get("events_path")
        or runtime / "shadow_v4_mirror_events.jsonl"
    )
    queue_path = Path(
        mirror_cfg.get("queue_path")
        or runtime / "shadow_v4_mirror_queue.json"
    )
    max_lines = int(mirror_cfg.get("tail_lines") or 2000)
    grace = float(mirror_cfg.get("grace_seconds") or 15)
    shadow_only_timeframes = {
        str(value).lower().strip()
        for value in (mirror_cfg.get("shadow_only_timeframes") or [])
        if str(value).strip()
    }
    windows = settings.get("entry_window_seconds_by_timeframe") if isinstance(settings.get("entry_window_seconds_by_timeframe"), dict) else {}
    default_window = float(windows.get("default") or 180)

    now = datetime.now(timezone.utc)
    edge_filter = load_edge_filter(settings, mirror_cfg, now)
    rows = tail_jsonl(events_path, max_lines)
    selected: dict[str, dict[str, Any]] = {}
    stale = 0
    invalid = 0
    edge_skipped = 0
    edge_skip_reasons: dict[str, int] = {}
    edge_allowed = 0
    shadow_only_skipped = 0
    stale_samples: list[dict[str, Any]] = []
    edge_skipped_samples: list[dict[str, Any]] = []
    invalid_samples: list[dict[str, Any]] = []
    shadow_only_samples: list[dict[str, Any]] = []
    relaxed_lane_skipped = 0
    for row in rows:
        if row.get("event") != "shadow_opened":
            continue
        if str(row.get("shadow_lane") or "") == "relaxed_atr":
            # Relaxed arastirma hatti canliya tasinamaz (2026-07-10 sizinti fixi).
            relaxed_lane_skipped += 1
            continue
        symbol = str(row.get("symbol") or "").upper()
        side = str(row.get("side") or "").lower()
        timeframe = str(row.get("timeframe") or "").lower()
        if not symbol or side not in {"long", "short"} or not timeframe:
            invalid += 1
            if len(invalid_samples) < 20:
                invalid_samples.append(diagnostic_sample(row, "invalid_symbol_side_or_timeframe"))
            continue
        if timeframe in shadow_only_timeframes:
            shadow_only_skipped += 1
            if len(shadow_only_samples) < 20:
                shadow_only_samples.append(
                    diagnostic_sample(row, f"timeframe_shadow_only:{timeframe}")
                )
            continue
        event_time = (
            parse_time(row.get("opened_at"))
            or parse_time(row.get("time"))
            or parse_time(row.get("source_signal_created_at"))
        )
        if event_time is None:
            invalid += 1
            if len(invalid_samples) < 20:
                invalid_samples.append(diagnostic_sample(row, "invalid_event_time"))
            continue
        max_age = float(windows.get(timeframe) or default_window) + grace
        age = (now - event_time).total_seconds()
        if age < 0:
            age = 0
        if age > max_age:
            stale += 1
            if len(stale_samples) < 20:
                stale_samples.append(
                    diagnostic_sample(
                        row,
                        "stale_shadow_opened_event",
                        age_seconds=round(age, 3),
                        max_age_seconds=round(max_age, 3),
                    )
                )
            continue
        allowed, edge_reason, edge_meta = edge_filter_allows(row, edge_filter)
        if not allowed:
            edge_skipped += 1
            edge_skip_reasons[edge_reason] = edge_skip_reasons.get(edge_reason, 0) + 1
            if len(edge_skipped_samples) < 20:
                edge_skipped_samples.append(
                    diagnostic_sample(
                        row,
                        edge_reason,
                        edge_filter=edge_meta,
                    )
                )
            continue
        key = event_key(row)
        plan = event_to_plan(row)
        plan["mirror_event_age_seconds"] = round(age, 3)
        plan["mirror_queue_built_at"] = now.isoformat()
        plan["edge_profile_filter"] = {
            "enabled": bool(edge_filter.get("enabled")),
            "decision": edge_reason,
            **edge_meta,
        }
        edge_allowed += 1
        selected[key] = plan

    plans = list(selected.values())
    payload = {
        "schema_version": "shadow_v4_mirror_queue_v1",
        "updated_at": utc_now(),
        "source_path": str(events_path),
        "count": len(plans),
        "stale_skipped": stale,
        "invalid_skipped": invalid,
        "shadow_only_timeframes": sorted(shadow_only_timeframes),
        "shadow_only_skipped": shadow_only_skipped,
        "relaxed_lane_skipped": relaxed_lane_skipped,
        "edge_profile_filter": {
            "enabled": bool(edge_filter.get("enabled")),
            "report_ok": bool(edge_filter.get("report_ok")),
            "load_reason": edge_filter.get("load_reason"),
            "report_path": edge_filter.get("report_path"),
            "report_generated_at": edge_filter.get("generated_at"),
            "report_age_seconds": edge_filter.get("report_age_seconds"),
            "allowed_actions": edge_filter.get("allowed_actions"),
            "allowed": edge_allowed,
            "skipped": edge_skipped,
            "skip_reasons": edge_skip_reasons,
        },
        "diagnostic_samples": {
            "stale_skipped": stale_samples,
            "edge_skipped": edge_skipped_samples,
            "invalid_skipped": invalid_samples,
            "shadow_only_skipped": shadow_only_samples,
        },
        "tradeable_plans": plans,
        "plans": plans,
    }
    atomic_write(queue_path, payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
