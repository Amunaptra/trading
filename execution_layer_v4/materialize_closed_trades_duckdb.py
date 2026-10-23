#!/usr/bin/env python3
"""Materialize the canonical V4 closed-trade ledger into DuckDB.

The JSONL ledger remains the durable recovery/audit source.  DuckDB is the
query source and this job also publishes the compact, parity-gated read model
consumed by the V4 UI.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterator
from threading import get_ident

import duckdb


TEXT_FIELDS = (
    "id",
    "symbol",
    "source_label",
    "source_detail",
    "v4_mirror_source",
    "strategy_source",
    "source_layer",
    "plan_source_layer",
    "engine",
    "timeframe",
    "side",
    "status",
    "outcome",
    "closed_at",
    "updated_at",
    "plan_hash",
)

NUMERIC_FIELDS = (
    "entry_price",
    "exit_price",
    "last_price",
    "qty",
    "realized_pnl_usdt",
    "net_pnl_usdt",
    "commission_usdt",
    "realized_r",
    "trigger_profit_usdt",
    "trigger_profit_r",
    "trigger_pnl_usdt",
    "trigger_r",
    "locked_profit_usdt",
    "locked_profit_r",
    "locked_pnl_usdt",
    "locked_r",
    "latency_seconds",
)

COMPACT_FIELDS = TEXT_FIELDS + NUMERIC_FIELDS


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def decimal_or_none(value: Any) -> Decimal | None:
    try:
        if value in (None, ""):
            return None
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def decimal_or_zero(value: Any) -> Decimal:
    return decimal_or_none(value) or Decimal("0")


def parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def closed_sort_key(row: dict[str, Any]) -> float:
    parsed = parse_time(row.get("closed_at") or row.get("updated_at"))
    return parsed.timestamp() if parsed else 0.0


def pnl(row: dict[str, Any]) -> Decimal:
    value = row.get("net_pnl_usdt")
    return decimal_or_zero(value if value not in (None, "") else row.get("realized_pnl_usdt"))


def read_jsonl_strict(path: Path) -> tuple[list[dict[str, Any]], str, int]:
    raw = path.read_bytes()
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except Exception as exc:
            raise ValueError(f"invalid JSONL at line {line_number}: {exc}") from exc
        if not isinstance(value, dict):
            raise ValueError(f"invalid JSONL object at line {line_number}")
        rows.append(value)
    return rows, hashlib.sha256(raw).hexdigest(), len(raw)


def stable_keys(rows: list[dict[str, Any]]) -> list[str]:
    seen: Counter[str] = Counter()
    keys: list[str] = []
    for row in rows:
        base = str(row.get("id") or "").strip()
        if not base:
            identity = "|".join(
                str(row.get(field) or "")
                for field in ("plan_hash", "symbol", "side", "closed_at", "updated_at")
            )
            base = "derived:" + hashlib.sha256(identity.encode("utf-8")).hexdigest()
        seen[base] += 1
        keys.append(base if seen[base] == 1 else f"{base}#{seen[base]}")
    return keys


def compact(row: dict[str, Any]) -> dict[str, Any]:
    result = {field: row.get(field) for field in COMPACT_FIELDS if field in row}
    # Keep lineage in bounded UI rows without changing the existing DB schema;
    # full audit JSON remains in payload_json.
    if row.get('reporting_cohort_id'):
        result['reporting_cohort_id'] = row['reporting_cohort_id']
    for field in ('opened_at', 'successor_candidate_id', 'evaluation_id',
                  'evaluation_eligible', 'evaluation_reason', 'pnl_class',
                  'publication_timing_version', 'projection_completed_at'):
        if field in row:
            result[field] = row[field]
    result["binance_closed_at"] = row.get("closed_at")
    result["v4_synced_at"] = row.get("updated_at")
    return result


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    values = [pnl(row) for row in rows]
    wins = sum(value > 0 for value in values)
    losses = sum(value < 0 for value in values)
    outcomes = Counter(str(row.get("outcome") or "-").lower() for row in rows)
    return {
        "closed_count": len(rows),
        "wins": wins,
        "losses": losses,
        "flat": len(rows) - wins - losses,
        "winrate_pct": round((wins / len(rows)) * 100, 2) if rows else 0,
        "net_pnl_usdt": round(float(sum(values, Decimal("0"))), 8),
        "realized_pnl_usdt": round(float(sum((decimal_or_zero(row.get("realized_pnl_usdt")) for row in rows), Decimal("0"))), 8),
        "commission_usdt": round(float(sum((decimal_or_zero(row.get("commission_usdt")) for row in rows), Decimal("0"))), 8),
        "outcomes": dict(sorted(outcomes.items())),
    }


def is_profit_lock(row: dict[str, Any]) -> bool:
    outcome = str(row.get("outcome") or "").lower()
    return outcome not in {"be", "be_stop"} and ("profit" in outcome or "lock" in outcome)


def engine_performance(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[str(row.get("engine") or "-")].append(row)
    result: list[dict[str, Any]] = []
    for engine, items in sorted(groups.items()):
        outcomes = Counter(str(row.get("outcome") or "-").lower() for row in items)
        net = sum((pnl(row) for row in items), Decimal("0"))
        wins = sum(pnl(row) > 0 for row in items)
        tp1, tp2, stop = outcomes.get("tp1", 0), outcomes.get("tp2", 0), outcomes.get("stop", 0)
        be_stop = outcomes.get("be_stop", 0) + outcomes.get("be", 0)
        profit_lock = sum(is_profit_lock(row) for row in items)
        expired = outcomes.get("expired", 0)
        other = max(0, len(items) - tp1 - tp2 - stop - be_stop - profit_lock - expired)
        result.append({
            "engine": engine,
            "total": len(items),
            "winrate_pct": round((wins / len(items)) * 100, 2) if items else 0,
            "tp1": tp1,
            "tp2": tp2,
            "stop": stop,
            "be_stop": be_stop,
            "profit_lock": profit_lock,
            "expired": expired,
            "other": other,
            "accounted_total": tp1 + tp2 + stop + be_stop + profit_lock + expired + other,
            "net_pnl_usdt": round(float(net), 8),
            "expectancy_usdt": round(float(net / Decimal(len(items))), 8) if items else 0,
        })
    return result


@contextmanager
def process_lock(path: Path) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+")
    try:
        try:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:
            pass
        yield
    finally:
        handle.close()


def atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def table_ddl() -> str:
    columns = [
        "trade_key VARCHAR PRIMARY KEY",
        "source_ordinal BIGINT NOT NULL",
        *(f'"{field}" VARCHAR' for field in TEXT_FIELDS),
        *(f'"{field}" DECIMAL(38, 12)' for field in NUMERIC_FIELDS),
        "payload_json JSON NOT NULL",
        "materialized_at VARCHAR NOT NULL",
    ]
    return "CREATE TABLE IF NOT EXISTS lake.v4_closed_trades_store (\n" + ",\n".join(columns) + "\n)"


def materialization_lock(project_root: Path) -> Path:
    root_lock_id = hashlib.sha256(str(project_root).encode("utf-8")).hexdigest()[:12]
    return Path(f"/tmp/trading-v4-closed-duckdb-{root_lock_id}.lock")


class ClosedTradeMaterializationSession:
    """One existing sync owner, multiple committed publications, one close.

    Does not disable WAL durability or shutdown checkpointing. Every publication
    still commits and verifies the complete ledger. The caller owns lifetime;
    worker threads and a different project root cannot borrow this connection.
    """
    def __init__(self, project_root: Path):
        self.root = project_root.resolve()
        self.connection = None
        self.lock = None
        self.owner_thread = None

    def __enter__(self):
        if self.connection is not None or self.lock is not None:
            raise ValueError('materialization_session_already_open')
        database = self.root / 'data_lake/duckdb/trading_research.duckdb'
        database.parent.mkdir(parents=True, exist_ok=True)
        self.lock = process_lock(materialization_lock(self.root))
        self.lock.__enter__()
        try:
            self.connection = duckdb.connect(str(database))
            self.owner_thread = get_ident()
        except BaseException:
            self.lock.__exit__(*sys.exc_info())
            self.lock = None
            raise
        return self

    def connection_for(self, project_root: Path):
        if (self.connection is None or self.owner_thread != get_ident()
                or project_root.resolve() != self.root):
            raise ValueError('materialization_session_owner_mismatch_or_closed')
        return self.connection

    def __exit__(self, exc_type, exc, traceback):
        try:
            if self.connection is not None:
                self.connection.close()
        finally:
            self.connection = None
            self.owner_thread = None
            if self.lock is not None:
                self.lock.__exit__(exc_type, exc, traceback)
                self.lock = None


def materialize(project_root: Path, *, session: ClosedTradeMaterializationSession | None = None) -> dict[str, Any]:
    ledger = project_root / "execution_layer_v4" / "runtime" / "closed_trades.jsonl"
    database = project_root / "data_lake" / "duckdb" / "trading_research.duckdb"
    report = project_root / "research_lab" / "reports" / "v4_closed_trades_db_read_model.json"
    # Keep the production writer single-process while allowing isolated test
    # roots to exercise the materializer without contending with live sync.
    lock = materialization_lock(project_root)
    borrowed_connection = session.connection_for(project_root) if session is not None else None
    source_rows, source_sha256, source_bytes = read_jsonl_strict(ledger)
    source_keys = stable_keys(source_rows)
    now = utc_now()

    database.parent.mkdir(parents=True, exist_ok=True)
    with (nullcontext() if session is not None else process_lock(lock)):
        connection = borrowed_connection if session is not None else duckdb.connect(str(database))
        try:
            connection.execute("CREATE SCHEMA IF NOT EXISTS lake")
            connection.execute(table_ddl())
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS lake.v4_closed_trades_materialization (
                    singleton BOOLEAN PRIMARY KEY,
                    source_path VARCHAR NOT NULL,
                    source_sha256 VARCHAR NOT NULL,
                    source_bytes BIGINT NOT NULL,
                    source_rows BIGINT NOT NULL,
                    materialized_at VARCHAR NOT NULL
                )
                """
            )
            connection.execute("BEGIN TRANSACTION")
            existing = {
                str(key): (int(ordinal), str(payload))
                for key, ordinal, payload in connection.execute(
                    "SELECT trade_key, source_ordinal, payload_json FROM lake.v4_closed_trades_store"
                ).fetchall()
            }
            removed = set(existing) - set(source_keys)
            if removed:
                connection.executemany(
                    "DELETE FROM lake.v4_closed_trades_store WHERE trade_key = ?",
                    [(key,) for key in removed],
                )
            placeholders = ",".join("?" for _ in range(2 + len(TEXT_FIELDS) + len(NUMERIC_FIELDS) + 2))
            insert_sql = f"INSERT OR REPLACE INTO lake.v4_closed_trades_store VALUES ({placeholders})"
            records = []
            reordered = []
            for ordinal, (key, row) in enumerate(zip(source_keys, source_rows)):
                encoded = json.dumps(row, ensure_ascii=False, separators=(",", ":"), default=str)
                previous = existing.get(key)
                if previous is not None and previous[1] == encoded:
                    if previous[0] != ordinal:
                        reordered.append((ordinal, key))
                    continue
                records.append((
                    key,
                    ordinal,
                    *(None if row.get(field) is None else str(row.get(field)) for field in TEXT_FIELDS),
                    *(decimal_or_none(row.get(field)) for field in NUMERIC_FIELDS),
                    encoded,
                    now,
                ))
            if records:
                connection.executemany(insert_sql, records)
            if reordered:
                connection.executemany(
                    "UPDATE lake.v4_closed_trades_store SET source_ordinal = ? WHERE trade_key = ?",
                    reordered,
                )
            metadata = connection.execute(
                "SELECT source_path, source_sha256, source_bytes, source_rows "
                "FROM lake.v4_closed_trades_materialization"
            ).fetchall()
            view_names = {str(row[0]) for row in connection.execute(
                "SELECT table_name FROM information_schema.views WHERE table_schema = 'lake' "
                "AND table_name IN ('v4_closed_trades_canonical', 'v4_successor_strategy_evaluation')"
            ).fetchall()}
            # Do not dirty/checkpoint the whole research DB on every unchanged
            # ledger cycle. Still compare EVERY key/order/payload and publish
            # fresh parity. Changed source metadata or missing views also repair.
            database_write_performed = bool(records or removed or reordered
                or metadata != [(str(ledger), source_sha256, source_bytes, len(source_rows))]
                or view_names != {'v4_closed_trades_canonical', 'v4_successor_strategy_evaluation'})
            if database_write_performed:
                connection.execute("DELETE FROM lake.v4_closed_trades_materialization")
                connection.execute(
                "INSERT INTO lake.v4_closed_trades_materialization VALUES (TRUE, ?, ?, ?, ?, ?)",
                [str(ledger), source_sha256, source_bytes, len(source_rows), now],
                )
                connection.execute(
                """
                CREATE OR REPLACE VIEW lake.v4_closed_trades_canonical AS
                SELECT * FROM lake.v4_closed_trades_store
                """
                )
                connection.execute("""
                CREATE OR REPLACE VIEW lake.v4_successor_strategy_evaluation AS
                SELECT * FROM lake.v4_closed_trades_store
                WHERE json_extract_string(payload_json, '$.evaluation_eligible') = 'true'
                """)
            if records:
                commit_ready_at = utc_now()
                connection.executemany(
                    "UPDATE lake.v4_closed_trades_store SET materialized_at = ? WHERE trade_key = ?",
                    [(commit_ready_at, record[0]) for record in records],
                )
            connection.execute("COMMIT")

            fetched = connection.execute(
                "SELECT trade_key, payload_json, materialized_at FROM lake.v4_closed_trades_store ORDER BY source_ordinal"
            ).fetchall()
        except Exception:
            try:
                connection.execute("ROLLBACK")
            except Exception:
                pass
            raise
        finally:
            if session is None:
                connection.close()

    db_keys = [str(row[0]) for row in fetched]
    db_rows = [json.loads(str(row[1])) for row in fetched]
    materialized_times = {str(row[0]): str(row[2]) for row in fetched}
    compact_rows = []
    try:
        from execution_layer_v4.src.operator_intervention_projection import load_notes, project
    except ModuleNotFoundError as exc:
        if exc.name != 'execution_layer_v4':
            raise
        from src.operator_intervention_projection import load_notes, project
    operator_notes, operator_notes_status = load_notes(project_root)
    try:
        from execution_layer_v4.src.successor_funding_projection import load_snapshot, project as funding_project
    except ModuleNotFoundError as exc:
        if exc.name != 'execution_layer_v4':
            raise
        from src.successor_funding_projection import load_snapshot, project as funding_project
    funding_index, funding_asof, funding_status = load_snapshot(project_root, int(datetime.now(timezone.utc).timestamp()*1000))
    for key, row in sorted(zip(db_keys, db_rows), key=lambda pair: closed_sort_key(pair[1]), reverse=True):
        item = project(compact(row), operator_notes)
        item = funding_project(item, funding_index, funding_asof)
        item['db_materialized_at'] = materialized_times[key]
        compact_rows.append(item)
    source_outcomes = Counter(str(row.get("outcome") or "-").lower() for row in source_rows)
    db_outcomes = Counter(str(row.get("outcome") or "-").lower() for row in db_rows)
    source_net = sum((pnl(row) for row in source_rows), Decimal("0"))
    db_net = sum((pnl(row) for row in db_rows), Decimal("0"))
    diff = {
        "count_match": len(source_rows) == len(db_rows),
        "outcome_match": source_outcomes == db_outcomes,
        "latest_20_match": source_keys[:20] == db_keys[:20],
        "net_pnl_match": abs(source_net - db_net) <= Decimal("0.00000001"),
        "full_payload_match": source_keys == db_keys and source_rows == db_rows,
    }
    parity_ok = all(diff.values())
    rows_sorted = sorted(db_rows, key=closed_sort_key, reverse=True)
    payload = {
        "schema_version": "v4_closed_trades_db_read_model_v2",
        "updated_at": utc_now(),
        "ok": parity_ok,
        "status": "ok" if parity_ok else "parity_failed",
        "mode": "duckdb_live_source",
        "source": {
            "jsonl": str(ledger),
            "jsonl_sha256": source_sha256,
            "jsonl_bytes": source_bytes,
            "duckdb": str(database),
            "table": "lake.v4_closed_trades_store",
            "view": "lake.v4_closed_trades_canonical",
        },
        "parity": {
            "ok": parity_ok,
            "status": "ok" if parity_ok else "mismatch",
            "diff": diff,
            "jsonl_count": len(source_rows),
            "duckdb_count": len(db_rows),
            "jsonl_net_pnl_usdt": str(source_net),
            "duckdb_net_pnl_usdt": str(db_net),
        },
        "summary": summarize(rows_sorted),
        "engine_performance": engine_performance(rows_sorted),
        "strategy_evaluation_summary": summarize([r for r in rows_sorted if r.get('evaluation_eligible') is True]),
        "closed_trades_limit": "all_compact",
        "closed_trades": compact_rows,
        "operator_intervention_notes_status": operator_notes_status,
        "funding_projection_status": funding_status,
        "notes": [
            "JSONL remains the durable audit and recovery ledger.",
            "DuckDB transactionally applies changed canonical rows; unchanged row materialization times are preserved.",
            "The UI read model contains compact rows; complete source payloads remain queryable in DuckDB payload_json.",
        ],
    }
    if not parity_ok:
        raise RuntimeError(f"closed trade DuckDB parity failed: {diff}")
    atomic_json(report, payload)
    return {
        "status": "ok",
        "rows": len(db_rows),
        "source_sha256": source_sha256,
        "database": str(database),
        "report": str(report),
        "parity": diff,
        "changed_rows": len(records),
        "removed_rows": len(removed),
        "reordered_rows": len(reordered),
        "database_write_performed": database_write_performed,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--project-root",
        type=Path,
        default=Path(os.environ.get("TRADING_PROJECT_ROOT", "/srv/ai-server/trading")),
    )
    args = parser.parse_args()
    result = materialize(args.project_root.resolve())
    print(json.dumps(result, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
