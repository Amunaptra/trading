#!/usr/bin/env python3
from __future__ import annotations

import argparse
from contextlib import nullcontext
try:
    import fcntl
except ModuleNotFoundError:  # pragma: no cover - production indexer runs on Linux
    fcntl = None  # type: ignore[assignment]
import hashlib
import json
import os
import sqlite3
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path("/srv/ai-server/trading")
DEFAULT_DB = ROOT / "data_lake/project_memory/project_memory.sqlite"
DEFAULT_MANIFEST = ROOT / "data_lake/project_memory/project_memory_manifest.json"
DEFAULT_STATUS = ROOT / "data_lake/project_memory/project_memory_index_status.json"
DEFAULT_LOCK = Path("/tmp/trading_local_llm_worker.lock")
EMBED_URL = "http://127.0.0.1:11434/api/embed"
MODEL = "nomic-embed-text-v2-moe:latest"

INCLUDE_SUFFIXES = {".md", ".txt", ".toml", ".service", ".timer"}  # .json cikarildi (churn-lu read-model snapshot pollution, 2026-07-15 Faz1)
HARD_EXCLUDE_PARTS = {
    ".venv",
    "__pycache__",
    "node_modules",
}
EXCLUDE_PARTS = {
    "runtime",
    "changelog/_archive",
    "data/archive",
    "features/btc_context",
    "reports/research_trade_archive",
    "reports/project_memory_",
    "reports/local_llm_worker_",
    "reports/local_llm_vram_release_",
}
STALE_SOURCE_DIR_NAMES = {
    "backup",
    "backups",
}
STALE_SOURCE_PREFIXES = (
    "tmp_",
    "_tmp",
)
DISCOVERY_PRUNE_DIR_NAMES = {
    ".git",
    ".venv",
    "__pycache__",
    "backup",
    "backups",
    "data",
    "data_lake",
    "node_modules",
    "runtime",
    "tmp",
}
INCLUDE_NAMES = {
    "AGENTS.md",
    "CHANGELOG_AFTER_FULL_BACKUP.md",
    "DATA_ARCHITECTURE_STABILIZATION_PLAN.md",
    "DB_MIGRATION_FULL_LAYER_AUDIT_20260606.md",
    "DB_REPORT_MIGRATION_ARCHITECTURE.md",
    "EVENT_BUS_PILOT_PLAN.md",
    "PROJECT_SYSTEM_PROMPT.md",
    "RUNTIME_SCHEMA_CONTRACT_DRAFT.md",
    "SHADOW_V4_SYNCHRONIZATION_FIX_20260607.md",
    "TRADING_SYSTEM_FULL_HANDOFF_20260601.md",
    "UI_API_DEPENDENCY_MAP.md",
}
MEMORY_NAME_KEYWORDS = (
    "gunluk",
    "günlük",
    "journal",
    "worklog",
    "handoff",
    "session",
    "calisma",
    "çalışma",
    "todo",
)
INCLUDE_DIR_PREFIXES = (
    "changelog/",
    "old_doc/",
    "system_prompts/",
    "docs/",
    "execution_layer_v3/",
    "execution_layer_v4/notes/",
    "execution_layer_v4/reports/",
    "execution_layer_v4/systemd/",
    "research_lab/reports/",
    "signal_layer/reports/",
    "signal_layer/systemd/",
    "ui_layer/notes/",
    "ws_collector/systemd/",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def should_index(path: Path) -> bool:
    rel = path.relative_to(ROOT).as_posix()
    rel_parts = rel.split("/")
    if any(part in rel_parts for part in HARD_EXCLUDE_PARTS):
        return False
    if any(part in STALE_SOURCE_DIR_NAMES for part in rel_parts):
        return False
    if any(part.startswith(STALE_SOURCE_PREFIXES) for part in rel_parts):
        return False
    if path.name == "CHANGELOG_AFTER_FULL_BACKUP.md" and rel != "CHANGELOG_AFTER_FULL_BACKUP.md":
        return False
    if path.suffix.lower() in {".md", ".txt"}:
        lower_rel = rel.lower()
        lower_name = path.name.lower()
        if "/runtime/notes/" in lower_rel:
            return True
        if any(keyword in lower_name for keyword in MEMORY_NAME_KEYWORDS):
            return True
    if rel.startswith("old_doc/") and path.suffix.lower() in {".md", ".txt", ".sh"}:
        return True
    if any(
        (excluded in rel_parts if "/" not in excluded else rel == excluded or rel.startswith(excluded.rstrip("/") + "/"))
        for excluded in EXCLUDE_PARTS
    ):
        return False
    if path.name in INCLUDE_NAMES:
        return True
    if rel.startswith(INCLUDE_DIR_PREFIXES) and path.suffix.lower() in INCLUDE_SUFFIXES:
        return True
    return False


def iter_sources(max_file_bytes: int) -> list[Path]:
    out: list[Path] = []
    for directory, dir_names, file_names in os.walk(ROOT):
        dir_names[:] = [
            name for name in dir_names
            if name not in DISCOVERY_PRUNE_DIR_NAMES and not name.startswith(STALE_SOURCE_PREFIXES)
        ]
        base = Path(directory)
        for name in file_names:
            path = base / name
            if not should_index(path):
                continue
            try:
                if path.stat().st_size > max_file_bytes:
                    continue
            except OSError:
                continue
            out.append(path)
    return sorted(out)


def chunk_text(text: str, max_chars: int, overlap: int) -> list[str]:
    text = "\n".join(line.rstrip() for line in text.splitlines())
    if len(text) <= max_chars:
        return [text] if text.strip() else []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + max_chars)
        cut = text.rfind("\n\n", start, end)
        if cut <= start + max_chars // 2:
            cut = end
        chunk = text[start:cut].strip()
        if chunk:
            chunks.append(chunk)
        if cut >= len(text):
            break
        start = max(0, cut - overlap)
    return chunks


class ModelLock:
    def __init__(self, path: Path):
        self.path = path
        self.handle = None

    def __enter__(self) -> None:
        if fcntl is None:
            raise RuntimeError("fcntl_required_for_model_lock")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+", encoding="utf-8")
        fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX)

    def __exit__(self, *_exc: object) -> None:
        if fcntl is None:
            return
        if self.handle:
            fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
            self.handle.close()


def embed_batch(texts: list[str], timeout: int = 120) -> list[object]:
    import numpy as np

    body = json.dumps({
        "model": MODEL,
        "input": texts,
        "keep_alive": "5m",
    }).encode("utf-8")
    req = urllib.request.Request(EMBED_URL, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as res:
        payload = json.loads(res.read().decode("utf-8"))
    vectors = payload.get("embeddings") or []
    return [np.asarray(v, dtype=np.float32) for v in vectors]


def init_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path))
    con.execute("pragma journal_mode=wal")
    con.execute(
        """
        create table if not exists chunks (
          id integer primary key,
          source_path text not null,
          chunk_index integer not null,
          source_mtime real not null,
          source_size integer not null,
          content_hash text not null,
          text text not null,
          embedding blob not null,
          dim integer not null,
          updated_at text not null,
          unique(source_path, chunk_index)
        )
        """
    )
    con.execute("create index if not exists idx_chunks_source on chunks(source_path)")
    con.execute("create index if not exists idx_chunks_hash on chunks(content_hash)")
    return con


def prune_stale_source_chunks(
    con: sqlite3.Connection, source_path: str, current_chunk_count: int
) -> int:
    """Remove tail chunks left behind when an indexed source becomes shorter."""
    if current_chunk_count < 0:
        raise ValueError("current_chunk_count_must_be_non_negative")
    return con.execute(
        "delete from chunks where source_path=? and chunk_index>=?",
        (source_path, current_chunk_count),
    ).rowcount


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build local project memory index with nomic embeddings.")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--status", default=str(DEFAULT_STATUS))
    parser.add_argument("--max-file-bytes", type=int, default=1_500_000)
    parser.add_argument("--chunk-chars", type=int, default=1800)
    parser.add_argument("--overlap-chars", type=int, default=220)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--limit-files", type=int, default=0)
    parser.add_argument("--rebuild", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    db_path = Path(args.db)
    con = init_db(db_path)
    if args.rebuild:
        con.execute("delete from chunks")
        con.commit()
    sources = iter_sources(args.max_file_bytes)
    if args.limit_files:
        sources = sources[: args.limit_files]
    # De-list prune (2026-07-15 Faz1): artik indekslenmeyen kaynaklarin (or. .json snapshot)
    # eski chunk'larini sil; onceki indexer sadece upsert ediyordu, stale birikiyor idi.
    current_rels = {p.relative_to(ROOT).as_posix() for p in sources}
    existing_rels = [r[0] for r in con.execute("select distinct source_path from chunks").fetchall()]
    pruned = 0
    for rel in existing_rels:
        if rel not in current_rels:
            pruned += con.execute("delete from chunks where source_path=?", (rel,)).rowcount
    if pruned:
        con.commit()
    existing = {
        (row[0], row[1]): row[2]
        for row in con.execute("select source_path, chunk_index, content_hash from chunks").fetchall()
    }
    existing_source_meta = {
        row[0]: (float(row[1]), int(row[2]))
        for row in con.execute(
            "select source_path, max(source_mtime), max(source_size) from chunks group by source_path"
        ).fetchall()
    }
    rows_to_embed: list[dict[str, Any]] = []
    pruned_stale_source_chunks = 0
    for path in sources:
        rel = path.relative_to(ROOT).as_posix()
        try:
            stat = path.stat()
            if not args.rebuild and existing_source_meta.get(rel) == (float(stat.st_mtime), int(stat.st_size)):
                continue
            text = path.read_text(encoding="utf-8-sig", errors="ignore")
        except Exception:
            continue
        chunks = chunk_text(text, args.chunk_chars, args.overlap_chars)
        pruned_stale_source_chunks += prune_stale_source_chunks(con, rel, len(chunks))
        for idx, chunk in enumerate(chunks):
            h = sha256_text(chunk)
            if existing.get((rel, idx)) == h:
                continue
            rows_to_embed.append({
                "source_path": rel,
                "chunk_index": idx,
                "source_mtime": stat.st_mtime,
                "source_size": stat.st_size,
                "content_hash": h,
                "text": chunk,
            })

    if pruned_stale_source_chunks:
        con.commit()

    started = utc_now()
    embedded = 0
    with ModelLock(DEFAULT_LOCK) if rows_to_embed else nullcontext():
        for i in range(0, len(rows_to_embed), args.batch_size):
            batch = rows_to_embed[i : i + args.batch_size]
            vectors = embed_batch([row["text"] for row in batch])
            now = utc_now()
            for row, vec in zip(batch, vectors):
                con.execute(
                    """
                    insert into chunks(source_path, chunk_index, source_mtime, source_size, content_hash, text, embedding, dim, updated_at)
                    values(?,?,?,?,?,?,?,?,?)
                    on conflict(source_path, chunk_index) do update set
                      source_mtime=excluded.source_mtime,
                      source_size=excluded.source_size,
                      content_hash=excluded.content_hash,
                      text=excluded.text,
                      embedding=excluded.embedding,
                      dim=excluded.dim,
                      updated_at=excluded.updated_at
                    """,
                    (
                        row["source_path"],
                        row["chunk_index"],
                        row["source_mtime"],
                        row["source_size"],
                        row["content_hash"],
                        row["text"],
                        vec.tobytes(),
                        int(vec.shape[0]),
                        now,
                    ),
                )
                embedded += 1
            con.commit()
            time.sleep(0.1)

    total_chunks = con.execute("select count(*) from chunks").fetchone()[0]
    total_sources = con.execute("select count(distinct source_path) from chunks").fetchone()[0]
    payload = {
        "schema_version": "project_memory_index_v1",
        "updated_at": utc_now(),
        "started_at": started,
        "ok": True,
        "model": MODEL,
        "db_path": str(db_path),
        "source_root": str(ROOT),
        "source_files_seen": len(sources),
        "chunks_embedded_this_run": embedded,
        "total_chunks": total_chunks,
        "total_sources": total_sources,
        "excluded_runtime_history": True,
        "pruned_delisted_chunks": pruned,
        "pruned_stale_source_chunks": pruned_stale_source_chunks,
    }
    Path(args.manifest).parent.mkdir(parents=True, exist_ok=True)
    Path(args.manifest).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    Path(args.status).parent.mkdir(parents=True, exist_ok=True)
    Path(args.status).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
