#!/usr/bin/env python3
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
TELEMETRY = ROOT / "runtime" / "chain_telemetry.jsonl"
REPORTS = ROOT / "reports"
LATEST = REPORTS / "chain_latency_report_latest.json"


def parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    text = str(value)
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except Exception:
        return None


def read_events(limit: int = 5000) -> list[dict[str, Any]]:
    if not TELEMETRY.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        lines = TELEMETRY.read_text(encoding="utf-8").splitlines()
    except Exception:
        return []
    for line in lines[-limit:]:
        try:
            row = json.loads(line)
        except Exception:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def duration_ms(a: dict[str, Any] | None, b: dict[str, Any] | None) -> int | None:
    if not a or not b:
        return None
    ma = a.get("monotonic_ns")
    mb = b.get("monotonic_ns")
    try:
        if ma is not None and mb is not None:
            return int((int(mb) - int(ma)) / 1_000_000)
    except Exception:
        pass
    ta = parse_ts(a.get("utc_ts"))
    tb = parse_ts(b.get("utc_ts"))
    if ta and tb:
        return int((tb - ta).total_seconds() * 1000)
    return None


def first(events: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    return next((row for row in events if row.get("event") == name), None)


def last(events: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    for row in reversed(events):
        if row.get("event") == name:
            return row
    return None


def summarize_chain(chain_id: str, events: list[dict[str, Any]]) -> dict[str, Any]:
    events = sorted(events, key=lambda row: int(row.get("monotonic_ns") or 0))
    submit_called = first(events, "submit_called")
    submit_response = first(events, "submit_response_received")
    position_seen = first(events, "position_seen")
    protection_needed = first(events, "protection_needed")
    protection_response = first(events, "protection_submit_response")
    protected_open = first(events, "protected_open_confirmed")
    emergency_start = first(events, "emergency_started")
    emergency_finish = last(events, "emergency_finished")
    symbols = sorted({str(row.get("symbol")) for row in events if row.get("symbol")})
    return {
        "chain_id": chain_id,
        "symbols": symbols,
        "event_count": len(events),
        "first_utc_ts": events[0].get("utc_ts") if events else None,
        "last_utc_ts": events[-1].get("utc_ts") if events else None,
        "durations_ms": {
            "submit_called_to_response": duration_ms(submit_called, submit_response),
            "submit_response_to_position_seen": duration_ms(submit_response, position_seen),
            "position_seen_to_protection_needed": duration_ms(position_seen, protection_needed),
            "protection_needed_to_response": duration_ms(protection_needed, protection_response),
            "position_seen_to_protected_open": duration_ms(position_seen, protected_open),
            "emergency_started_to_finished": duration_ms(emergency_start, emergency_finish),
        },
        "events": [
            {
                "event": row.get("event"),
                "utc_ts": row.get("utc_ts"),
                "symbol": row.get("symbol"),
                "producer": row.get("producer"),
                "extra": row.get("extra") or {},
            }
            for row in events
        ],
    }


def main() -> int:
    events = read_events()
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    unassigned: list[dict[str, Any]] = []
    for row in events:
        chain_id = row.get("chain_id")
        if chain_id and not str(chain_id).startswith("chain_"):
            grouped[str(chain_id)].append(row)
        else:
            unassigned.append(row)

    chains = [summarize_chain(chain_id, rows) for chain_id, rows in grouped.items()]
    chains.sort(key=lambda row: str(row.get("last_utc_ts") or ""), reverse=True)
    payload = {
        "schema_version": "execution_v4_chain_latency_report_v1",
        "source_layer": "execution_layer_v4",
        "producer": "build_chain_latency_report.py",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_path": str(TELEMETRY),
        "event_count": len(events),
        "chain_count": len(chains),
        "unassigned_event_count": len(unassigned),
        "chains": chains[:200],
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    LATEST.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    stamped = REPORTS / f"chain_latency_report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.json"
    stamped.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "out": str(LATEST), "event_count": len(events), "chain_count": len(chains)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
