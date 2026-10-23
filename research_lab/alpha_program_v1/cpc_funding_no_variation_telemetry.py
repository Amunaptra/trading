"""Read-only CPC funding quality projector.

The projector reads one already-published CPC feature snapshot and emits only
bounded research telemetry.  It has no imports from decision, portfolio,
execution, V4 or Collector modules and never rewrites its source.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from collections.abc import Mapping
from typing import Any

SCHEMA_VERSION = "CPCFundingNoVariationTelemetryV1"
SOURCE_VERSION = "CPCFeatureSnapshotV1"
MAX_UNIVERSE = 1024
MAX_FUNDING_AGE_MS = 9 * 60 * 60 * 1000


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _finite_number(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _classify(row: Mapping[str, Any]) -> str:
    age = row.get("funding_asof_age_ms")
    if not _finite_number(age) or age < 0:
        return "UNRESOLVED_NULL"
    if age > MAX_FUNDING_AGE_MS:
        return "STALE"
    value = row.get("funding_z30")
    explicit_quality = row.get("funding_quality")
    if explicit_quality == "NO_VARIATION":
        return "NO_VARIATION_PROVEN"
    if explicit_quality == "DEFINED" and _finite_number(value):
        return "DEFINED"
    if explicit_quality is not None:
        return "UNRESOLVED_NULL"
    if _finite_number(value):
        return "DEFINED"
    source_refs = row.get("source_refs")
    funding = source_refs.get("funding") if isinstance(source_refs, Mapping) else None
    dependency_count = funding.get("dependency_count") if isinstance(funding, Mapping) else None
    if (
        value is None
        and isinstance(funding, Mapping)
        and funding.get("quality") == "VALID"
        and type(dependency_count) is int
        and 21 <= dependency_count <= 31
    ):
        # Current frozen producer accepts finite inputs, requires >=20 priors,
        # and returns null after that only for zero variance/non-finite math.
        # Funding magnitudes in this bounded source are finite decimals; retain
        # the explicit PROVEN suffix so this is never mistaken for a decision.
        return "NO_VARIATION_PROVEN"
    return "UNRESOLVED_NULL"


def project_snapshot(snapshot: Mapping[str, Any], *, source_sha256: str) -> dict[str, Any]:
    if not isinstance(snapshot, Mapping) or snapshot.get("version") != SOURCE_VERSION:
        raise ValueError("unsupported_source_snapshot")
    rows = snapshot.get("rows")
    if not isinstance(rows, list) or not 0 <= len(rows) <= MAX_UNIVERSE:
        raise ValueError("source_universe_out_of_bounds")
    if snapshot.get("universe_count") != len(rows):
        raise ValueError("source_universe_count_mismatch")
    symbols: list[str] = []
    states: dict[str, list[str]] = {}
    counts: Counter[str] = Counter()
    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError("invalid_source_row")
        symbol = row.get("symbol")
        if not isinstance(symbol, str) or not symbol or symbol != symbol.strip().upper():
            raise ValueError("invalid_source_symbol")
        symbols.append(symbol)
        state = _classify(row)
        counts[state] += 1
        states.setdefault(state, []).append(symbol)
    if len(set(symbols)) != len(symbols):
        raise ValueError("duplicate_source_symbol")
    for values in states.values():
        values.sort()
    no_variation = states.get("NO_VARIATION_PROVEN", [])
    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "research_only": True,
        "telemetry_only": True,
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "eligible_for_execution": False,
        "source_snapshot_id": snapshot.get("snapshot_id"),
        "source_file_sha256": source_sha256,
        "decision_time": snapshot.get("decision_time"),
        "as_of_ms": snapshot.get("as_of_ms"),
        "universe_count": len(rows),
        "classification_counts": dict(sorted(counts.items())),
        "no_variation_symbols": no_variation,
        "no_variation_symbols_sha256": hashlib.sha256(
            canonical_bytes(no_variation)
        ).hexdigest(),
        "symbol_limit": MAX_UNIVERSE,
        "truncated": False,
        "interpretation": (
            "Observation only. NO_VARIATION_PROVEN does not alter funding_z30, "
            "candidate eligibility, ranking, allocation or execution."
        ),
    }
    payload["observation_id"] = hashlib.sha256(canonical_bytes(payload)).hexdigest()
    return payload
