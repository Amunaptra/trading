#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sqlite3
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np


ROOT = Path("/srv/ai-server/trading")
DEFAULT_DB = ROOT / "data_lake/project_memory/project_memory.sqlite"
DEFAULT_OUT = ROOT / "research_lab/reports/project_memory_query_latest.json"
EMBED_URL = "http://127.0.0.1:11434/api/embed"
MODEL = "nomic-embed-text-v2-moe:latest"


def embed_query(text: str, timeout: int = 60) -> np.ndarray:
    body = json.dumps({
        "model": MODEL,
        "input": text,
        "keep_alive": "5m",
    }).encode("utf-8")
    req = urllib.request.Request(EMBED_URL, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as res:
        payload = json.loads(res.read().decode("utf-8"))
    vectors = payload.get("embeddings") or []
    if not vectors:
        raise RuntimeError("embedding_query_empty")
    return np.asarray(vectors[0], dtype=np.float32)


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom <= 0:
        return 0.0
    return float(np.dot(a, b) / denom)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Query local project memory index.")
    parser.add_argument("query", nargs="?", default=None)
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--top-k", type=int, default=8)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--max-text-chars", type=int, default=900)
    parser.add_argument("--json", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    query = args.query or input("query> ").strip()
    qvec = embed_query(query)
    con = sqlite3.connect(args.db)
    rows = con.execute("select id, embedding, dim from chunks").fetchall()
    
    scored: list[tuple[float, int]] = []
    for chunk_id, blob, dim in rows:
        vec = np.frombuffer(blob, dtype=np.float32)
        if vec.shape[0] != dim:
            continue
        score = cosine(qvec, vec)
        scored.append((score, chunk_id))
        
    scored.sort(key=lambda x: x[0], reverse=True)
    top_matches = scored[:args.top_k]
    
    matches: list[dict[str, Any]] = []
    if top_matches:
        ids = [item[1] for item in top_matches]
        placeholders = ",".join("?" for _ in ids)
        details = con.execute(
            f"select id, source_path, chunk_index, text, updated_at from chunks where id in ({placeholders})",
            ids
        ).fetchall()
        
        detail_map = {
            row[0]: (row[1], row[2], row[3], row[4])
            for row in details
        }
        
        for score, chunk_id in top_matches:
            if chunk_id in detail_map:
                source_path, chunk_index, text, updated_at = detail_map[chunk_id]
                matches.append({
                    "score": score,
                    "source_path": source_path,
                    "chunk_index": chunk_index,
                    "updated_at": updated_at,
                    "text": str(text)[: args.max_text_chars],
                })
                
    payload = {
        "schema_version": "project_memory_query_v1",
        "query": query,
        "model": MODEL,
        "db": args.db,
        "top_k": args.top_k,
        "matches": matches,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for idx, row in enumerate(payload["matches"], 1):
            print(f"{idx}. {row['score']:.4f} {row['source_path']}#{row['chunk_index']}")
            print(row["text"].replace("\n", " ")[:240])
            print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
