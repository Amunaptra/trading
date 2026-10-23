"""Causal, read-only context inputs for CPC entry-quality telemetry.

The open-risk history starts when this sidecar is enabled; it is never
backfilled from a later position snapshot.  Closed trades are admitted only
when their V4 receipt timestamp was known by the candidate knowledge cutoff.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import time
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Mapping


POSITIONS_PATH = Path("execution_layer_v4/runtime/positions_state.json")
CLOSED_TRADES_PATH = Path("execution_layer_v4/runtime/closed_trades.jsonl")
RISK_HISTORY_PATH = Path(
    "data_lake/research/cpc_entry_quality_forward/portfolio_risk_snapshots.json"
)
RISK_HISTORY_SCHEMA = "CPCEntryQualityPortfolioRiskHistoryV1"
MAX_RISK_SNAPSHOTS = 2_160
MAX_ACTIVE_POSITIONS = 64
MAX_CLOSED_TRADES = 512
MAX_RISK_SNAPSHOT_AGE_MS = 180_000
MAX_TAIL_BYTES = 8 * 1024 * 1024
MAX_TAIL_LINES = 8_192


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _iso_ms(value: Any) -> int:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("missing_iso_timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timezone_required")
    return int(parsed.timestamp() * 1_000)


def _positive_decimal(value: Any, field: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid_{field}") from exc
    if not number.is_finite() or number <= 0:
        raise ValueError(f"invalid_{field}")
    return number


def _nonzero_decimal(value: Any, field: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid_{field}") from exc
    if not number.is_finite() or number == 0:
        raise ValueError(f"invalid_{field}")
    return number


def _atomic_write_json(path: Path, value: Mapping[str, Any]) -> None:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8") + b"\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    try:
        temporary.write_bytes(payload)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _stable_bytes(path: Path) -> bytes:
    first = path.read_bytes()
    second = path.read_bytes()
    if first != second:
        raise RuntimeError(f"unstable_source:{path.name}")
    return first


def _position_risk(row: Mapping[str, Any]) -> dict[str, Any]:
    position = row.get("position")
    plan = row.get("plan_snapshot")
    if not isinstance(position, Mapping) or not isinstance(plan, Mapping):
        raise ValueError("open_position_missing_plan_geometry")
    symbol, side = row.get("symbol"), row.get("side")
    if not isinstance(symbol, str) or not symbol or side not in {"long", "short"}:
        raise ValueError("invalid_open_position_identity")
    quantity = abs(_nonzero_decimal(position.get("positionAmt"), "position_quantity"))
    entry = _positive_decimal(plan.get("entry"), "plan_entry")
    initial_stop = _positive_decimal(plan.get("initial_stop"), "initial_stop")
    risk = abs(entry - initial_stop) * quantity
    if not risk.is_finite() or risk <= 0:
        raise ValueError("invalid_initial_risk")
    return {
        "symbol": symbol,
        "side": side,
        "risk_usdt": format(risk, "f"),
    }


def capture_portfolio_risk_snapshot(
    root: Path, *, captured_at_ms: int | None = None
) -> dict[str, Any]:
    """Append one bounded risk snapshot without touching runtime state."""
    root = Path(root).resolve()
    source = root / POSITIONS_PATH
    if not source.is_file():
        return {"status": "MISSING", "reason": "positions_state_missing"}
    captured_at_ms = (
        time.time_ns() // 1_000_000 if captured_at_ms is None else int(captured_at_ms)
    )
    raw = _stable_bytes(source)
    document = json.loads(raw)
    if not isinstance(document, Mapping):
        raise ValueError("positions_state_not_object")
    observed_at_ms = _iso_ms(document.get("generated_at"))
    if observed_at_ms > captured_at_ms:
        raise ValueError("positions_state_from_future")
    raw_positions = document.get("positions")
    if not isinstance(raw_positions, list) or len(raw_positions) > MAX_ACTIVE_POSITIONS:
        raise ValueError("positions_state_out_of_bounds")
    open_rows = [row for row in raw_positions if isinstance(row, Mapping)
                 and row.get("position_open") is True]
    declared = document.get("open_position_count")
    if type(declared) is not int or declared != len(open_rows):
        raise ValueError("open_position_count_mismatch")
    positions = [_position_risk(row) for row in open_rows]
    positions.sort(key=lambda row: (row["symbol"], row["side"]))
    snapshot = {
        "observed_at_ms": observed_at_ms,
        "captured_at_ms": captured_at_ms,
        "source_sha256": _sha256(raw),
        "positions": positions,
    }

    history_path = root / RISK_HISTORY_PATH
    history: dict[str, Any] = {
        "schema_version": RISK_HISTORY_SCHEMA,
        "snapshots": [],
    }
    if history_path.is_file():
        loaded = json.loads(_stable_bytes(history_path))
        if not isinstance(loaded, dict) or loaded.get("schema_version") != RISK_HISTORY_SCHEMA \
                or not isinstance(loaded.get("snapshots"), list):
            raise ValueError("invalid_portfolio_risk_history")
        history = loaded
    snapshots = history["snapshots"]
    identity = (observed_at_ms, snapshot["source_sha256"])
    if not any((row.get("observed_at_ms"), row.get("source_sha256")) == identity
               for row in snapshots if isinstance(row, Mapping)):
        snapshots.append(snapshot)
        snapshots.sort(key=lambda row: (int(row["captured_at_ms"]),
                                        int(row["observed_at_ms"])))
        history["snapshots"] = snapshots[-MAX_RISK_SNAPSHOTS:]
        _atomic_write_json(history_path, history)
    return {
        "status": "OK",
        "observed_at_ms": observed_at_ms,
        "captured_at_ms": captured_at_ms,
        "position_count": len(positions),
        "source_sha256": snapshot["source_sha256"],
    }


def select_active_positions(
    root: Path, *, as_of_ms: int
) -> tuple[list[dict[str, Any]] | None, str]:
    """Select only a snapshot captured and observed before candidate knowledge."""
    path = Path(root).resolve() / RISK_HISTORY_PATH
    if not path.is_file():
        return None, "missing:forward_portfolio_risk_history"
    raw = _stable_bytes(path)
    history = json.loads(raw)
    if not isinstance(history, Mapping) or history.get("schema_version") != RISK_HISTORY_SCHEMA:
        raise ValueError("invalid_portfolio_risk_history")
    rows = history.get("snapshots")
    if not isinstance(rows, list) or len(rows) > MAX_RISK_SNAPSHOTS:
        raise ValueError("portfolio_risk_history_out_of_bounds")
    eligible = [row for row in rows if isinstance(row, Mapping)
                and int(row.get("captured_at_ms", as_of_ms + 1)) <= as_of_ms
                and int(row.get("observed_at_ms", as_of_ms + 1)) <= as_of_ms]
    if not eligible:
        return None, "missing:no_causal_portfolio_risk_snapshot"
    selected = max(eligible, key=lambda row: (int(row["observed_at_ms"]),
                                              int(row["captured_at_ms"])))
    age_ms = as_of_ms - int(selected["observed_at_ms"])
    if age_ms > MAX_RISK_SNAPSHOT_AGE_MS:
        return None, f"stale:portfolio_risk_snapshot:{age_ms}ms"
    positions = selected.get("positions")
    if not isinstance(positions, list) or len(positions) > MAX_ACTIVE_POSITIONS:
        raise ValueError("invalid_selected_portfolio_risk_snapshot")
    return [dict(row) for row in positions], (
        f"portfolio-risk-history:{selected['source_sha256']}:{selected['observed_at_ms']}"
    )


def _bounded_tail(path: Path) -> bytes:
    if not path.is_file():
        raise FileNotFoundError(path)
    size = path.stat().st_size
    with path.open("rb") as handle:
        start = max(0, size - MAX_TAIL_BYTES)
        handle.seek(start)
        if start:
            handle.readline()
        lines = handle.readlines()[-MAX_TAIL_LINES:]
    return b"".join(lines)


def _is_cpc_trade(row: Mapping[str, Any]) -> bool:
    return (row.get("source_signal") == "cpc_trade_intent"
            or str(row.get("engine") or "").startswith("cpc_")
            or str(row.get("strategy_source") or "").startswith(
                "coordinated_participation_continuation"))


def receipt_aware_closed_trades(
    root: Path, *, decision_time: int, as_of_ms: int
) -> tuple[list[dict[str, Any]] | None, str]:
    """Project CPC closes known by ``as_of_ms`` and closed by decision time."""
    path = Path(root).resolve() / CLOSED_TRADES_PATH
    if not path.is_file():
        return None, "missing:closed_trades_jsonl"
    raw = _bounded_tail(path)
    by_id: dict[str, tuple[dict[str, Any], bytes]] = {}
    for line in raw.splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, Mapping) or not _is_cpc_trade(row):
            continue
        receipt_ms = _iso_ms(row.get("generated_at"))
        closed_at_ms = _iso_ms(row.get("closed_at"))
        if receipt_ms > as_of_ms or closed_at_ms > decision_time:
            continue
        trade_id, side, outcome = row.get("id"), row.get("side"), row.get("outcome")
        if not isinstance(trade_id, str) or not trade_id or side not in {"long", "short"} \
                or not isinstance(outcome, str) or not outcome:
            raise ValueError("invalid_closed_trade_identity")
        normalized = {
            "id": trade_id,
            "side": side,
            "closed_at_ms": closed_at_ms,
            "outcome": outcome,
        }
        identity = json.dumps(normalized, sort_keys=True).encode("utf-8")
        previous = by_id.get(trade_id)
        if previous is not None and previous[1] != identity:
            raise RuntimeError(f"conflicting_closed_trade:{trade_id}")
        by_id[trade_id] = (normalized, identity)
    rows = [item[0] for item in by_id.values()]
    rows.sort(key=lambda row: (row["closed_at_ms"], row["id"]))
    return rows[-MAX_CLOSED_TRADES:], (
        f"closed-trades-receipt-aware:{_sha256(raw)}:{decision_time}:{as_of_ms}"
    )
