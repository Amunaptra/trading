#!/usr/bin/env python3
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb

ROOT = Path("/srv/ai-server/trading")
PARTITIONS = ROOT / "data_lake" / "jsonl_partitions"
SNAPSHOTS = ROOT / "data_lake" / "jsonl_snapshots"
DB_PATH = ROOT / "data_lake" / "duckdb" / "trading_research.duckdb"
REPORT_OUT = ROOT / "research_lab" / "reports" / "canonical_duckdb_build_report.json"

DATASETS = {
    "v4_order_intents_raw": PARTITIONS / "execution_layer_v4__runtime__order_intents",
    "v4_execution_decision_events_raw": PARTITIONS / "execution_layer_v4__runtime__execution_decision_events",
    "v4_tradeable_plan_dispositions_raw": PARTITIONS / "execution_layer_v4__runtime__tradeable_plan_disposition_events",
    "v4_execution_quality_events_raw": PARTITIONS / "execution_layer_v4__runtime__execution_quality_events",
    "v4_closed_trades_raw": SNAPSHOTS / "execution_layer_v4__runtime__closed_trades",
    "signal_tradeable_plans_raw": PARTITIONS / "signal_layer__data__tradeable_plans",
    "signal_shadow_events_raw": PARTITIONS / "signal_layer__data__shadow_events",
    "signal_shadow_closed_raw": PARTITIONS / "signal_layer__data__closed_positions_history",
    "signal_experimental_closed_raw": PARTITIONS / "signal_layer__data__experimental_closed_positions_history",
    "signal_experimental_relaxed_closed_raw": PARTITIONS / "signal_layer__data__experimental_relaxed_tp1_shadow_closed_positions_history",
    "v4_shadow_mirror_events_raw": PARTITIONS / "execution_layer_v4__runtime__shadow_v4_mirror_events",
}

EMPTY_VIEW_SCHEMAS = {
    "v4_closed_trades_raw": {
        "id": "varchar",
        "symbol": "varchar",
        "engine": "varchar",
        "timeframe": "varchar",
        "side": "varchar",
        "status": "varchar",
        "outcome": "varchar",
        "plan_hash": "varchar",
        "closed_at": "varchar",
        "updated_at": "varchar",
        "opened_at": "varchar",
        "entry_price": "varchar",
        "exit_price": "varchar",
        "plan_entry": "varchar",
        "net_pnl_usdt": "varchar",
        "realized_pnl_usdt": "varchar",
        "commission_usdt": "varchar",
        "realized_r": "varchar",
        "slippage_pct": "varchar",
        "latency_seconds": "varchar",
        "execution_identity": "varchar",
    },
    "signal_shadow_closed_raw": {
        "id": "varchar",
        "symbol": "varchar",
        "engine": "varchar",
        "timeframe": "varchar",
        "side": "varchar",
        "status": "varchar",
        "outcome": "varchar",
        "source_plan_hash": "varchar",
        "closed_at": "varchar",
        "updated_at": "varchar",
        "opened_at": "varchar",
        "entry_price": "varchar",
        "exit_price": "varchar",
        "plan_entry": "varchar",
        "net_pnl_usdt": "varchar",
        "realized_pnl_usdt": "varchar",
        "commission_usdt": "varchar",
        "realized_r": "varchar",
        "slippage_pct": "varchar",
        "latency_seconds": "varchar",
    },
    "signal_experimental_closed_raw": {
        "id": "varchar",
        "symbol": "varchar",
        "engine": "varchar",
        "timeframe": "varchar",
        "side": "varchar",
        "status": "varchar",
        "outcome": "varchar",
        "source_plan_hash": "varchar",
        "closed_at": "varchar",
        "updated_at": "varchar",
        "opened_at": "varchar",
        "entry_price": "varchar",
        "exit_price": "varchar",
        "plan_entry": "varchar",
        "net_pnl_usdt": "varchar",
        "realized_pnl_usdt": "varchar",
        "commission_usdt": "varchar",
        "realized_r": "varchar",
        "slippage_pct": "varchar",
        "latency_seconds": "varchar",
    },
    "signal_experimental_relaxed_closed_raw": {
        "id": "varchar",
        "symbol": "varchar",
        "engine": "varchar",
        "timeframe": "varchar",
        "side": "varchar",
        "status": "varchar",
        "outcome": "varchar",
        "source_plan_hash": "varchar",
        "closed_at": "varchar",
        "updated_at": "varchar",
        "opened_at": "varchar",
        "entry_price": "varchar",
        "exit_price": "varchar",
        "plan_entry": "varchar",
        "net_pnl_usdt": "varchar",
        "realized_pnl_usdt": "varchar",
        "commission_usdt": "varchar",
        "realized_r": "varchar",
        "slippage_pct": "varchar",
        "latency_seconds": "varchar",
    },
    "v4_shadow_mirror_events_raw": {
        "id": "varchar",
        "symbol": "varchar",
        "engine": "varchar",
        "timeframe": "varchar",
        "side": "varchar",
        "event": "varchar",
        "status": "varchar",
        "execution_identity": "varchar",
        "source_plan_hash": "varchar",
        "entry": "varchar",
        "initial_stop": "varchar",
        "continuation_state": "varchar",
        "continuation_score": "varchar",
        "schema_version": "varchar",
        "time": "varchar",
        "opened_at": "varchar",
        "source_signal_created_at": "varchar",
    },
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def q(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def pattern(path: Path) -> str:
    return str(path / "*.jsonl")


def query_one(con: duckdb.DuckDBPyConnection, sql: str) -> Any:
    return con.execute(sql).fetchone()[0]


def safe_count(con: duckdb.DuckDBPyConnection, view_name: str) -> dict[str, Any]:
    try:
        return {"ok": True, "rows": int(query_one(con, f"select count(*) from lake.{view_name}"))}
    except Exception as exc:
        return {"ok": False, "rows": None, "error": str(exc)}


def create_raw_view(con: duckdb.DuckDBPyConnection, name: str, path: Path) -> dict[str, Any]:
    files = sorted(path.glob("*.jsonl"))
    view = f"lake.{name}"
    if files:
        con.execute(
            f"""
            create or replace view {view} as
            select *
            from read_json_auto({q(pattern(path))}, union_by_name=true)
            """
        )
    else:
        schema = EMPTY_VIEW_SCHEMAS.get(name)
        if schema:
            columns = ", ".join(f"null::{sql_type} as {column}" for column, sql_type in schema.items())
            con.execute(f"create or replace view {view} as select {columns} where false")
        else:
            con.execute(f"create or replace view {view} as select null::varchar as _empty where false")
    count = safe_count(con, name)
    return {
        "view": view,
        "path": str(path),
        "files": len(files),
        "bytes": sum(p.stat().st_size for p in files),
        **count,
    }


def main() -> int:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_OUT.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))
    con.execute("set threads=2")
    con.execute("create schema if not exists lake")

    datasets: dict[str, Any] = {}
    for name, path in DATASETS.items():
        datasets[name] = create_raw_view(con, name, path)

    con.execute(
        """
        create or replace view lake.v4_closed_trades_canonical as
        select *
        from lake.v4_closed_trades_raw
        qualify row_number() over (
            partition by
              coalesce(id, ''),
              upper(coalesce(symbol, '')),
              coalesce(plan_hash, ''),
              coalesce(closed_at, updated_at, ''),
              coalesce(outcome, ''),
              coalesce(net_pnl_usdt, realized_pnl_usdt, '')
            order by coalesce(updated_at, closed_at, '') desc
        ) = 1
        """
    )

    con.execute(
        """
        create or replace view lake.v4_order_intents_latest as
        select *
        from lake.v4_order_intents_raw
        qualify row_number() over (
            partition by coalesce(plan_hash, ''), upper(coalesce(symbol, ''))
            order by coalesce(created_at, '') desc
        ) = 1
        """
    )

    con.execute(
        """
        create or replace view lake.v4_execution_decision_events_latest as
        select *
        from (
          select
            *,
            case
              when source_plan_hash is null then null
              else trim(both '"' from cast(source_plan_hash as varchar))
            end as plan_hash,
            stage as event_kind,
            state as decision,
            state as status
          from lake.v4_execution_decision_events_raw
        )
        qualify row_number() over (
            partition by
              coalesce(plan_hash, ''),
              upper(coalesce(symbol, '')),
              coalesce(engine, ''),
              coalesce(timeframe, ''),
              coalesce(side, ''),
              coalesce(stage, '')
            order by coalesce(event_at, run_started_at, '') desc
        ) = 1
        """
    )

    con.execute(
        """
        create or replace view lake.v4_tradeable_plan_dispositions_latest as
        select *
        from lake.v4_tradeable_plan_dispositions_raw
        qualify row_number() over (
            partition by coalesce(execution_identity, '')
            order by coalesce(event_at, run_started_at, '') desc
        ) = 1
        """
    )

    con.execute(
        """
        create or replace view lake.signal_shadow_closed_canonical as
        select *
        from lake.signal_shadow_closed_raw
        qualify row_number() over (
            partition by
              coalesce(id, ''),
              upper(coalesce(symbol, '')),
              coalesce(source_plan_hash, ''),
              coalesce(closed_at, updated_at, ''),
              coalesce(outcome, '')
            order by coalesce(updated_at, closed_at, '') desc
        ) = 1
        """
    )

    con.execute(
        """
        create or replace view lake.signal_experimental_closed_canonical as
        select *
        from lake.signal_experimental_closed_raw
        qualify row_number() over (
            partition by
              coalesce(id, ''),
              upper(coalesce(symbol, '')),
              coalesce(source_plan_hash, ''),
              coalesce(closed_at, updated_at, ''),
              coalesce(outcome, '')
            order by coalesce(updated_at, closed_at, '') desc
        ) = 1
        """
    )

    con.execute(
        """
        create or replace view lake.signal_experimental_relaxed_closed_canonical as
        select *
        from lake.signal_experimental_relaxed_closed_raw
        qualify row_number() over (
            partition by
              coalesce(id, ''),
              upper(coalesce(symbol, '')),
              coalesce(source_plan_hash, ''),
              coalesce(closed_at, updated_at, ''),
              coalesce(outcome, '')
            order by coalesce(updated_at, closed_at, '') desc
        ) = 1
        """
    )

    con.execute(
        """
        create or replace view lake.v4_shadow_mirror_events_latest as
        select *
        from lake.v4_shadow_mirror_events_raw
        qualify row_number() over (
            partition by
              coalesce(execution_identity, ''),
              upper(coalesce(symbol, '')),
              coalesce(engine, '')
            order by coalesce(time, opened_at, source_signal_created_at, '') desc
        ) = 1
        """
    )

    canonical = {
        "v4_closed_trades_canonical": safe_count(con, "v4_closed_trades_canonical"),
        "v4_order_intents_latest": safe_count(con, "v4_order_intents_latest"),
        "v4_execution_decision_events_latest": safe_count(con, "v4_execution_decision_events_latest"),
        "v4_tradeable_plan_dispositions_latest": safe_count(con, "v4_tradeable_plan_dispositions_latest"),
        "signal_shadow_closed_canonical": safe_count(con, "signal_shadow_closed_canonical"),
        "signal_experimental_closed_canonical": safe_count(con, "signal_experimental_closed_canonical"),
        "signal_experimental_relaxed_closed_canonical": safe_count(con, "signal_experimental_relaxed_closed_canonical"),
        "v4_shadow_mirror_events_latest": safe_count(con, "v4_shadow_mirror_events_latest"),
    }

    checks = {
        "closed_equals_snapshot_source": canonical["v4_closed_trades_canonical"].get("rows") == datasets["v4_closed_trades_raw"].get("rows"),
        "closed_rows": canonical["v4_closed_trades_canonical"].get("rows"),
        "order_intents_raw_rows": datasets["v4_order_intents_raw"].get("rows"),
        "order_intents_latest_rows": canonical["v4_order_intents_latest"].get("rows"),
        "decision_events_raw_rows": datasets["v4_execution_decision_events_raw"].get("rows"),
        "decision_events_latest_rows": canonical["v4_execution_decision_events_latest"].get("rows"),
        "tradeable_plan_dispositions_raw_rows": datasets["v4_tradeable_plan_dispositions_raw"].get("rows"),
        "tradeable_plan_dispositions_latest_rows": canonical["v4_tradeable_plan_dispositions_latest"].get("rows"),
        "shadow_closed_canonical_rows": canonical["signal_shadow_closed_canonical"].get("rows"),
        "experimental_closed_canonical_rows": canonical["signal_experimental_closed_canonical"].get("rows"),
        "experimental_relaxed_closed_canonical_rows": canonical["signal_experimental_relaxed_closed_canonical"].get("rows"),
        "v4_shadow_mirror_latest_rows": canonical["v4_shadow_mirror_events_latest"].get("rows"),
    }

    payload = {
        "updated_at": utc_now(),
        "version": "canonical_duckdb_v1",
        "mode": "read_only_lake_views",
        "db_path": str(DB_PATH),
        "datasets": datasets,
        "canonical_views": canonical,
        "checks": checks,
        "notes": [
            "Views read partition/snapshot JSONL files; they do not touch live order submission.",
            "closed_trades uses jsonl_snapshots, not the legacy append partition.",
            "This DB is the first stable query layer for future UI/research migration.",
        ],
    }
    REPORT_OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "db_path": str(DB_PATH), "checks": checks}, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
