from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .io_utils import read_json


TIME_KEYS = (
    "created_at",
    "updated_at",
    "signal_created_at",
    "source_signal_created_at",
    "generated_at",
    "closed_at",
)


def _parse_time(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if value > 10_000_000_000:
            value = value / 1000
        return datetime.fromtimestamp(value, timezone.utc)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    return None


def _deep_get_time(plan: dict[str, Any]) -> datetime | None:
    candidates: list[datetime] = []
    for key in TIME_KEYS:
        dt = _parse_time(plan.get(key))
        if dt:
            candidates.append(dt)
    source = plan.get("source_signal")
    if isinstance(source, dict):
        for key in TIME_KEYS:
            dt = _parse_time(source.get(key))
            if dt:
                candidates.append(dt)
        features = source.get("features")
        if isinstance(features, dict):
            for key in ("close_time", "open_time"):
                dt = _parse_time(features.get(key))
                if dt:
                    candidates.append(dt)
    return max(candidates) if candidates else None


def plan_hash(plan: dict[str, Any]) -> str:
    stable = {
        "symbol": plan.get("symbol"),
        "engine": plan.get("engine"),
        "timeframe": plan.get("timeframe"),
        "side": plan.get("side"),
        "state": plan.get("state"),
        "entry": plan.get("entry"),
        "stop": plan.get("stop"),
        "tp1": plan.get("tp1"),
        "tp2": plan.get("tp2"),
        "score": plan.get("score"),
        "confidence": plan.get("confidence"),
    }
    raw = json.dumps(stable, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def load_tradeable_plans(path: str | Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    payload = read_json(path, default={})
    if isinstance(payload, dict):
        if "tradeable_plans" in payload:
            plans = payload.get("tradeable_plans") or []
        else:
            plans = payload.get("plans") or payload.get("items") or []
        meta = {k: v for k, v in payload.items() if k not in {"tradeable_plans", "plans", "items"}}
    elif isinstance(payload, list):
        plans = payload
        meta = {}
    else:
        plans = []
        meta = {"invalid_payload_type": type(payload).__name__}

    clean: list[dict[str, Any]] = []
    for plan in plans:
        if not isinstance(plan, dict):
            continue
        if plan.get("tradeable") is False:
            continue
        item = dict(plan)
        source_time = _deep_get_time(item)
        item["_v3_plan_hash"] = plan_hash(item)
        item["_v3_source_time"] = source_time.isoformat() if source_time else None
        clean.append(item)
    return meta, clean


def plan_age_seconds(plan: dict[str, Any], now: datetime | None = None) -> float | None:
    dt = _parse_time(plan.get("_v3_source_time"))
    if not dt:
        return None
    now = now or datetime.now(timezone.utc)
    return max(0.0, (now - dt).total_seconds())
