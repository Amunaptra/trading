"""Read append-only, hash-chained JSONL sources with fail-closed integrity checks.

Every module in the Development-readiness and measurement layer (phases 1,
3, 4, 5) reads the same three shared raw sources -- force-order events,
force-order connection coverage, and 5-minute open interest.  This module
centralizes the predecessor-hash-chain verification so a tampered or
corrupted partition is never silently trusted by more than one caller: a
broken chain yields an empty row set plus an explicit ``ok: False`` status
rather than raising past the caller or fabricating partial data.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from .liquidation_stabilization_forward_capture import verify_chain


def read_chained_rows(paths: Iterable[Path]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in sorted(paths):
        with path.open("r", encoding="utf-8") as handle:
            rows.extend(json.loads(line) for line in handle if line.strip())
    return rows


def chain_integrity_status(paths: list[Path]) -> dict[str, Any]:
    if not paths:
        return {"records": 0, "last_record_sha256": None, "ok": True, "error": None}
    try:
        result = verify_chain(paths)
        return {**result, "ok": True, "error": None}
    except (ValueError, KeyError, TypeError) as exc:
        # A malformed chain (broken hash, missing predecessor link, or a
        # corrupt/incomplete record) must fail closed, not crash the caller.
        return {"records": None, "last_record_sha256": None, "ok": False, "error": f"{type(exc).__name__}:{exc}"}


def load_verified_rows(paths: list[Path]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Return ``(rows, status)``. Rows are empty when the chain fails verification."""
    status = chain_integrity_status(paths)
    rows = read_chained_rows(paths) if status["ok"] else []
    return rows, status
