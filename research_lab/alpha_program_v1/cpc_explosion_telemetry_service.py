"""One-shot, disabled-by-default EXPLOSION telemetry cycle (ZERO AUTHORITY).

Data flow (see ADR-CPC-EXPLOSION-TELEMETRY-005)::

    injected read-only sources ──► cpc_explosion_telemetry (pure score)
        ──► history: data_lake/research/cpc_explosion_telemetry_v1/{observations,outcomes}/date=*.jsonl
        ──► bounded ops snapshot: research_lab/runtime/cpc_explosion_telemetry_{latest,status}.json

The cycle evaluates the latest *settled* closed 5m boundary.  Observations are
immutable and first-write-wins per (symbol, boundary), so restarts and duplicate
invocations are idempotent.  Forward outcomes are separate append-only records
keyed by (observation, horizon).  Nothing here is read by CPC, V4, the
Collector or any exchange writer.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from .cpc_explosion_telemetry import (
    FIVE_MINUTES_MS,
    HYPOTHESIS_LABEL,
    OUTCOME_SCHEMA,
    build_observation,
    canonical_bytes,
    compute_forward_outcome,
    horizon_label,
    latest_closed_boundary,
    load_config,
)

STATUS_SCHEMA = "CPCExplosionTelemetryStatusV1"
LATEST_SCHEMA = "CPCExplosionTelemetryLatestV1"
DEFAULT_CONFIG = Path("research_lab/config/cpc_explosion_telemetry_v1.json")
DEFAULT_LATEST = Path("research_lab/runtime/cpc_explosion_telemetry_latest.json")
DEFAULT_STATUS = Path("research_lab/runtime/cpc_explosion_telemetry_status.json")
DEFAULT_LOCK = Path("research_lab/runtime/cpc_explosion_telemetry_v1.lock")
HISTORY_ROOT = Path("data_lake/research/cpc_explosion_telemetry_v1")
LOCK_STALE_SECONDS = 600
DAY_MS = 86_400_000
TRACKED_STATUSES = ("TRIGGERED", "TRIGGERED_INELIGIBLE")


# --------------------------------------------------------------------------- io helpers
def _atomic_write(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    try:
        with temporary.open("wb") as handle:
            handle.write(canonical_bytes(payload) + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _read_object(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def read_records(path: Path) -> list[dict[str, Any]]:
    """Complete, valid JSON lines only; a torn tail or corrupt line is skipped."""
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    with path.open("rb") as handle:
        for raw in handle:
            if not raw.endswith(b"\n"):
                continue
            try:
                value = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                rows.append(value)
    return rows


def append_unique(path: Path, records: Iterable[Mapping[str, Any]], key: str) -> int:
    """Append-only, fsync'd, first-write-wins by ``key``; returns records written."""
    known = {row.get(key) for row in read_records(path)}
    fresh: list[Mapping[str, Any]] = []
    for record in records:
        if record[key] not in known:
            known.add(record[key])
            fresh.append(record)
    if not fresh:
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    needs_break = False
    if path.is_file() and path.stat().st_size:
        with path.open("rb") as handle:
            handle.seek(-1, os.SEEK_END)
            needs_break = handle.read(1) != b"\n"      # isolate a torn fragment
    with path.open("ab") as handle:
        if needs_break:
            handle.write(b"\n")
        for record in fresh:
            handle.write(canonical_bytes(record) + b"\n")
        handle.flush()
        os.fsync(handle.fileno())
    return len(fresh)


def _date(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000.0, timezone.utc).strftime("%Y-%m-%d")


def _partition(root: Path, kind: str, decision_time: int) -> Path:
    return root / HISTORY_ROOT / kind / f"date={_date(decision_time)}.jsonl"


def _window_records(root: Path, kind: str, start_ms: int, end_ms: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    day = (start_ms // DAY_MS) * DAY_MS
    while day <= end_ms:
        rows.extend(read_records(root / HISTORY_ROOT / kind / f"date={_date(day)}.jsonl"))
        day += DAY_MS
    return rows


class _Lock:
    """Best-effort single-writer guard so overlapping cron runs cannot race the ledger."""

    def __init__(self, path: Path):
        self.path, self.held = path, False

    def __enter__(self) -> "_Lock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                self.held = True
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > LOCK_STALE_SECONDS:
                        self.path.unlink()
                        continue
                except OSError:
                    pass
                return self
        return self

    def __exit__(self, *_exc: Any) -> None:
        if self.held:
            try:
                self.path.unlink()
            except OSError:
                pass


# --------------------------------------------------------------------------- read model
def compact_signal(obs: Mapping[str, Any]) -> dict[str, Any]:
    """Allowlisted, bounded projection of an observation for the UI read model."""
    div = obs.get("liquidity_divergence") or {}
    ext = obs.get("extension") or {}
    return {
        "symbol": obs.get("symbol"), "observation_id": obs.get("observation_id"),
        "decision_time": obs.get("decision_time"),
        "trigger_status": obs.get("trigger_status"), "total_score": obs.get("total_score"),
        "score_upper_bound": obs.get("score_upper_bound"), "direction": obs.get("direction"),
        "eligibility": (obs.get("eligibility") or {}).get("state"),
        "public_exchange_state": ((obs.get("exchangeability") or {}).get("public") or {}).get("state"),
        "demo_compat_state": ((obs.get("exchangeability") or {}).get("demo_compat") or {}).get("state"),
        "eligibility_reasons": list((obs.get("eligibility") or {}).get("reasons") or [])[:4],
        "late_entry_risk": ext.get("late_entry_risk"),
        "extension_atr": ext.get("extension_atr"), "run_up_60m_atr": ext.get("run_up_60m_atr"),
        "liquidity_divergence": div.get("divergence"),
        "normal_30d_failed": div.get("normal_30d_failed"),
        "current_liquidity_accel_passed": div.get("current_liquidity_accel_passed"),
        "median_daily_quote_30d": div.get("median_daily_quote_30d"),
        "rolling_1h_quote": div.get("rolling_1h_quote"),
        "missing_components": list(obs.get("missing_components") or []),
        "components": {name: {"score": comp.get("score"), "contribution": comp.get("contribution")}
                       for name, comp in (obs.get("components") or {}).items()},
        "spread_bps": (obs.get("cost_observability") or {}).get("spread_bps"),
    }


def _outcome_brief(row: Mapping[str, Any]) -> dict[str, Any]:
    return {key: row.get(key) for key in (
        "horizon_label", "state", "forward_return", "mfe", "mae",
        "retest_observed", "resume_observed")}


def _outcome_summary(outcomes: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, dict[str, Any]] = {}
    for row in outcomes:
        label = row.get("horizon_label")
        if not isinstance(label, str):
            continue
        bucket = summary.setdefault(label, {"matured": 0, "expired": 0, "_r": [], "_f": [], "_a": [],
                                            "retest": 0, "resume": 0})
        if row.get("state") == "MATURED":
            bucket["matured"] += 1
            bucket["_r"].append(row["forward_return"]); bucket["_f"].append(row["mfe"])
            bucket["_a"].append(row["mae"])
            bucket["retest"] += bool(row.get("retest_observed"))
            bucket["resume"] += bool(row.get("resume_observed"))
        else:
            bucket["expired"] += 1
    result = {}
    for label, b in summary.items():
        n = b["matured"]
        result[label] = {
            "matured": n, "expired": b["expired"],
            "mean_forward_return": sum(b["_r"]) / n if n else None,
            "mean_mfe": sum(b["_f"]) / n if n else None,
            "mean_mae": sum(b["_a"]) / n if n else None,
            "retest_rate": b["retest"] / n if n else None,
            "resume_rate": b["resume"] / n if n else None,
        }
    return result


# --------------------------------------------------------------------------- cycle
def _normalize_reason(reason: str) -> str:
    return reason.split(":", 1)[0]


def _pending_forward(root: Path, cfg: Mapping[str, Any], decision_time: int
                     ) -> list[dict[str, Any]]:
    horizons = sorted(cfg["forward"]["horizons_ms"])
    grace = cfg["forward"]["grace_ms"]
    start = decision_time - horizons[-1] - grace - FIVE_MINUTES_MS
    seen: set[str] = set()
    observations = []
    for row in _window_records(root, "observations", start, decision_time):
        oid = row.get("observation_id")
        if (isinstance(oid, str) and oid not in seen and row.get("direction") in ("long", "short")
                and isinstance(row.get("decision_time"), int) and row["decision_time"] >= start):
            seen.add(oid)
            observations.append(row)
    done = {row.get("outcome_id") for row in _window_records(root, "outcomes", start, decision_time)}
    pending = []
    for obs in sorted(observations, key=lambda r: (r["decision_time"], r["observation_id"])):
        due, expired = [], set()
        for h in horizons:
            if f"{obs['observation_id']}:{h}" in done:
                continue
            close = obs["decision_time"] + h
            if close <= decision_time:
                due.append(h)
                if decision_time > close + grace:
                    expired.add(h)
        if due:
            pending.append({"obs": obs, "due": due, "expired": expired})
    return pending[:cfg["forward"]["max_pending_per_cycle"]]


def _expired_record(obs: Mapping[str, Any], horizon: int, *, reason: str, known_at_ms: int
                    ) -> dict[str, Any]:
    return {
        "schema_version": OUTCOME_SCHEMA, "outcome_id": f"{obs['observation_id']}:{horizon}",
        "observation_id": obs["observation_id"], "symbol": obs["symbol"],
        "runtime_authority": "NONE", "execution_authority": "NONE", "economic_validation": "NONE",
        "state": "EXPIRED_INCOMPLETE", "reason": reason, "horizon_ms": horizon,
        "horizon_label": horizon_label(horizon), "direction": obs.get("direction"),
        "decision_time": obs["decision_time"], "knowledge_cutoff_ms": known_at_ms,
        "forward_return": None, "mfe": None, "mae": None,
        "retest_observed": None, "resume_observed": None,
    }


def _run_forward(root: Path, cfg: Mapping[str, Any], sources: Any, decision_time: int,
                 now_ms: int, as_of_ms: int) -> tuple[int, int]:
    pending = _pending_forward(root, cfg, decision_time)
    if not pending:
        return 0, 0
    items = [(p["obs"]["observation_id"], p["obs"]["symbol"], p["obs"]["decision_time"] + 1,
              min(cfg["windows"]["fetch_bars"], max(p["due"]) // FIVE_MINUTES_MS))
             for p in pending]
    report = sources.forward_bars(items, cfg=cfg, now_ms=now_ms)
    results = report.get("results") or {}
    written = 0
    for entry in pending:
        obs = entry["obs"]
        fetched = results.get(obs["observation_id"]) or {"bars": None, "error": "not_fetched"}
        for horizon in entry["due"]:
            outcome = None
            if fetched.get("bars"):
                outcome = compute_forward_outcome(
                    obs, fetched["bars"], horizon_ms=horizon, known_at_ms=as_of_ms,
                    retest_tolerance_atr=cfg["forward"]["retest_tolerance_atr"])
            if outcome is None and horizon in entry["expired"]:
                outcome = _expired_record(
                    obs, horizon, reason=str(fetched.get("error") or "window_incomplete"),
                    known_at_ms=as_of_ms)
            if outcome is not None:
                written += append_unique(_partition(root, "outcomes", obs["decision_time"]),
                                         [outcome], "outcome_id")
    return len(pending), written


def _build_read_model(root: Path, cfg: Mapping[str, Any], decision_time: int,
                      cycle: list[dict[str, Any]], counts: Mapping[str, Any],
                      reasons: Counter, as_of_ms: int) -> dict[str, Any]:
    model = cfg["read_model"]
    evaluated = [o for o in cycle if o.get("total_score") is not None]
    evaluated.sort(key=lambda o: (-o["total_score"], o["symbol"]))
    since = decision_time - DAY_MS
    recent = [o for o in _window_records(root, "observations", since, decision_time)
              if isinstance(o.get("decision_time"), int) and o["decision_time"] >= since]
    recent.sort(key=lambda o: (-o["decision_time"], -(o.get("total_score") or 0), o.get("symbol", "")))
    outcomes = [o for o in _window_records(root, "outcomes", since, decision_time)]
    by_obs: dict[str, list[dict[str, Any]]] = {}
    for row in outcomes:
        by_obs.setdefault(str(row.get("observation_id")), []).append(row)
    recent_out = []
    for obs in recent[:model["recent_observations"]]:
        item = compact_signal(obs)
        item["outcomes"] = [_outcome_brief(r) for r in sorted(
            by_obs.get(obs.get("observation_id"), []), key=lambda r: r.get("horizon_ms", 0))]
        recent_out.append(item)
    return {
        "schema_version": LATEST_SCHEMA,
        "research_only": True, "read_only": True,
        "runtime_authority": "NONE", "execution_authority": "NONE",
        "eligible_for_execution": False, "economic_validation": "NONE",
        "hypothesis_label": HYPOTHESIS_LABEL,
        "decision_time": decision_time, "knowledge_cutoff_ms": as_of_ms,
        "config_sha256": cfg["config_sha256"], "weights": dict(cfg["weights"]),
        "trigger_threshold": cfg["trigger_threshold"],
        "counts": dict(counts),
        "reason_counts": dict(reasons.most_common(model["max_reason_keys"])),
        "top_signals": [compact_signal(o) for o in evaluated[:model["top_signals"]]],
        "recent_observations": recent_out,
        "outcome_summary_24h": _outcome_summary(outcomes),
    }


def run_once(root: Path, *, enabled: bool, now_ms: int | None = None,
             clock: Callable[[], int] | None = None, sources: Any = None,
             config_path: Path | None = None, target_config_path: Path | None = None) -> bool:
    root = Path(root).resolve()
    wall = lambda: time.time_ns() // 1_000_000                       # noqa: E731
    clock = clock or wall
    now_ms = int(clock() if now_ms is None else now_ms)
    status_path = root / DEFAULT_STATUS
    base = {"schema_version": STATUS_SCHEMA, "runtime_authority": "NONE",
            "execution_authority": "NONE", "research_only": True}
    if not enabled:
        _atomic_write(status_path, {**base, "health_state": "DISABLED", "updated_at_ms": now_ms})
        return True
    started = time.monotonic()
    try:
        cfg = load_config(config_path or root / DEFAULT_CONFIG)
        if sources is None:
            from .cpc_explosion_telemetry_input import LiveSources   # lazy: live IO only
            sources = LiveSources()
        decision_time = latest_closed_boundary(now_ms - cfg["fetch"]["settle_ms"]) - 1
        previous = _read_object(status_path)
        if previous and previous.get("decision_time") == decision_time and (
                previous.get("evaluation_complete") is True
                or (previous.get("budget") or {}).get("rate_limited") is True):
            return True        # boundary already evaluated, or exchange is throttling: wait
        with _Lock(root / DEFAULT_LOCK) as lock:
            if not lock.held:
                return True                                         # another cycle is running
            return _cycle(root, cfg, sources, clock, now_ms, decision_time, base, started,
                          target_config_path)
    except Exception as exc:                                        # never raise into cron
        try:
            _atomic_write(status_path, {**base, "health_state": "DEGRADED",
                                        "updated_at_ms": int(clock()),
                                        "error": f"{type(exc).__name__}:{exc}"})
        except Exception:
            pass
        return False


def settle_wait_seconds(now_ms: int, settle_ms: int) -> float:
    """Seconds the runner should wait so the just-closed 5m bar has settled.

    A cron that fires exactly on the boundary would otherwise evaluate the
    previous boundary; waiting the remainder of ``settle_ms`` keeps latency low.
    """
    phase = int(now_ms) % FIVE_MINUTES_MS
    return max(0, settle_ms - phase) / 1000.0


def _safe(call: Callable[[], Any], fallback: Any, errors: list[str], label: str) -> Any:
    try:
        return call()
    except Exception as exc:
        errors.append(f"{label}:{type(exc).__name__}")
        return fallback


def _target_phase(root: Path, sources: Any, observations: list[dict[str, Any]], decision_time: int,
                  as_of_ms: int, clock: Callable[[], int], config_path: Path | None,
                  started: float, knowledge_ready_ms: int | None = None) -> dict[str, Any]:
    """Additive forward target-path lane (ADR-006); a no-op unless its config file exists."""
    from .cpc_explosion_target_path_service import run_target_phase      # lazy: avoids an import cycle
    return run_target_phase(root, sources, observations, decision_time=decision_time,
                            as_of_ms=as_of_ms, clock=clock, config_path=config_path,
                            started_monotonic=started, knowledge_ready_ms=knowledge_ready_ms)


def _cycle(root: Path, cfg: Mapping[str, Any], sources: Any, clock: Callable[[], int],
           now_ms: int, decision_time: int, base: Mapping[str, Any], started: float,
           target_config_path: Path | None = None) -> bool:
    errors: list[str] = []
    hourly = _safe(lambda: sources.hourly(root, cfg),
                   {"error": "hourly_reader_failed", "rows": {}, "snapshot": None}, errors, "hourly")
    # Two separate exchangeability facts: current PUBLIC tradeability (with BBO it
    # decides observational eligibility) and cached DEMO compatibility (recorded only).
    public = _safe(lambda: sources.public_exchange(cfg, now_ms),
                   {"error": "public_exchange_reader_failed", "symbols": {}, "missing_state": "UNKNOWN"},
                   errors, "public_exchange")
    demo = _safe(lambda: sources.demo_exchange(root, now_ms, cfg),
                 {"error": "demo_exchange_reader_failed", "symbols": {}, "missing_state": "UNKNOWN",
                  "missing_reason": "demo_exchange_reader_failed"}, errors, "demo_exchange")
    rows = hourly.get("rows") or {}
    public_symbols = public.get("symbols") or {}
    demo_symbols = demo.get("symbols") or {}
    universe = sorted(rows) if rows else sorted(
        s for s, v in public_symbols.items() if (v or {}).get("state") == "TRADEABLE")
    # Rotate order per boundary so a deadline never starves the same tail symbols.
    ordered = sorted(universe, key=lambda s: hashlib.sha256(f"{decision_time}:{s}".encode()).digest())
    report = sources.bars(ordered, cfg=cfg, decision_time=decision_time, now_ms=now_ms)
    bar_results = report.get("results") or {}
    book = _safe(lambda: sources.book(cfg, now_ms), {}, errors, "book")
    as_of_ms = max(int(clock()), decision_time)
    oi_all = _safe(lambda: sources.oi(root, ordered, decision_time=decision_time,
                                      as_of_ms=as_of_ms, cfg=cfg),
                   None, errors, "oi")

    observations: list[dict[str, Any]] = []
    internal_errors = 0
    for symbol in sorted(universe):
        result = bar_results.get(symbol) or {"bars": None, "error": "not_fetched"}
        oi = (oi_all or {}).get(symbol) or {"samples": {}, "receipts": {}, "error": "oi_unavailable"}
        try:
            observations.append(build_observation(
                symbol=symbol, decision_time=decision_time, as_of_ms=as_of_ms,
                bars=result.get("bars"), bars_error=result.get("error"), oi=oi,
                hourly={"snapshot": hourly.get("snapshot"), "row": rows.get(symbol),
                        "error": hourly.get("error") or (None if symbol in rows else "symbol_not_in_snapshot")},
                exchange=public_symbols.get(symbol) or {
                    "state": public.get("missing_state") or "UNKNOWN", "source_ref": None},
                demo_compat=demo_symbols.get(symbol) or {
                    "state": demo.get("missing_state") or "UNKNOWN",
                    "reason": demo.get("missing_reason"), "source_ref": demo.get("source_ref")},
                book=book.get(symbol) or {"state": "MISSING"}, config=cfg))
        except Exception as exc:
            internal_errors += 1
            errors.append(f"observation:{symbol}:{type(exc).__name__}")

    status_counts = Counter(o["trigger_status"] for o in observations)
    reasons: Counter = Counter()
    missing: Counter = Counter()
    demo_states: Counter = Counter()
    for obs in observations:
        reasons.update({_normalize_reason(r) for r in obs["rejection_reasons"]})
        missing.update(obs["missing_components"])
        demo_states[obs["exchangeability"]["demo_compat"]["state"]] += 1
    track_min = cfg["track_min_score"]
    candidates = [o for o in observations if o["direction"] in ("long", "short") and (
        o["trigger_status"] in TRACKED_STATUSES
        or (o["total_score"] is not None and o["total_score"] >= track_min))]
    candidates.sort(key=lambda o: (-o["total_score"], o["symbol"]))
    selected = candidates[:cfg["track"]["max_per_cycle"]]
    appended = sum(append_unique(_partition(root, "observations", decision_time), [o], "observation_id")
                   for o in selected)
    # ``as_of_ms`` above is only the INPUT cutoff (taken before the OI read and before ~500 observations
    # were built).  The trigger is actually known once every observation is built and persisted; the
    # target lane must request its entry BBO at or after this instant, not after the earlier cutoff.
    knowledge_ready_ms = max(int(clock()), as_of_ms)
    forward_pending, outcomes_written = _run_forward(root, cfg, sources, decision_time, now_ms, as_of_ms)
    # Independent of the observation ledger caps and of the forward outcomes above: a failure here
    # is reported in ``errors`` (DEGRADED) but can never change what was already recorded.
    _safe(lambda: _target_phase(root, sources, observations, decision_time, as_of_ms, clock,
                                target_config_path, started, knowledge_ready_ms), None, errors, "target_path")

    unavailable = status_counts.get("UNAVAILABLE", 0) + internal_errors
    counts = {
        "universe_count": len(universe),
        "evaluated": len(observations) - status_counts.get("UNAVAILABLE", 0),
        "triggered": status_counts.get("TRIGGERED", 0),
        "triggered_ineligible": status_counts.get("TRIGGERED_INELIGIBLE", 0),
        "not_triggered": status_counts.get("NOT_TRIGGERED", 0),
        "unavailable": unavailable,
        "liquidity_divergence": sum(
            1 for o in observations if (o["liquidity_divergence"] or {}).get("divergence")),
        "tracked_candidates": len(candidates), "tracked_persisted": len(selected),
        "missing_component_counts": dict(missing),
        "demo_compat_counts": dict(demo_states),
    }
    latest = _build_read_model(root, cfg, decision_time, observations, counts, reasons, as_of_ms)
    _atomic_write(root / DEFAULT_LATEST, latest)

    complete = not report.get("deadline_hit") and not report.get("rate_limited") and bool(universe)
    degraded = (not complete or bool(errors) or bool(hourly.get("error")) or bool(public.get("error"))
                or unavailable > 0.5 * max(1, len(universe)))
    _atomic_write(root / DEFAULT_STATUS, {
        **base, "health_state": "DEGRADED" if degraded else "HEALTHY",
        "updated_at_ms": int(clock()), "decision_time": decision_time,
        "knowledge_cutoff_ms": as_of_ms, "evaluation_complete": complete,
        "config_sha256": cfg["config_sha256"],
        "universe_count": counts["universe_count"], "evaluated": counts["evaluated"],
        "triggered": counts["triggered"], "unavailable": unavailable,
        "reason_counts": dict(reasons.most_common(cfg["read_model"]["max_reason_keys"])),
        "budget": {"requests": report.get("requests"), "deadline_hit": bool(report.get("deadline_hit")),
                   "rate_limited": bool(report.get("rate_limited"))},
        "hourly_context": {"error": hourly.get("error"),
                           "snapshot_id": (hourly.get("snapshot") or {}).get("snapshot_id"),
                           "snapshot_decision_time": (hourly.get("snapshot") or {}).get("decision_time")},
        "exchange": {"public_error": public.get("error"), "public_symbols": len(public_symbols),
                     "demo_compat_error": demo.get("error"),
                     "demo_compat_cache_age_ms": demo.get("cache_age_ms"),
                     "demo_compat_counts": dict(demo_states)},
        "history": {"observations_appended": appended, "outcomes_appended": outcomes_written,
                    "forward_pending_processed": forward_pending},
        "errors": errors[:8], "duration_ms": int((time.monotonic() - started) * 1000),
    })
    return True
