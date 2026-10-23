#!/usr/bin/env python3
"""Send deduplicated V2 neutral-grid regime deterioration alerts."""
from __future__ import annotations

import argparse
import copy
import html
import json
import math
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


LAB = Path("/srv/ai-server/trading/grid_lab")
TRACKING = LAB / "runtime" / "grid_tracking_v2.json"
CANDIDATES = LAB / "runtime" / "grid_candidates_v2.json"
ALERT_STATE = LAB / "runtime" / "grid_v2_regime_alert_state.json"
ALERT_CONFIG = LAB / "config" / "grid_v2_regime_alert.json"
TELEGRAM_CONFIG = LAB / "config" / "telegram.json"


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json_atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def parse_time(value: Any) -> float | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def finite(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
        return number if math.isfinite(number) else default
    except (TypeError, ValueError):
        return default


def direction_for(record: dict[str, Any], position: float) -> str:
    reason = str(record.get("candidate_reason") or "")
    evidence = record.get("candidate_evidence") if isinstance(record.get("candidate_evidence"), dict) else {}
    if reason.endswith("_long"):
        return "up"
    if reason.endswith("_short"):
        return "down"
    slope = finite(evidence.get("slope_pct"))
    if slope:
        return "up" if slope > 0 else "down"
    breakout = " ".join(str(value) for value in (
        list(evidence.get("breakout_flags") or [])
        + [evidence.get("breakout_15m"), evidence.get("breakout_1h")]
    )).lower()
    if "up" in breakout:
        return "up"
    if "down" in breakout:
        return "down"
    evidence_position = evidence.get("position")
    if evidence_position is not None:
        return "up" if finite(evidence_position, 0.5) >= 0.5 else "down"
    return "up" if position >= 0.5 else "down"


def starts_with_any(value: str, prefixes: list[str]) -> bool:
    return any(value.startswith(prefix) for prefix in prefixes)


def evaluate_record(
    record: dict[str, Any], previous: dict[str, Any], config: dict[str, Any], now: float,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    symbol = str(record.get("symbol") or "").upper()
    low = finite(record.get("band_low"))
    high = finite(record.get("band_high"))
    mark = finite(record.get("mark_price"))
    if not symbol or low <= 0 or high <= low or mark <= 0:
        return previous, None
    position = (mark - low) / (high - low)
    direction = direction_for(record, position)
    reason = str(record.get("candidate_reason") or "")
    confirmed = record.get("candidate_status") == "blocked" and starts_with_any(
        reason, list(config["confirmed_reason_prefixes"]),
    )
    candidate_watch = record.get("candidate_status") == "blocked" and starts_with_any(
        reason, list(config["watch_reason_prefixes"]),
    )
    pressure = "up" if position >= float(config["band_watch_high"]) else (
        "down" if position <= float(config["band_watch_low"]) else None
    )
    consecutive = int(previous.get("pressure_consecutive") or 0) + 1 if pressure and pressure == previous.get("pressure_direction") else (1 if pressure else 0)
    level = "confirmed" if confirmed else (
        "watch" if candidate_watch or consecutive >= int(config["pressure_consecutive_samples"]) else None
    )
    trigger = reason if confirmed or candidate_watch else (f"band_pressure_{pressure}" if level else None)
    if pressure:
        direction = pressure
    active = previous.get("active_alert") if isinstance(previous.get("active_alert"), dict) else None
    event: dict[str, Any] | None = None
    fingerprint = f"{level}|{direction}|{trigger}" if level else None
    if level:
        repeat_due = bool(active and active.get("fingerprint") == fingerprint and now - finite(active.get("sent_at")) >= float(config["repeat_alert_seconds"]))
        if not active or active.get("fingerprint") != fingerprint or repeat_due:
            event = {"kind": level, "symbol": symbol, "direction": direction, "trigger": trigger}
            active = {"fingerprint": fingerprint, "level": level, "direction": direction, "trigger": trigger, "sent_at": now}
    elif active and float(config["band_clear_low"]) <= position <= float(config["band_clear_high"]) and record.get("candidate_status") == "eligible":
        event = {"kind": "recovered", "symbol": symbol, "direction": active.get("direction"), "trigger": "range_structure_recovered"}
        active = None
    stop = finite(record.get("stop_upper")) if direction == "up" else finite(record.get("stop_lower"))
    stop_distance_pct = ((stop - mark) / mark * 100.0) if direction == "up" else ((mark - stop) / mark * 100.0)
    next_state = {
        "symbol": symbol,
        "observed_at": datetime.fromtimestamp(now, timezone.utc).isoformat(),
        "pressure_direction": pressure,
        "pressure_consecutive": consecutive,
        "band_position": round(position, 6),
        "candidate_status": record.get("candidate_status"),
        "candidate_reason": reason,
        "mark_price": mark,
        "total_net_pnl_usdt": finite(record.get("total_net_pnl_usdt")),
        "mfe_total_pnl_usdt": finite(record.get("mfe_total_pnl_usdt")),
        "mae_total_pnl_usdt": finite(record.get("mae_total_pnl_usdt")),
        "stop_distance_pct": round(max(0.0, stop_distance_pct), 4),
        "active_alert": active,
    }
    if event:
        event["evidence"] = {key: next_state[key] for key in (
            "band_position", "candidate_status", "candidate_reason", "mark_price",
            "total_net_pnl_usdt", "mfe_total_pnl_usdt", "mae_total_pnl_usdt", "stop_distance_pct",
        )}
    return next_state, event


def build_message(events: list[dict[str, Any]]) -> str:
    lines = ["⚠️ <b>GRID V2 — REJİM UYARISI</b>"]
    for event in events:
        evidence = event["evidence"]
        direction = "YUKARI / LONG trend riski" if event.get("direction") == "up" else "AŞAĞI / SHORT trend riski"
        if event["kind"] == "confirmed":
            title = "🔴 NEUTRAL YAPI BOZULDU"
        elif event["kind"] == "recovered":
            title = "🟢 RANGE YAPISI GERİ GELDİ"
        else:
            title = "🟡 ERKEN BASKI UYARISI"
        lines.extend([
            "──────────────────",
            f"{title} · <b>{html.escape(event['symbol'])}</b>",
            f"Yön: <b>{direction}</b>",
            f"Kanıt: <code>{html.escape(str(event.get('trigger') or '-'))}</code>",
            f"Band konumu: <b>%{finite(evidence.get('band_position')) * 100:.1f}</b> · stopa mesafe <b>%{finite(evidence.get('stop_distance_pct')):.2f}</b>",
            f"Net: <b>{finite(evidence.get('total_net_pnl_usdt')):+.4f} USDT</b> · MFE/MAE {finite(evidence.get('mfe_total_pnl_usdt')):+.3f}/{finite(evidence.get('mae_total_pnl_usdt')):+.3f}",
        ])
    lines.extend([
        "──────────────────",
        "<i>Bu erken risk mesajıdır. Otomatik çıkış veya Binance emri gönderilmedi; kâr koruma/manuel çıkış değerlendirmesi operatöre aittir.</i>",
    ])
    return "\n".join(lines)


def telegram_send(config: dict[str, Any], text: str) -> bool:
    data = urllib.parse.urlencode({
        "chat_id": config["chat_id"], "text": text, "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode()
    request = urllib.request.Request(f"https://api.telegram.org/bot{config['token']}/sendMessage", data=data)
    with urllib.request.urlopen(request, timeout=20) as response:
        return bool(json.loads(response.read().decode("utf-8")).get("ok"))


def run(dry_run: bool = False, now: float | None = None) -> dict[str, Any]:
    now = now or time.time()
    config = read_json(ALERT_CONFIG, {})
    tracking = read_json(TRACKING, {})
    candidates = read_json(CANDIDATES, {})
    updated_at = parse_time(tracking.get("updated_at"))
    if tracking.get("candidate_source") != "grid_candidates_v2":
        return {"status": "skip", "reason": "not_v2_candidate_source"}
    if updated_at is None or now - updated_at > float(config.get("tracking_stale_seconds", 120)):
        return {"status": "skip", "reason": "tracking_stale", "age_seconds": None if updated_at is None else round(now - updated_at, 1)}
    previous = read_json(ALERT_STATE, {"schema_version": "grid_v2_regime_alert_state_v1", "symbols": {}})
    candidate_state = copy.deepcopy(previous)
    candidate_state["schema_version"] = "grid_v2_regime_alert_state_v1"
    candidate_state["updated_at"] = datetime.fromtimestamp(now, timezone.utc).isoformat()
    symbols: dict[str, Any] = {}
    events: list[dict[str, Any]] = []
    candidate_by_symbol = {
        str(row.get("symbol") or "").upper(): row for row in candidates.get("candidates") or []
    }
    for record in tracking.get("active") or []:
        symbol = str(record.get("symbol") or "").upper()
        observed_record = dict(record)
        candidate = candidate_by_symbol.get(symbol) or {}
        observed_record["candidate_evidence"] = candidate.get("evidence") or {}
        next_symbol, event = evaluate_record(observed_record, (previous.get("symbols") or {}).get(symbol, {}), config, now)
        symbols[symbol] = next_symbol
        if event:
            events.append(event)
    candidate_state["symbols"] = symbols
    candidate_state["last_run"] = {"active_count": len(symbols), "event_count": len(events), "events": events}
    if dry_run:
        return {"status": "dry_run", "active_count": len(symbols), "events": events, "message": build_message(events) if events else None}
    if events:
        telegram = read_json(TELEGRAM_CONFIG, {})
        if not telegram.get("token") or not telegram.get("chat_id"):
            return {"status": "error", "reason": "telegram_config_missing", "events": events}
        if not telegram_send(telegram, build_message(events)):
            return {"status": "error", "reason": "telegram_send_failed", "events": events}
    write_json_atomic(ALERT_STATE, candidate_state)
    return {"status": "sent" if events else "ok_no_alert", "active_count": len(symbols), "events": events}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    result = run(dry_run=args.dry_run)
    print(json.dumps(result, ensure_ascii=False))
    return 1 if result.get("status") == "error" else 0


if __name__ == "__main__":
    raise SystemExit(main())
