#!/usr/bin/env python3
"""Send deduplicated Collector/V4/runtime health alerts to Telegram."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(os.getenv("TRADING_ROOT", "/srv/ai-server/trading"))
TELEGRAM_CONFIG = ROOT / "grid_lab/config/telegram.json"
STATE_PATH = ROOT / "maintenance/runtime/runtime_health_telegram_state.json"
BASIS_STATUS = ROOT / "research_lab/runtime/basis_forward_capture_status.json"
LIQUIDATION_STATUS = ROOT / "research_lab/runtime/liquidation_stabilization_forward_status.json"
COLLECTOR_URL = os.getenv("HEALTH_ALERT_COLLECTOR_URL", "http://127.0.0.1:8000/health")
V4_HEALTH_URL = os.getenv("HEALTH_ALERT_V4_HEALTH_URL", "http://127.0.0.1:8094/api/health")
V4_SNAPSHOT_URL = os.getenv("HEALTH_ALERT_V4_SNAPSHOT_URL", "http://127.0.0.1:8094/api/snapshot")
COLLECTOR_MAX_AGE_SECONDS = float(os.getenv("HEALTH_ALERT_COLLECTOR_MAX_AGE_SECONDS", "30"))
LIFECYCLE_MAX_AGE_SECONDS = float(os.getenv("HEALTH_ALERT_LIFECYCLE_MAX_AGE_SECONDS", "180"))
BASIS_MAX_AGE_SECONDS = float(os.getenv("HEALTH_ALERT_BASIS_MAX_AGE_SECONDS", "30"))
LIQUIDATION_MAX_AGE_SECONDS = float(os.getenv("HEALTH_ALERT_LIQUIDATION_MAX_AGE_SECONDS", "15"))
LIQUIDATION_OI_MAX_AGE_SECONDS = float(os.getenv("HEALTH_ALERT_LIQUIDATION_OI_MAX_AGE_SECONDS", "660"))
LIQUIDATION_COVERAGE_MAX_AGE_SECONDS = float(os.getenv("HEALTH_ALERT_LIQUIDATION_COVERAGE_MAX_AGE_SECONDS", "150"))
LIQUIDATION_COVERAGE_STARTUP_GRACE_SECONDS = float(os.getenv("HEALTH_ALERT_LIQUIDATION_COVERAGE_STARTUP_GRACE_SECONDS", "90"))
FAILURE_STREAK_REQUIRED = int(os.getenv("HEALTH_ALERT_FAILURE_STREAK_REQUIRED", "3"))
REMINDER_SECONDS = float(os.getenv("HEALTH_ALERT_REMINDER_SECONDS", "3600"))


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return default


def write_json_atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def fetch_json(url: str, timeout: float = 8.0) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": "trading-runtime-health/1"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("response_not_object")
    return payload


def parse_timestamp(value: Any) -> float | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def number(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def liquidation_issues(status: dict[str, Any], now: float) -> tuple[list[str], dict[str, Any]]:
    updated_at = parse_timestamp(status.get("updated_at"))
    status_age = None if updated_at is None else max(0.0, now - updated_at)
    websocket = status.get("websocket") if isinstance(status.get("websocket"), dict) else {}
    oi = status.get("open_interest") if isinstance(status.get("open_interest"), dict) else {}
    coverage = status.get("connection_coverage") if isinstance(status.get("connection_coverage"), dict) else {}
    reported_oi_age_ms = oi.get("last_success_age_ms")
    actual_oi_age = None
    if reported_oi_age_ms is not None and status_age is not None:
        actual_oi_age = number(reported_oi_age_ms, 999999999) / 1000 + status_age
    reported_coverage_age_ms = coverage.get("last_interval_age_ms")
    actual_coverage_age = None
    if reported_coverage_age_ms is not None and status_age is not None:
        actual_coverage_age = number(reported_coverage_age_ms, 999999999) / 1000 + status_age
    started_at_ms = number(status.get("started_at_ms"), 0.0)
    runtime_age = None if started_at_ms <= 0 else max(0.0, now - started_at_ms / 1000)
    evidence = {
        "connected": websocket.get("connected"),
        "status_age_seconds": None if status_age is None else round(status_age, 1),
        "oi_age_seconds": None if actual_oi_age is None else round(actual_oi_age, 1),
        "liquidation_records": websocket.get("records"),
        "oi_records": oi.get("records"),
        "reconnects": websocket.get("reconnects"),
        "coverage_active": coverage.get("active"),
        "coverage_records": coverage.get("records"),
        "coverage_age_seconds": None if actual_coverage_age is None else round(actual_coverage_age, 1),
        "errors": {"websocket": websocket.get("errors"), "oi": oi.get("errors")},
    }
    issues: list[str] = []
    if status.get("schema_version") != "LiquidationStabilizationForwardCaptureV1":
        issues.append("liquidation_status_schema_invalid")
    if status.get("runtime_authority") != "NONE":
        issues.append("liquidation_runtime_authority_changed")
    if status_age is None or status_age > LIQUIDATION_MAX_AGE_SECONDS:
        issues.append("liquidation_status_stale")
    if websocket.get("connected") is not True:
        issues.append("liquidation_websocket_disconnected")
    if actual_oi_age is None or actual_oi_age > LIQUIDATION_OI_MAX_AGE_SECONDS:
        issues.append("liquidation_oi_stale")
    if runtime_age is not None and runtime_age > LIQUIDATION_COVERAGE_STARTUP_GRACE_SECONDS:
        if coverage.get("active") is not True:
            issues.append("liquidation_coverage_inactive")
        if actual_coverage_age is None or actual_coverage_age > LIQUIDATION_COVERAGE_MAX_AGE_SECONDS:
            issues.append("liquidation_coverage_stale")
    return issues, evidence


def collect_issues(now: float | None = None) -> tuple[list[str], dict[str, Any]]:
    now = now or time.time()
    issues: list[str] = []
    evidence: dict[str, Any] = {}

    try:
        collector = fetch_json(COLLECTOR_URL)
        collector_age = number(collector.get("last_message_age_seconds"), 999999)
        evidence["collector"] = {
            "ok": collector.get("ok"),
            "connected": collector.get("connected"),
            "symbols": collector.get("symbols_count"),
            "streams": collector.get("streams_count"),
            "age_seconds": round(collector_age, 3),
        }
        if collector.get("ok") is not True:
            issues.append("collector_not_ok")
        if collector.get("connected") is not True:
            issues.append("collector_disconnected")
        if int(collector.get("symbols_count") or 0) <= 0 or int(collector.get("streams_count") or 0) <= 0:
            issues.append("collector_empty_universe")
        if collector_age > COLLECTOR_MAX_AGE_SECONDS:
            issues.append(f"collector_stale_{collector_age:.1f}s")
    except Exception as exc:
        issues.append(f"collector_unreachable_{type(exc).__name__}")
        evidence["collector"] = {"ok": False, "error": type(exc).__name__}

    try:
        v4_health = fetch_json(V4_HEALTH_URL)
        evidence["v4_health"] = {"ok": v4_health.get("ok"), "updated_at": v4_health.get("updated_at")}
        if v4_health.get("ok") is not True:
            issues.append("v4_not_ok")
    except Exception as exc:
        issues.append(f"v4_unreachable_{type(exc).__name__}")
        evidence["v4_health"] = {"ok": False, "error": type(exc).__name__}

    try:
        snapshot = fetch_json(V4_SNAPSHOT_URL)
        lifecycle = snapshot.get("lifecycle") if isinstance(snapshot.get("lifecycle"), dict) else {}
        exchange = lifecycle.get("exchange_status") if isinstance(lifecycle.get("exchange_status"), dict) else {}
        updated_at = parse_timestamp(lifecycle.get("lifecycle_report_updated_at"))
        lifecycle_age = None if updated_at is None else now - updated_at
        evidence["v4_snapshot"] = {
            "environment": snapshot.get("environment"),
            "mode": snapshot.get("mode"),
            "positions": len(snapshot.get("positions") or []),
            "orders": len(snapshot.get("open_orders") or []),
            "lifecycle_age_seconds": None if lifecycle_age is None else round(lifecycle_age, 1),
        }
        if snapshot.get("environment") != "binance_futures_demo":
            issues.append("v4_environment_changed")
        if lifecycle_age is None or lifecycle_age > LIFECYCLE_MAX_AGE_SECONDS:
            issues.append("v4_lifecycle_stale")
        for name in ("open_orders", "position_risk"):
            row = exchange.get(name) if isinstance(exchange.get(name), dict) else {}
            if row.get("ok") is not True:
                issues.append(f"v4_exchange_{name}_failed")
    except Exception as exc:
        issues.append(f"v4_snapshot_failed_{type(exc).__name__}")
        evidence["v4_snapshot"] = {"ok": False, "error": type(exc).__name__}

    basis = read_json(BASIS_STATUS, {})
    basis_updated = parse_timestamp(basis.get("updated_at"))
    basis_age = None if basis_updated is None else now - basis_updated
    connected = basis.get("connected") if isinstance(basis.get("connected"), dict) else {}
    last_capture = basis.get("last_capture") if isinstance(basis.get("last_capture"), dict) else {}
    evidence["basis"] = {
        "connected": connected,
        "age_seconds": None if basis_age is None else round(basis_age, 1),
        "eligible": last_capture.get("symbols_eligible"),
        "ineligible": last_capture.get("symbols_ineligible"),
    }
    if basis_age is None or basis_age > BASIS_MAX_AGE_SECONDS:
        issues.append("basis_status_stale")
    if connected.get("spot") is not True or connected.get("perpetual") is not True:
        issues.append("basis_disconnected")

    liquidation = read_json(LIQUIDATION_STATUS, {})
    liquidation_problem, liquidation_evidence = liquidation_issues(liquidation, now)
    issues.extend(liquidation_problem)
    evidence["liquidation"] = liquidation_evidence

    return sorted(set(issues)), evidence


def issue_fingerprint(issues: list[str]) -> str:
    return hashlib.sha256("\n".join(issues).encode("utf-8")).hexdigest()[:16]


def telegram_send(config: dict[str, Any], text: str) -> dict[str, Any]:
    data = urllib.parse.urlencode({
        "chat_id": config["chat_id"],
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode()
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{config['token']}/sendMessage", data=data
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return {"ok": bool(payload.get("ok")), "message_id": (payload.get("result") or {}).get("message_id")}


def alert_message(issues: list[str], evidence: dict[str, Any], reminder: bool) -> str:
    collector = evidence.get("collector") or {}
    snapshot = evidence.get("v4_snapshot") or {}
    liquidation = evidence.get("liquidation") or {}
    title = "⏰ <b>TRADING SAĞLIK HATIRLATMASI</b>" if reminder else "🔴 <b>TRADING SAĞLIK ALARMI</b>"
    lines = [title, "TrueNAS runtime bağlantı veya veri sağlığı bozuldu.", ""]
    lines.extend(f"• <code>{html.escape(issue)}</code>" for issue in issues)
    lines.extend([
        "",
        f"Collector: bağlı={collector.get('connected')} · sembol={collector.get('symbols')} · akış={collector.get('streams')} · yaş={collector.get('age_seconds')}s",
        f"V4: {html.escape(str(snapshot.get('environment') or '-'))} · pozisyon={snapshot.get('positions')} · emir={snapshot.get('orders')} · lifecycle yaş={snapshot.get('lifecycle_age_seconds')}s",
        f"Liquidation/OI: bağlı={liquidation.get('connected')} · durum yaşı={liquidation.get('status_age_seconds')}s · OI yaşı={liquidation.get('oi_age_seconds')}s · coverage yaşı={liquidation.get('coverage_age_seconds')}s",
        "<i>Üç ardışık kontrolde doğrulandı. Otomatik emir veya ayar değişikliği yapılmadı.</i>",
    ])
    return "\n".join(lines)


def recovery_message(evidence: dict[str, Any]) -> str:
    collector = evidence.get("collector") or {}
    snapshot = evidence.get("v4_snapshot") or {}
    liquidation = evidence.get("liquidation") or {}
    return "\n".join([
        "🟢 <b>TRADING SAĞLIĞI NORMALE DÖNDÜ</b>",
        f"Collector bağlı · {collector.get('symbols')} sembol / {collector.get('streams')} akış · veri yaşı {collector.get('age_seconds')}s",
        f"V4 {html.escape(str(snapshot.get('environment') or '-'))} · pozisyon={snapshot.get('positions')} · emir={snapshot.get('orders')}",
        f"Liquidation/OI bağlı={liquidation.get('connected')} · OI yaşı={liquidation.get('oi_age_seconds')}s · coverage yaşı={liquidation.get('coverage_age_seconds')}s",
    ])


def run(*, now: float | None = None, test_message: bool = False, dry_run: bool = False) -> dict[str, Any]:
    now = now or time.time()
    telegram = read_json(TELEGRAM_CONFIG, {})
    if not telegram.get("token") or not telegram.get("chat_id"):
        return {"status": "error", "reason": "telegram_config_missing"}
    if test_message:
        text = "✅ <b>TRUENAS TRADING SAĞLIK İZLEYİCİ AKTİF</b>\nCollector ve V4 bağlantı alarmları Telegram'a bağlandı."
        if dry_run:
            return {"status": "dry_run", "message": text}
        return {"status": "test_sent", "telegram": telegram_send(telegram, text)}

    issues, evidence = collect_issues(now)
    state = read_json(STATE_PATH, {})
    streak = int(state.get("failure_streak") or 0)
    active = bool(state.get("active_alert"))
    last_alert_at = number(state.get("last_alert_at"), 0)
    previous_fingerprint = str(state.get("issue_fingerprint") or "")
    sent: dict[str, Any] | None = None
    event = "none"

    if issues:
        streak += 1
        fingerprint = issue_fingerprint(issues)
        reminder = active and now - last_alert_at >= REMINDER_SECONDS
        should_alert = streak >= FAILURE_STREAK_REQUIRED and (
            not active or fingerprint != previous_fingerprint or reminder
        )
        if should_alert:
            event = "reminder" if reminder and fingerprint == previous_fingerprint else "alert"
            if not dry_run:
                sent = telegram_send(telegram, alert_message(issues, evidence, event == "reminder"))
                if sent.get("ok"):
                    active = True
                    last_alert_at = now
                    previous_fingerprint = fingerprint
        status = "pending_failure_confirmation" if streak < FAILURE_STREAK_REQUIRED else "degraded"
    else:
        fingerprint = ""
        status = "healthy"
        streak = 0
        if active:
            event = "recovery"
            if not dry_run:
                sent = telegram_send(telegram, recovery_message(evidence))
                if sent.get("ok"):
                    active = False
                    last_alert_at = now
                    previous_fingerprint = ""

    new_state = {
        "schema_version": "runtime_health_telegram_state_v1",
        "updated_at": datetime.fromtimestamp(now, timezone.utc).isoformat(),
        "status": status,
        "failure_streak": streak,
        "active_alert": active,
        "last_alert_at": last_alert_at or None,
        "issue_fingerprint": previous_fingerprint,
        "issues": issues,
        "evidence": evidence,
        "last_event": event,
        "telegram": sent,
    }
    if not dry_run:
        write_json_atomic(STATE_PATH, new_state)
    return new_state


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-message", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        result = run(test_message=args.test_message, dry_run=args.dry_run)
    except Exception as exc:
        result = {"status": "error", "reason": f"{type(exc).__name__}:{exc}"}
    print(json.dumps(result, ensure_ascii=False))
    return 1 if result.get("status") == "error" else 0


if __name__ == "__main__":
    raise SystemExit(main())
