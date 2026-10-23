#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import fcntl
import time
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path("/srv/ai-server/trading")
MAINT = ROOT / "maintenance"
STATE_DIR = MAINT / "state" / "jsonl_partition_offsets"
REPORT = MAINT / "reports" / "latest_jsonl_partition_mirror.json"
OUT_ROOT = ROOT / "data_lake" / "jsonl_partitions"
SNAPSHOT_ROOT = ROOT / "data_lake" / "jsonl_snapshots"

APPEND_SOURCES = [
    ROOT / "signal_layer" / "data" / "decisions.jsonl",
    ROOT / "signal_layer" / "data" / "trade_plans.jsonl",
    ROOT / "signal_layer" / "data" / "tradeable_plans.jsonl",
    ROOT / "signal_layer" / "data" / "signals.jsonl",
    ROOT / "signal_layer" / "data" / "shadow_only_plans.jsonl",
    ROOT / "signal_layer" / "data" / "shadow_events.jsonl",
    ROOT / "signal_layer" / "data" / "closed_positions_history.jsonl",
    ROOT / "signal_layer" / "data" / "experimental_closed_positions_history.jsonl",
    ROOT / "signal_layer" / "data" / "experimental_relaxed_tp1_shadow_closed_positions_history.jsonl",
    ROOT / "execution_layer_v4" / "runtime" / "order_intents.jsonl",
    ROOT / "execution_layer_v4" / "runtime" / "execution_decision_events.jsonl",
    ROOT / "execution_layer_v4" / "runtime" / "tradeable_plan_disposition_events.jsonl",
    ROOT / "execution_layer_v4" / "runtime" / "execution_quality_events.jsonl",
    ROOT / "execution_layer_v4" / "runtime" / "chain_telemetry.jsonl",
    ROOT / "execution_layer_v4" / "runtime" / "position_margin_events.jsonl",
    ROOT / "execution_layer_v4" / "runtime" / "symbol_settings_events.jsonl",
    ROOT / "execution_layer_v4" / "runtime" / "exchange_write_events.jsonl",
    ROOT / "execution_layer_v4" / "runtime" / "shadow_v4_mirror_events.jsonl",
    ROOT / "execution_layer_v4" / "runtime" / "profit_lock_events.jsonl",
    ROOT / "execution_layer_v4" / "runtime" / "order_submit_failures.jsonl",
    ROOT / "execution_layer_v4" / "runtime" / "partial_exits.jsonl",
    ROOT / "execution_layer_v4" / "runtime" / "manual_close_events.jsonl",
]

SNAPSHOT_SOURCES = [
    ROOT / "execution_layer_v4" / "runtime" / "closed_trades.jsonl",
]

MAX_BYTES_PER_FILE = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024
MAX_SECONDS = 120
LOCK_FILE = MAINT / "state" / "jsonl_partition_mirror.lock"


def env_int(name: str, default: int) -> int:
    try:
        value = int(str(os.environ.get(name) or "").strip())
        return value if value > 0 else default
    except Exception:
        return default


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def source_name(path: Path) -> str:
    rel = path.relative_to(ROOT)
    return "__".join(rel.with_suffix("").parts)


def state_path(path: Path) -> Path:
    return STATE_DIR / f"{source_name(path)}.json"


def parse_dt(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
            n = int(value)
            if n > 10_000_000_000:
                return datetime.fromtimestamp(n / 1000, timezone.utc)
            return datetime.fromtimestamp(n, timezone.utc)
        text = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def row_date(row: dict[str, Any], fallback: datetime) -> str:
    candidates = [
        row.get("event_at"),
        row.get("updated_at"),
        row.get("created_at"),
        row.get("run_started_at"),
        row.get("signal_source_updated_at"),
        row.get("time"),
        row.get("closed_at"),
        row.get("opened_at"),
        row.get("timestamp"),
        row.get("ts"),
    ]
    features = row.get("features") if isinstance(row.get("features"), dict) else {}
    candidates.extend([features.get("open_time"), features.get("close_time"), row.get("open_time"), row.get("close_time")])
    for value in candidates:
        dt = parse_dt(value)
        if dt:
            return dt.date().isoformat()
    return fallback.date().isoformat()


def output_path(src: Path, day: str) -> Path:
    return OUT_ROOT / source_name(src) / f"{day}.jsonl"


def mirror_file(src: Path, total_budget: dict[str, int], deadline: float) -> dict[str, Any]:
    started = time.time()
    if not src.exists():
        return {"source": str(src), "exists": False, "status": "missing"}
    if total_budget["bytes"] >= total_budget["max_total_bytes"] or time.time() >= deadline:
        return {"source": str(src), "exists": True, "status": "deferred_budget_exhausted", "bytes_read": 0, "rows_mirrored": 0}

    stat = src.stat()
    st = read_json(state_path(src), {})
    offset = int(st.get("offset") or 0)
    inode = int(st.get("inode") or 0)
    if inode and inode != stat.st_ino:
        offset = 0
    if offset > stat.st_size:
        offset = 0

    bytes_read = 0
    rows = 0
    bad_rows = 0
    fallback = datetime.fromtimestamp(stat.st_mtime, timezone.utc)
    out_handles: dict[Path, Any] = {}
    last_offset = offset
    status = "caught_up"
    try:
        with src.open("rb") as handle:
            handle.seek(offset)
            while True:
                if bytes_read >= total_budget["max_bytes_per_file"] or total_budget["bytes"] >= total_budget["max_total_bytes"] or time.time() >= deadline:
                    status = "partial"
                    break
                line = handle.readline()
                if not line:
                    break
                last_offset = handle.tell()
                bytes_read += len(line)
                total_budget["bytes"] += len(line)
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except Exception:
                    bad_rows += 1
                    continue
                if not isinstance(row, dict):
                    bad_rows += 1
                    continue
                day = row_date(row, fallback)
                out = output_path(src, day)
                if out not in out_handles:
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out_handles[out] = out.open("ab")
                out_handles[out].write(line if line.endswith(b"\n") else line + b"\n")
                rows += 1
    finally:
        for handle in out_handles.values():
            handle.close()

    if bytes_read > 0 or last_offset >= stat.st_size:
        atomic_write(
            state_path(src),
            {
                "updated_at": utc_now(),
                "source": str(src),
                "inode": stat.st_ino,
                "size_bytes": stat.st_size,
                "offset": last_offset,
                "caught_up": last_offset >= stat.st_size,
            },
        )
    return {
        "source": str(src),
        "exists": True,
        "status": status,
        "size_bytes": stat.st_size,
        "offset_before": offset,
        "offset_after": last_offset,
        "bytes_read": bytes_read,
        "rows_mirrored": rows,
        "bad_rows": bad_rows,
        "elapsed_seconds": round(time.time() - started, 3),
    }


def snapshot_unique_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        str(row.get("id") or ""),
        str(row.get("symbol") or "").upper(),
        str(row.get("plan_hash") or ""),
        str(row.get("closed_at") or row.get("updated_at") or ""),
        str(row.get("outcome") or ""),
        str(row.get("net_pnl_usdt") or row.get("realized_pnl_usdt") or ""),
    )


def snapshot_sort_key(row: dict[str, Any]) -> str:
    return str(row.get("updated_at") or row.get("closed_at") or "")


def snapshot_output_path(src: Path, root: Path, day: str) -> Path:
    return root / source_name(src) / f"{day}.jsonl"


def mirror_snapshot_file(src: Path) -> dict[str, Any]:
    started = time.time()
    if not src.exists():
        return {"source": str(src), "exists": False, "status": "missing", "mirror_type": "snapshot_rewrite"}
    stat = src.stat()
    fallback = datetime.fromtimestamp(stat.st_mtime, timezone.utc)
    rows_by_key: dict[tuple[Any, ...], bytes] = {}
    parsed_by_key: dict[tuple[Any, ...], dict[str, Any]] = {}
    read_rows = 0
    bad_rows = 0
    with src.open("rb") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except Exception:
                bad_rows += 1
                continue
            if not isinstance(row, dict):
                bad_rows += 1
                continue
            read_rows += 1
            key = snapshot_unique_key(row)
            current = parsed_by_key.get(key)
            if current is None or snapshot_sort_key(row) >= snapshot_sort_key(current):
                parsed_by_key[key] = row
                rows_by_key[key] = line if line.endswith(b"\n") else line + b"\n"

    target_dir = SNAPSHOT_ROOT / source_name(src)
    tmp_dir = target_dir.with_name(target_dir.name + f".tmp_{os.getpid()}")
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    out_handles: dict[Path, Any] = {}
    written_rows = 0
    try:
        for key, row in parsed_by_key.items():
            day = row_date(row, fallback)
            out = snapshot_output_path(src, tmp_dir.parent, day)
            out = tmp_dir / f"{day}.jsonl"
            if out not in out_handles:
                out.parent.mkdir(parents=True, exist_ok=True)
                out_handles[out] = out.open("ab")
            out_handles[out].write(rows_by_key[key])
            written_rows += 1
    finally:
        for handle in out_handles.values():
            handle.close()
    if target_dir.exists():
        shutil.rmtree(target_dir)
    tmp_dir.rename(target_dir)
    atomic_write(
        STATE_DIR / f"{source_name(src)}.snapshot.json",
        {
            "updated_at": utc_now(),
            "source": str(src),
            "inode": stat.st_ino,
            "size_bytes": stat.st_size,
            "rows_read": read_rows,
            "rows_written": written_rows,
            "bad_rows": bad_rows,
            "snapshot_dir": str(target_dir),
        },
    )
    return {
        "source": str(src),
        "exists": True,
        "status": "snapshot_rewritten",
        "mirror_type": "snapshot_rewrite",
        "size_bytes": stat.st_size,
        "rows_read": read_rows,
        "rows_mirrored": written_rows,
        "bad_rows": bad_rows,
        "snapshot_dir": str(target_dir),
        "elapsed_seconds": round(time.time() - started, 3),
    }


def main() -> int:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    max_bytes_per_file = env_int("JSONL_MIRROR_MAX_BYTES_PER_FILE", MAX_BYTES_PER_FILE)
    max_total_bytes = env_int("JSONL_MIRROR_MAX_TOTAL_BYTES", MAX_TOTAL_BYTES)
    max_seconds = env_int("JSONL_MIRROR_MAX_SECONDS", MAX_SECONDS)
    total_budget = {
        "bytes": 0,
        "max_bytes_per_file": max_bytes_per_file,
        "max_total_bytes": max_total_bytes,
    }
    deadline = time.time() + max_seconds
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOCK_FILE.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            report = {
                "updated_at": utc_now(),
                "action": "maintenance_jsonl_partition_mirror",
                "mode": "read_only_source_incremental_mirror",
                "status": "skipped_lock_held",
                "output_root": str(OUT_ROOT),
                "snapshot_root": str(SNAPSHOT_ROOT),
            }
            atomic_write(REPORT, report)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        rows = [mirror_file(src, total_budget, deadline) for src in APPEND_SOURCES]
        snapshot_rows = [mirror_snapshot_file(src) for src in SNAPSHOT_SOURCES]
        rows.extend(snapshot_rows)
    report = {
        "updated_at": utc_now(),
        "action": "maintenance_jsonl_partition_mirror",
        "mode": "read_only_source_incremental_mirror",
        "output_root": str(OUT_ROOT),
        "max_bytes_per_file": max_bytes_per_file,
        "max_total_bytes": max_total_bytes,
        "max_seconds": max_seconds,
        "total_bytes_read": total_budget["bytes"],
        "rows": rows,
    }
    atomic_write(REPORT, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
