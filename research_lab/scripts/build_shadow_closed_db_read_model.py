#!/usr/bin/env python3
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb

ROOT = Path("/srv/ai-server/trading")
SHADOW_POSITIONS = ROOT / "signal_layer" / "runtime" / "shadow_positions.json"
SHADOW_SUMMARY = ROOT / "signal_layer" / "runtime" / "shadow_summary.json"
CLOSED_HISTORY = ROOT / "signal_layer" / "data" / "closed_positions_history.jsonl"
DB_PATH = ROOT / "data_lake" / "duckdb" / "trading_research.duckdb"
SNAPSHOT_DIR = ROOT / "data_lake" / "jsonl_snapshots" / "signal_layer__runtime__shadow_positions"
SNAPSHOT_JSONL = SNAPSHOT_DIR / "shadow_positions_snapshot.jsonl"
REPORT_OUT = ROOT / "research_lab" / "reports" / "shadow_closed_db_read_model.json"

CLOSED_STATUSES = {"stopped", "stopped_after_tp1", "tp2_hit", "expired", "expired_entry", "cancelled"}
WIN_OUTCOMES = {"won_tp1_be_stop", "won_profit_lock_stop", "won_tp2", "break_even_stop"}
LOSS_OUTCOMES = {"lost", "expired_no_tp1"}
FLAT_STATUSES = {"expired_entry", "cancelled"}
FLAT_OUTCOMES = {"unfilled_entry"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    tmp.replace(path)


def is_closed(row: dict[str, Any]) -> bool:
    status = str(row.get("status") or "").lower()
    outcome = str(row.get("outcome") or "").lower()
    return status in CLOSED_STATUSES or outcome in WIN_OUTCOMES or outcome in LOSS_OUTCOMES or outcome in FLAT_OUTCOMES


def is_flat(row: dict[str, Any]) -> bool:
    status = str(row.get("status") or "").lower()
    outcome = str(row.get("outcome") or "").lower()
    return status in FLAT_STATUSES or outcome in FLAT_OUTCOMES


def is_win(row: dict[str, Any]) -> bool:
    outcome = str(row.get("outcome") or "").lower()
    status = str(row.get("status") or "").lower()
    if outcome in WIN_OUTCOMES or status in {"stopped_after_tp1", "tp2_hit"}:
        return True
    if outcome in LOSS_OUTCOMES or status in {"stopped", "expired"}:
        return False
    return bool(row.get("tp1_touched") or row.get("tp1_hit") or row.get("break_even_moved"))


def as_float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except Exception:
        return None


def realized_pct(row: dict[str, Any]) -> float:
    if is_flat(row):
        return 0.0
    for key in ("realized_pct_est", "realized_pct", "locked_pct"):
        value = as_float(row.get(key))
        if value is not None:
            return value
    outcome = str(row.get("outcome") or "").lower()
    if outcome == "won_tp2":
        value = as_float(row.get("tp2_pct"))
        if value is not None:
            return value
    if outcome in {"won_tp1_be_stop", "won_profit_lock_stop"}:
        value = as_float(row.get("locked_pct"))
        if value is not None:
            return value
    if outcome == "lost":
        value = as_float(row.get("risk_pct"))
        if value is not None:
            return -abs(value)
    return 0.0


def closed_history_key(row: dict[str, Any]) -> str:
    explicit = str(row.get("id") or row.get("execution_identity") or "").strip()
    if explicit:
        return explicit
    return "|".join(
        str(row.get(key) or "")
        for key in ("symbol", "engine", "timeframe", "side", "entry", "opened_at", "source_signal_created_at")
    )


def load_closed_history_rows() -> list[dict[str, Any]]:
    if not CLOSED_HISTORY.exists():
        return []
    rows: list[dict[str, Any]] = []
    with CLOSED_HISTORY.open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            if isinstance(row, dict):
                item = dict(row)
                item.setdefault("history_source", "closed_positions_history")
                rows.append(item)
    return rows


def enrich_row(row: dict[str, Any], *, force_closed: bool, source_layer: str) -> dict[str, Any]:
    item = dict(row)
    item.setdefault("schema_version", "shadow_position_snapshot_v1")
    item.setdefault("source_layer", source_layer)
    item.setdefault("generated_at", utc_now())
    item["is_closed"] = True if force_closed else is_closed(item)
    item["is_flat"] = is_flat(item) if item["is_closed"] else None
    item["is_win"] = None if item.get("is_flat") else (is_win(item) if item["is_closed"] else None)
    item["realized_pct_model"] = realized_pct(item) if item["is_closed"] else None
    return item


def position_rows() -> list[dict[str, Any]]:
    payload = load_json(SHADOW_POSITIONS, {})
    positions = payload.get("positions") if isinstance(payload, dict) else {}
    if isinstance(positions, dict):
        rows = [row for row in positions.values() if isinstance(row, dict)]
    elif isinstance(positions, list):
        rows = [row for row in positions if isinstance(row, dict)]
    else:
        rows = []
    merged: dict[str, dict[str, Any]] = {}
    for row in load_closed_history_rows():
        item = enrich_row(row, force_closed=True, source_layer="signal_layer_shadow_history")
        merged[closed_history_key(item)] = item
    for row in rows:
        item = enrich_row(row, force_closed=False, source_layer="signal_layer_shadow_runtime")
        merged[closed_history_key(item)] = item
    return list(merged.values())


def write_snapshot(rows: list[dict[str, Any]]) -> None:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SNAPSHOT_JSONL.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True, default=str) + "\n")
    tmp.replace(SNAPSHOT_JSONL)


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    closed = [row for row in rows if row.get("is_closed")]
    flats = sum(1 for row in closed if row.get("is_flat"))
    wins = sum(1 for row in closed if row.get("is_win") is True)
    losses = len(closed) - wins - flats
    decided = wins + losses
    outcomes = Counter(str(row.get("outcome") or row.get("status") or "-").lower() for row in closed)
    by_engine: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in closed:
        by_engine[str(row.get("engine") or "-")].append(row)
    engine_rows = []
    for engine, items in sorted(by_engine.items()):
        eflats = sum(1 for row in items if row.get("is_flat"))
        ewins = sum(1 for row in items if row.get("is_win") is True)
        elosses = len(items) - ewins - eflats
        edecided = ewins + elosses
        engine_rows.append(
            {
                "engine": engine,
                "total": len(items),
                "wins": ewins,
                "losses": elosses,
                "flat": eflats,
                "decided": edecided,
                "winrate_pct": round((ewins / edecided) * 100, 2) if edecided else 0,
                "avg_return_pct": round(sum(realized_pct(row) for row in items) / len(items), 6) if items else 0,
                "outcomes": dict(Counter(str(row.get("outcome") or row.get("status") or "-").lower() for row in items)),
            }
        )
    return {
        "total_count": len(rows),
        "active_count": sum(1 for row in rows if not row.get("is_closed")),
        "closed_count": len(closed),
        "wins": wins,
        "losses": losses,
        "flat": flats,
        "decided": decided,
        "winrate_pct": round((wins / decided) * 100, 2) if decided else 0,
        "avg_return_pct": round(sum(realized_pct(row) for row in closed) / len(closed), 6) if closed else 0,
        "outcomes": dict(outcomes),
        "engine_performance": engine_rows,
    }


def q(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"


def build_duckdb_views() -> dict[str, Any]:
    con = duckdb.connect(str(DB_PATH))
    con.execute("create schema if not exists lake")
    if SNAPSHOT_JSONL.stat().st_size:
        con.execute(
            f"""
            create or replace view lake.shadow_positions_snapshot_raw as
            select *
            from read_json_auto({q(SNAPSHOT_JSONL)}, union_by_name=true)
            """
        )
    else:
        con.execute(
            """
            create or replace view lake.shadow_positions_snapshot_raw as
            select
              null::varchar as id,
              null::varchar as symbol,
              null::varchar as engine,
              null::varchar as timeframe,
              null::varchar as side,
              null::varchar as status,
              null::varchar as outcome,
              null::boolean as is_closed,
              null::boolean as is_win,
              null::varchar as source_plan_hash,
              null::varchar as source_signal_created_at,
              null::varchar as entry,
              null::varchar as stop,
              null::varchar as tp1,
              null::varchar as tp2,
              null::varchar as updated_at,
              null::varchar as opened_at,
              null::varchar as execution_identity
            where false
            """
        )
    con.execute(
        """
        create or replace view lake.shadow_closed_canonical as
        select *
        from lake.shadow_positions_snapshot_raw
        where is_closed = true
        qualify row_number() over (
            partition by
              coalesce(cast(id as varchar), ''),
              upper(coalesce(cast(symbol as varchar), '')),
              coalesce(cast(engine as varchar), ''),
              coalesce(cast(side as varchar), ''),
              coalesce(cast(opened_at as varchar), '')
            order by coalesce(cast(updated_at as varchar), cast(opened_at as varchar), '') desc
        ) = 1
        """
    )
    return {
        "shadow_positions_snapshot_raw": con.execute("select count(*) from lake.shadow_positions_snapshot_raw").fetchone()[0],
        "shadow_closed_canonical": con.execute("select count(*) from lake.shadow_closed_canonical").fetchone()[0],
    }


def main() -> int:
    rows = position_rows()
    write_snapshot(rows)
    db_counts = build_duckdb_views()
    file_summary = summarize(rows)
    db_closed_rows = int(db_counts["shadow_closed_canonical"])
    summary_payload = load_json(SHADOW_SUMMARY, {})
    summary_closed = summary_payload.get("closed_count") if isinstance(summary_payload, dict) else None
    parity = {
        "count_match": db_closed_rows == file_summary["closed_count"],
        "file_closed_count": file_summary["closed_count"],
        "summary_current_closed_count": summary_closed,
        "summary_matches_db": summary_closed == db_closed_rows,
        "db_closed_count": db_closed_rows,
        "winrate_pct": file_summary["winrate_pct"],
    }
    report = {
        "schema_version": "shadow_closed_db_read_model_v1",
        "updated_at": utc_now(),
        "ok": bool(parity["count_match"]),
        "status": "ok" if parity["count_match"] else "parity_mismatch",
        "mode": "duckdb_read_model_parallel_not_live_source",
        "source": {
            "shadow_positions": str(SHADOW_POSITIONS),
            "closed_history": str(CLOSED_HISTORY),
            "shadow_summary": str(SHADOW_SUMMARY),
            "snapshot_jsonl": str(SNAPSHOT_JSONL),
            "duckdb": str(DB_PATH),
            "view": "lake.shadow_closed_canonical",
        },
        "parity": parity,
        "summary": {k: v for k, v in file_summary.items() if k != "engine_performance"},
        "engine_performance": file_summary["engine_performance"],
        "recent_closed_limit": "all",
        "recent_closed": sorted(
            [row for row in rows if row.get("is_closed")],
            key=lambda row: str(row.get("updated_at") or row.get("closed_at") or row.get("opened_at") or ""),
            reverse=True,
        ),
    }
    write_json(REPORT_OUT, report)
    print(json.dumps({"ok": report["ok"], "status": report["status"], "parity": parity}, ensure_ascii=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
