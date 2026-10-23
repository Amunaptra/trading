from __future__ import annotations

import importlib.util
import json
import tempfile
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "send_runtime_health_telegram_once.py"
SPEC = importlib.util.spec_from_file_location("runtime_health_telegram", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_issue_fingerprint_is_order_stable_after_collection_sorting() -> None:
    left = MODULE.issue_fingerprint(sorted(["v4_not_ok", "collector_disconnected"]))
    right = MODULE.issue_fingerprint(sorted(["collector_disconnected", "v4_not_ok"]))
    assert left == right


def test_parse_timestamp_accepts_zulu_and_rejects_invalid() -> None:
    assert MODULE.parse_timestamp("2026-09-02T10:00:00Z") is not None
    assert MODULE.parse_timestamp("invalid") is None


def test_liquidation_health_requires_connection_and_fresh_oi() -> None:
    now = 1_788_384_900.0
    status = {
        "schema_version": "LiquidationStabilizationForwardCaptureV1",
        "runtime_authority": "NONE",
        "updated_at": "2026-09-02T21:35:00+00:00",
        "started_at_ms": 1_788_384_000_000,
        "websocket": {"connected": True, "records": 0, "reconnects": 0, "errors": 0},
        "open_interest": {"last_success_age_ms": 10_000, "records": 4, "errors": 0},
        "connection_coverage": {"active": True, "records": 4, "last_interval_age_ms": 5_000},
    }
    issues, evidence = MODULE.liquidation_issues(status, now)
    assert issues == []
    assert evidence["connected"] is True
    status["websocket"]["connected"] = False
    issues, _ = MODULE.liquidation_issues(status, now)
    assert "liquidation_websocket_disconnected" in issues


def test_liquidation_health_detects_stale_coverage_after_startup_grace() -> None:
    now = 1_788_384_900.0
    status = {
        "schema_version": "LiquidationStabilizationForwardCaptureV1",
        "runtime_authority": "NONE",
        "updated_at": "2026-09-02T21:35:00+00:00",
        "started_at_ms": 1_788_384_000_000,
        "websocket": {"connected": True, "records": 0, "reconnects": 0, "errors": 0},
        "open_interest": {"last_success_age_ms": 10_000, "records": 4, "errors": 0},
        "connection_coverage": {"active": True, "records": 1, "last_interval_age_ms": 200_000},
    }
    issues, evidence = MODULE.liquidation_issues(status, now)
    assert "liquidation_coverage_stale" in issues
    assert evidence["coverage_records"] == 1


def test_alert_message_contains_evidence_without_credentials() -> None:
    message = MODULE.alert_message(
        ["collector_disconnected"],
        {
            "collector": {"connected": False, "symbols": 90, "streams": 360, "age_seconds": 40},
            "v4_snapshot": {"environment": "binance_futures_demo", "positions": 0, "orders": 0, "lifecycle_age_seconds": 10},
        },
        False,
    )
    assert "collector_disconnected" in message
    assert "90" in message
    assert "token" not in message.lower()


def test_three_failures_alert_once_then_recovery_once() -> None:
    original = {
        "config": MODULE.TELEGRAM_CONFIG,
        "state": MODULE.STATE_PATH,
        "collect": MODULE.collect_issues,
        "send": MODULE.telegram_send,
    }
    messages: list[str] = []
    evidence = {
        "collector": {"connected": False, "symbols": 0, "streams": 0, "age_seconds": 60},
        "v4_snapshot": {"environment": "binance_futures_demo", "positions": 0, "orders": 0, "lifecycle_age_seconds": 10},
    }
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            MODULE.TELEGRAM_CONFIG = root / "telegram.json"
            MODULE.STATE_PATH = root / "state.json"
            MODULE.TELEGRAM_CONFIG.write_text(json.dumps({"token": "test", "chat_id": "1"}))
            MODULE.collect_issues = lambda now=None: (["collector_disconnected"], evidence)
            MODULE.telegram_send = lambda config, text: messages.append(text) or {"ok": True, "message_id": len(messages)}

            assert MODULE.run(now=100)["status"] == "pending_failure_confirmation"
            assert MODULE.run(now=101)["status"] == "pending_failure_confirmation"
            assert MODULE.run(now=102)["active_alert"] is True
            assert len(messages) == 1

            MODULE.collect_issues = lambda now=None: ([], evidence)
            recovered = MODULE.run(now=103)
            assert recovered["active_alert"] is False
            assert recovered["last_event"] == "recovery"
            assert len(messages) == 2
    finally:
        MODULE.TELEGRAM_CONFIG = original["config"]
        MODULE.STATE_PATH = original["state"]
        MODULE.collect_issues = original["collect"]
        MODULE.telegram_send = original["send"]
