"""Read-only materializer for CPC entry-quality forward telemetry.

This module owns only a research input bundle.  It never imports execution
code, opens the CPC reservation database, or writes Collector/CPC/V4 state.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Mapping

from .cpc_entry_quality_forward_telemetry import (
    FIVE_MINUTES_MS,
    INPUT_SCHEMA_VERSION,
    MAX_BARS,
    MAX_CANDIDATES,
    canonical_bytes,
)
from .cpc_entry_quality_forward_context import (
    receipt_aware_closed_trades,
    select_active_positions,
)
from .shared_public_store import SharedPublicStore

FEATURE_PATH = Path("research_lab/runtime/cpc_feature_snapshot.json")
POOL_PATH = Path("research_lab/runtime/cpc_portfolio_candidate_pool.json")
ARTIFACT_DIR = Path("research_lab/runtime/cpc_artifacts")
COLLECTOR_KLINES = Path("ws_collector/data/klines")
DEFAULT_OUTPUT = Path("research_lab/runtime/cpc_entry_quality_telemetry_input.json")
MAX_TAIL_BYTES = 8 * 1024 * 1024
MAX_TAIL_LINES = 8192
CARRY_UNEVALUATED_GRACE_MS = FIVE_MINUTES_MS + 120_000
CARRY_EVALUATED_MS = 3_600_000
OFFICIAL_5M_ENDPOINT = "https://fapi.binance.com/fapi/v1/klines"
MAX_PUBLIC_5M_REQUESTS = 8


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _read_json_bytes(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError(f"not_json_object:{path.name}")
    return value, raw


def _stable_snapshot_and_pool(root: Path, attempts: int = 4) -> tuple[dict[str, Any], dict[str, Any], str, str]:
    """Double-read both independently replaced files and require one identity."""
    if type(attempts) is not int or attempts < 1:
        raise ValueError("invalid_attempts")
    feature_path, pool_path = root / FEATURE_PATH, root / POOL_PATH
    for attempt in range(attempts):
        first_feature, first_feature_raw = _read_json_bytes(feature_path)
        first_pool, first_pool_raw = _read_json_bytes(pool_path)
        second_feature, second_feature_raw = _read_json_bytes(feature_path)
        second_pool, second_pool_raw = _read_json_bytes(pool_path)
        stable = first_feature_raw == second_feature_raw and first_pool_raw == second_pool_raw
        joined = (
            first_feature.get("snapshot_id") == first_pool.get("snapshot_id")
            and first_feature.get("decision_time") == first_pool.get("decision_time")
            and first_feature.get("version") == "CPCFeatureSnapshotV1"
            and first_pool.get("version") == "CPCDemoPortfolioDecisionV2"
        )
        if stable and joined:
            return first_feature, first_pool, _sha256(first_feature_raw), _sha256(first_pool_raw)
        if attempt + 1 < attempts:
            time.sleep(0.05)
    raise RuntimeError("unstable_or_mismatched_feature_candidate_snapshot")


def _finite(value: Any) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("non_finite_ohlc")
    return number


def _normalize_public_bar(row: Mapping[str, Any], symbol: str) -> dict[str, Any]:
    return {
        "symbol": symbol,
        "open_time": int(row["open_time"]),
        "close_time": int(row["close_time"]),
        "received_at_ms": int(row["received_at_ms"]),
        "open": _finite(row["open"]),
        "high": _finite(row["high"]),
        "low": _finite(row["low"]),
        "close": _finite(row["close"]),
        "closed": bool(row.get("closed", True)),
        "source_ref": str(row.get("source_ref") or ""),
        "market_environment": str(row.get("market_environment") or "binance_usdm_public"),
    }


def _bounded_tail(path: Path) -> list[bytes]:
    if not path.is_file():
        return []
    size = path.stat().st_size
    with path.open("rb") as handle:
        start = max(0, size - MAX_TAIL_BYTES)
        handle.seek(start)
        if start:
            handle.readline()
        lines = handle.readlines()
    return lines[-MAX_TAIL_LINES:]


def _fetch_official_first_closed_5m(
    symbol: str, decision_time: int, *, received_at_ms: int,
) -> tuple[dict[str, Any] | None, str]:
    """Fetch one exact post-decision bar from Binance's public USD-M API.

    This is a bounded, anonymous read fallback for symbols outside the
    Collector's active universe.  It has no exchange-write or credential
    surface and deliberately preserves public-market provenance.
    """
    expected_open = decision_time + 1
    expected_close = expected_open + FIVE_MINUTES_MS - 1
    query = urllib.parse.urlencode({
        "symbol": symbol, "interval": "5m", "startTime": expected_open,
        "endTime": expected_close, "limit": 1,
    })
    ref = f"binance-usdm-public-rest-5m:{symbol}:{expected_open}"
    with urllib.request.urlopen(f"{OFFICIAL_5M_ENDPOINT}?{query}", timeout=5) as response:
        payload = json.load(response)
    if not isinstance(payload, list) or not payload:
        return None, ref
    raw = payload[0]
    if not isinstance(raw, list) or len(raw) < 7:
        raise ValueError(f"invalid_public_5m_payload:{symbol}:{expected_open}")
    row = {
        "symbol": symbol, "open_time": int(raw[0]), "close_time": int(raw[6]),
        "received_at_ms": int(received_at_ms),
        "open": _finite(raw[1]), "high": _finite(raw[2]),
        "low": _finite(raw[3]), "close": _finite(raw[4]), "closed": True,
    }
    if row["open_time"] != expected_open or row["close_time"] != expected_close:
        raise ValueError(f"unexpected_public_5m_identity:{symbol}:{expected_open}")
    if min(row[name] for name in ("open", "high", "low", "close")) <= 0 \
            or row["low"] > min(row["open"], row["close"]) \
            or row["high"] < max(row["open"], row["close"]):
        raise ValueError(f"invalid_public_5m_ohlc:{symbol}:{expected_open}")
    return row, ref


def _first_closed_5m(
    root: Path, symbol: str, decision_time: int, *, now_ms: int | None = None,
    public_fetcher: Callable[..., tuple[dict[str, Any] | None, str]] | None = None,
) -> tuple[dict[str, Any] | None, str]:
    expected_open = decision_time + 1
    expected_close = expected_open + FIVE_MINUTES_MS - 1
    path = root / COLLECTOR_KLINES / symbol / "5m.jsonl"
    matches: list[dict[str, Any]] = []
    for raw in _bounded_tail(path):
        if not raw.endswith(b"\n"):
            continue
        try:
            row = json.loads(raw)
            if not isinstance(row, dict) or int(row.get("open_time")) != expected_open:
                continue
            receipt_seconds = row.get("received_at", row.get("cached_at"))
            receipt_ms = int(float(receipt_seconds) * 1000)
            candidate = {
                "symbol": symbol,
                "open_time": int(row["open_time"]),
                "close_time": int(row["close_time"]),
                "received_at_ms": receipt_ms,
                "open": _finite(row["open"]), "high": _finite(row["high"]),
                "low": _finite(row["low"]), "close": _finite(row["close"]),
                "closed": bool(row.get("closed")),
            }
            if candidate["close_time"] != expected_close or not candidate["closed"]:
                continue
            matches.append(candidate)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            continue
    identities = {
        (row["open_time"], row["close_time"], row["open"], row["high"], row["low"], row["close"])
        for row in matches
    }
    if len(identities) > 1:
        raise RuntimeError(f"conflicting_first_closed_5m:{symbol}:{expected_open}")
    selected = min(matches, key=lambda row: row["received_at_ms"]) if matches else None
    ref = f"collector-public-5m:{path.as_posix()}:{expected_open}"
    if selected is not None or public_fetcher is None or now_ms is None \
            or now_ms <= expected_close:
        return selected, ref
    return public_fetcher(symbol, decision_time, received_at_ms=now_ms)


def _artifact(root: Path, candidate_id: str) -> tuple[dict[str, Any], str]:
    path = root / ARTIFACT_DIR / f"{candidate_id}.json"
    if not path.is_file():
        return {}, f"missing:{path.as_posix()}"
    value, raw = _read_json_bytes(path)
    value_again, raw_again = _read_json_bytes(path)
    if raw != raw_again:
        raise RuntimeError(f"unstable_candidate_artifact:{candidate_id}")
    embedded = value_again.get("candidate")
    if (not isinstance(embedded, Mapping)
            or embedded.get("candidate_id") != candidate_id):
        raise ValueError(f"artifact_candidate_mismatch:{candidate_id}")
    return value, f"sha256:{_sha256(raw)}:{path.as_posix()}"


def _logical_as_of(now_ms: int, candidates: list[Mapping[str, Any]], first_5m: list[dict[str, Any] | None]) -> int:
    """Use a stable causal phase clock so unchanged polling is byte-idempotent."""
    values: list[int] = []
    for candidate, bar in zip(candidates, first_5m):
        decision = int(candidate["decision_time"])
        expected_close = decision + FIVE_MINUTES_MS
        if bar is not None:
            values.append(int(bar["received_at_ms"]))
        elif now_ms > expected_close:
            # A candidate may be published after the first 5m close while OI
            # or another causal dependency is completing.  The phase clock
            # must never move behind knowledge already present at candidate
            # publication.
            values.append(max(int(candidate["as_of_ms"]), expected_close + 1))
        else:
            values.append(int(candidate["as_of_ms"]))
    return max(values, default=now_ms)


def _previous_entries(root: Path) -> list[dict[str, Any]]:
    """Read the last materialized bundle as bounded reconciliation state."""
    path = root / DEFAULT_OUTPUT
    if not path.is_file():
        return []
    try:
        value, _ = _read_json_bytes(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return []
    if value.get("schema_version") != INPUT_SCHEMA_VERSION:
        return []
    fallback_snapshot = value.get("source_snapshot")
    compact_fallback = _compact_snapshot(fallback_snapshot)
    result = []
    for raw in value.get("candidates") or []:
        if not isinstance(raw, Mapping) or not isinstance(raw.get("candidate"), Mapping):
            continue
        entry = dict(raw)
        if "source_snapshot" not in entry and compact_fallback is not None:
            entry["source_snapshot"] = compact_fallback
        result.append(entry)
    return result[:MAX_CANDIDATES]


def _compact_snapshot(raw: Any) -> dict[str, Any] | None:
    """Retain only the fields needed for causal breadth on carried entries."""
    if not isinstance(raw, Mapping) or raw.get("version") != "CPCFeatureSnapshotV1" \
            or not isinstance(raw.get("rows"), list):
        return None
    return {
        "version": "CPCFeatureSnapshotV1",
        "snapshot_id": raw.get("snapshot_id"),
        "decision_time": raw.get("decision_time"),
        "rows": [
            {"symbol": row.get("symbol"), "return_12": row.get("return_12")}
            for row in raw["rows"] if isinstance(row, Mapping)
        ],
    }


def _refresh_carried_entry(root: Path, raw: Mapping[str, Any], *, now_ms: int,
                           public_fetcher: Callable[..., tuple[dict[str, Any] | None, str]] | None = None,
                           ) -> dict[str, Any] | None:
    candidate = raw.get("candidate")
    if not isinstance(candidate, Mapping):
        return None
    candidate_id, symbol = candidate.get("candidate_id"), candidate.get("symbol")
    try:
        decision_time = int(candidate["decision_time"])
    except (KeyError, TypeError, ValueError):
        return None
    if not isinstance(candidate_id, str) or not isinstance(symbol, str):
        return None
    artifact, artifact_ref = _artifact(root, candidate_id)
    evaluated = bool(artifact) or bool(raw.get("artifact"))
    expiry = decision_time + (CARRY_EVALUATED_MS if evaluated else CARRY_UNEVALUATED_GRACE_MS)
    if now_ms > expiry:
        return None
    first_bar = raw.get("first_closed_5m")
    first_ref = str((raw.get("source_refs") or {}).get("first_closed_5m") or "")
    if not isinstance(first_bar, Mapping):
        first_bar, first_ref = _first_closed_5m(
            root, symbol, decision_time, now_ms=now_ms,
            public_fetcher=public_fetcher)
    else:
        first_bar = dict(first_bar)
    entry = dict(raw)
    entry["candidate"] = dict(candidate)
    entry["artifact"] = artifact
    entry["first_closed_5m"] = first_bar
    refs = dict(raw.get("source_refs") or {})
    refs["artifact"], refs["first_closed_5m"] = artifact_ref, first_ref
    entry["source_refs"] = refs
    return entry


def build_input_bundle(root: Path, *, now_ms: int | None = None,
                       context_capture: Mapping[str, Any] | None = None) -> dict[str, Any]:
    root = Path(root).resolve()
    now_ms = time.time_ns() // 1_000_000 if now_ms is None else int(now_ms)
    snapshot, pool, feature_hash, pool_hash = _stable_snapshot_and_pool(root)
    if snapshot.get("version") != "CPCFeatureSnapshotV1":
        raise ValueError("unsupported_feature_snapshot")
    candidates = pool.get("candidates")
    if not isinstance(candidates, list) or len(candidates) > MAX_CANDIDATES:
        raise ValueError("candidate_pool_out_of_bounds")
    previous_entries = _previous_entries(root)
    previous_by_id = {
        str(entry["candidate"]["candidate_id"]): entry for entry in previous_entries
        if isinstance(entry.get("candidate"), Mapping)
        and isinstance(entry["candidate"].get("candidate_id"), str)
    }
    request_count = 0

    def bounded_fetch(symbol: str, decision_time: int, *, received_at_ms: int
                      ) -> tuple[dict[str, Any] | None, str]:
        nonlocal request_count
        if request_count >= MAX_PUBLIC_5M_REQUESTS:
            return None, f"public-rest-budget-exhausted:{symbol}:{decision_time + 1}"
        request_count += 1
        return _fetch_official_first_closed_5m(
            symbol, decision_time, received_at_ms=received_at_ms)

    normalized_candidates: list[Mapping[str, Any]] = []
    first_bars: list[dict[str, Any] | None] = []
    first_refs: list[str] = []
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            raise ValueError("invalid_candidate")
        if candidate.get("snapshot_id") != snapshot.get("snapshot_id"):
            raise ValueError("candidate_snapshot_mismatch")
        symbol, candidate_id = candidate.get("symbol"), candidate.get("candidate_id")
        if not isinstance(symbol, str) or not isinstance(candidate_id, str):
            raise ValueError("candidate_identity_missing")
        previous = previous_by_id.get(candidate_id) or {}
        bar = previous.get("first_closed_5m")
        ref = str((previous.get("source_refs") or {}).get("first_closed_5m") or "")
        if not isinstance(bar, Mapping):
            bar, ref = _first_closed_5m(
                root, symbol, int(candidate["decision_time"]), now_ms=now_ms,
                public_fetcher=bounded_fetch)
        else:
            bar = dict(bar)
        normalized_candidates.append(candidate)
        first_bars.append(bar)
        first_refs.append(ref)
    telemetry_as_of_ms = _logical_as_of(now_ms, normalized_candidates, first_bars)

    symbols = sorted({str(row["symbol"]) for row in normalized_candidates} | {"BTCUSDT"})
    histories: dict[str, list[dict[str, Any]]] = {}
    with SharedPublicStore(root, readonly=True) as store:
        with store.snapshot_read():
            for symbol in symbols:
                histories[symbol] = [
                    _normalize_public_bar(row, symbol)
                    for row in store.recent("klines", symbol, MAX_BARS)
                ]

    entries: list[dict[str, Any]] = []
    for candidate, first_bar, first_ref in zip(normalized_candidates, first_bars, first_refs):
        symbol, candidate_id = str(candidate["symbol"]), str(candidate["candidate_id"])
        candidate_as_of = int(candidate["as_of_ms"])
        decision_time = int(candidate["decision_time"])
        artifact, artifact_ref = _artifact(root, candidate_id)
        active_positions, active_positions_ref = select_active_positions(
            root, as_of_ms=candidate_as_of)
        closed_trades, closed_trades_ref = receipt_aware_closed_trades(
            root, decision_time=decision_time, as_of_ms=candidate_as_of)
        entries.append({
            "candidate": dict(candidate),
            "artifact": artifact,
            "decision_bars_1h": histories.get(symbol, []),
            "btc_bars_1h": histories.get("BTCUSDT", []),
            "first_closed_5m": first_bar,
            "active_positions": active_positions,
            "closed_trades": closed_trades,
            "source_refs": {
                "decision_bars_1h": f"shared-public-ro:{symbol}:klines",
                "btc_bars_1h": "shared-public-ro:BTCUSDT:klines",
                "first_closed_5m": first_ref,
                "active_positions": active_positions_ref,
                "closed_trades": closed_trades_ref,
                "artifact": artifact_ref,
            },
        })
    current_ids = {str(entry["candidate"]["candidate_id"]) for entry in entries}
    carried: list[dict[str, Any]] = []
    for previous in previous_entries:
        previous_candidate = previous.get("candidate") or {}
        if previous_candidate.get("candidate_id") in current_ids:
            continue
        refreshed = _refresh_carried_entry(
            root, previous, now_ms=now_ms, public_fetcher=bounded_fetch)
        if refreshed is not None:
            carried.append(refreshed)
    # Evaluated candidates are the scarce evidence.  Keep them first, then the
    # newest pending candidates, while preserving the hard projector bound.
    carried.sort(key=lambda entry: (
        0 if entry.get("artifact") else 1,
        -int(entry["candidate"].get("as_of_ms") or 0),
        str(entry["candidate"].get("candidate_id") or ""),
    ))
    available = max(0, MAX_CANDIDATES - len(entries))
    dropped_carried = max(0, len(carried) - available)
    entries.extend(carried[:available])
    all_candidates = [entry["candidate"] for entry in entries]
    all_first_bars = [entry.get("first_closed_5m") for entry in entries]
    telemetry_as_of_ms = _logical_as_of(now_ms, all_candidates, all_first_bars)
    return {
        "schema_version": INPUT_SCHEMA_VERSION,
        "telemetry_as_of_ms": telemetry_as_of_ms,
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "source_snapshot": snapshot,
        "candidates": entries,
        "materializer": {
            "schema_version": "CPCEntryQualityTelemetryMaterializerV1",
            "feature_sha256": feature_hash,
            "candidate_pool_sha256": pool_hash,
            "public_1h_environment": "binance_usdm_public",
            "confirmation_5m_environment": "binance_usdm_public_collector_or_rest",
            "active_risk_quality": (
                "OK" if entries and all(entry.get("active_positions") is not None
                                        for entry in entries) else "MISSING"
            ),
            "closed_trade_knowledge_quality": (
                "OK" if entries and all(entry.get("closed_trades") is not None
                                        for entry in entries) else "MISSING"
            ),
            # Keep only stable health semantics in the bundle. Per-poll capture
            # timestamps/hashes live in the bounded history; including them
            # here would manufacture a new observation for an unchanged
            # candidate every minute.
            "context_capture": {
                "status": str((context_capture or {}).get("status") or "NOT_RUN"),
                **({"reason": str(context_capture["reason"])}
                   if context_capture and context_capture.get("reason") else {}),
            },
            "current_candidates": len(normalized_candidates),
            "carried_candidates": min(len(carried), available),
            "dropped_carried_candidates": dropped_carried,
            "reconciliation_policy": "carry_to_first_5m_plus_2m_or_1h_when_artifact_exists_v1",
        },
    }


def write_if_changed(path: Path, bundle: Mapping[str, Any]) -> bool:
    payload = canonical_bytes(bundle) + b"\n"
    if path.is_file() and path.read_bytes() == payload:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    try:
        with temporary.open("wb") as handle:
            handle.write(payload); handle.flush(); os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()
    return True
