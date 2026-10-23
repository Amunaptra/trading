"""EXPLOSION target-path phase (ZERO AUTHORITY, forward-only, read-only sources).

Runs inside the existing 5-minute EXPLOSION cycle, after the observations of the
boundary exist.  Data flow (see ADR-CPC-EXPLOSION-TARGET-PATH-006)::

    cycle observations (in memory, all TRIGGERED / TRIGGERED_INELIGIBLE)
        ──► episode assignment (symbol + direction + cohort, 60 min quiet reset)
        ──► one fresh public bulk bookTicker  ──► frozen target hypothesis (immutable)
        ──► public 1m klines strictly after entry ──► terminal outcome (append-only)
        ──► bounded read model research_lab/runtime/cpc_explosion_target_path_latest.json

History lives under ``data_lake/research/cpc_explosion_target_path_v1/{episodes,
hypotheses,outcomes}/date=*.jsonl``.  Records are keyed and first-write-wins, and
all state (open episodes, open hypotheses) is derived from those ledgers, so a
restart, a rerun or a lost status file can neither duplicate nor rewrite anything.
Nothing here is read by CPC, V4 or the Collector, and nothing here can trade.
"""
from __future__ import annotations

import hashlib
import time
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from . import cpc_explosion_target_path as tp
from .cpc_explosion_telemetry import FIVE_MINUTES_MS, HYPOTHESIS_LABEL
from .cpc_explosion_telemetry_service import (
    DAY_MS, DEFAULT_LOCK, _Lock, _atomic_write, _date, _read_object, append_unique, read_records,
)

DEFAULT_TARGET_CONFIG = Path("research_lab/config/cpc_explosion_target_path_v1.json")
TARGET_LATEST = Path("research_lab/runtime/cpc_explosion_target_path_latest.json")
TARGET_HISTORY_ROOT = Path("data_lake/research/cpc_explosion_target_path_v1")
PENDING_KIND = "pending_entries"


def _partition(root: Path, kind: str, decision_time: int) -> Path:
    return root / TARGET_HISTORY_ROOT / kind / f"date={_date(decision_time)}.jsonl"


def _window(root: Path, kind: str, start_ms: int, end_ms: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    day = (max(0, start_ms) // DAY_MS) * DAY_MS
    while day <= end_ms:
        rows.extend(read_records(root / TARGET_HISTORY_ROOT / kind / f"date={_date(day)}.jsonl"))
        day += DAY_MS
    return rows


def _dedupe(rows: Iterable[Mapping[str, Any]], key: str) -> list[dict[str, Any]]:
    seen: set[Any] = set()
    out = []
    for row in rows:
        ident = row.get(key)
        if ident is not None and ident not in seen:
            seen.add(ident)
            out.append(dict(row))
    return out


def _opening_time(row: Mapping[str, Any]) -> int:
    value = (row.get("opening_observation") or {}).get("decision_time")
    return value if type(value) is int else 0


def _hypothesis_priority(hyp: Mapping[str, Any], decision_time: int, now_ms: int,
                         cfg: Mapping[str, Any]) -> tuple[int, bytes]:
    end = hyp["horizon_end_ms"]
    tier = 0 if now_ms > end + cfg["path"]["grace_ms"] else 1 if now_ms >= end else 2
    return tier, hashlib.sha256(f"{decision_time}:{hyp['hypothesis_id']}".encode()).digest()


def _with_pending(cohorts: dict[str, Any], pending_rows: list[Mapping[str, Any]], known_ids: set[str],
                  window_start: int) -> dict[str, Any]:
    """Episodes still retrying a transient entry-BBO failure (no hypothesis yet), per cohort."""
    counts = {name: 0 for name in cohorts}
    for item in _pending_entries(pending_rows, known_ids):
        if item["cohort"] in counts and item["snapshot"].get("decision_time", 0) >= window_start:
            counts[item["cohort"]] += 1
    for name, body in cohorts.items():
        body["pending_entry"] = counts[name]
    return cohorts


def _entry_bbo(book: Mapping[str, Any], symbol: str) -> dict[str, Any]:
    quote = (book.get("quotes") or {}).get(symbol)
    if book.get("error") or not quote:
        return {"state": "MISSING", "reason": book.get("error") or "symbol_not_in_book"}
    return {"state": "OK", "bid": quote.get("bid"), "ask": quote.get("ask"),
            "exchange_time_ms": quote.get("exchange_time_ms"),
            "requested_at_ms": book.get("requested_at_ms"), "received_at_ms": book.get("received_at_ms"),
            "source": book.get("source")}


def _pending_entries(rows: Iterable[Mapping[str, Any]], known_ids: set[str]) -> list[dict[str, Any]]:
    """Episodes with at least one failed entry attempt and no hypothesis yet (derived from the ledger)."""
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for row in rows:
        hid = row.get("hypothesis_id")
        if isinstance(hid, str) and hid not in known_ids:
            grouped.setdefault(hid, []).append(row)
    out = []
    for hid, items in grouped.items():
        last = max(items, key=lambda r: (r.get("boundary_decision_time") or 0, r.get("attempt") or 0))
        snapshot = last.get("opening_observation")
        if (not isinstance(snapshot, dict) or type(last.get("trigger_known_at_ms")) is not int
                or type(last.get("boundary_decision_time")) is not int):
            continue                                   # unprovable record: never retried, never guessed
        out.append({
            "hypothesis_id": hid, "episode_id": last.get("episode_id"), "symbol": last.get("symbol"),
            "direction": last.get("direction"), "cohort": last.get("cohort"), "snapshot": snapshot,
            "known_at_ms": last["trigger_known_at_ms"],
            "attempts": max(len(items), max((r.get("attempt") or 0) for r in items)),
            "last_boundary": last["boundary_decision_time"], "last_reasons": list(last.get("reasons") or [])})
    out.sort(key=lambda p: (p["known_at_ms"], p["hypothesis_id"]))
    return out


def run_target_phase(root: Path, sources: Any, observations: list[Mapping[str, Any]], *,
                     decision_time: int, as_of_ms: int, clock: Callable[[], int],
                     config_path: Path | None = None,
                     started_monotonic: float | None = None,
                     knowledge_ready_ms: int | None = None) -> dict[str, Any]:
    """One target-path step for the boundary ``decision_time``; returns the job summary.

    ``started_monotonic`` is when the surrounding cycle began.  A phase step (freezing or
    tracking) that would start later than ``fetch.phase_start_deadline_seconds`` into the
    cycle is deferred to the next boundary, so the cycle can never outlive the external
    watchdog because of this lane.

    ``as_of_ms`` is the observations' *input* cutoff.  ``knowledge_ready_ms`` is when the
    observations were actually complete and published (after every input read and all
    computation); it is the trigger knowledge time the entry BBO must not precede.  It
    defaults to ``as_of_ms`` for callers that cannot supply it.
    """
    root = Path(root)
    path = Path(config_path) if config_path else root / DEFAULT_TARGET_CONFIG
    if not path.is_file():
        return {"state": "NOT_CONFIGURED"}
    cfg = tp.load_config(path)
    started = time.monotonic()
    cycle_started = started if started_monotonic is None else started_monotonic
    ready_ms = as_of_ms if knowledge_ready_ms is None else max(int(knowledge_ready_ms), as_of_ms)
    now_ms = max(int(clock()), as_of_ms, ready_ms)
    base = {"schema_version": tp.LATEST_SCHEMA, **tp.AUTHORITY, "hypothesis_label": HYPOTHESIS_LABEL,
            "config_sha256": cfg["config_sha256"], "decision_time": decision_time,
            "knowledge_cutoff_ms": as_of_ms, "knowledge_ready_ms": ready_ms}
    if not cfg["enabled"]:
        _atomic_write(root / TARGET_LATEST, {**base, "updated_at_ms": now_ms,
                                             "job": {"state": "DISABLED"}})
        return {"state": "DISABLED"}

    geometry, episode_cfg, caps, fetch, path_cfg, entry_cfg = (
        cfg["geometry"], cfg["episode"], cfg["caps"], cfg["fetch"], cfg["path"], cfg["entry"])
    window_days = cfg["read_model"]["summary_window_days"]
    span = max(window_days * DAY_MS, geometry["horizon_ms"] + path_cfg["expire_after_ms"] + DAY_MS)
    start = decision_time - span
    hyps = _dedupe(_window(root, "hypotheses", start, decision_time), "hypothesis_id")
    outcomes = _dedupe(_window(root, "outcomes", start, decision_time), "outcome_id")
    events = _dedupe(_window(root, "episodes", start, decision_time), "event_id")
    pending_rows = _dedupe(_window(root, PENDING_KIND, start, decision_time), "pending_id")
    known_ids = {h["hypothesis_id"] for h in hyps}

    degraded: list[str] = []
    job: dict[str, Any] = {"state": "HEALTHY", "degraded_reasons": degraded}

    # ---- 0. crash repair: a hypothesis / pending record whose OPENED event never landed -----------
    # Records are written before their episode event.  Without this a crash in between would let
    # the next boundary see no episode and open a second one (second BBO, second hypothesis).
    opened_episodes = {e.get("episode_id") for e in events if e.get("role") == "OPENED"}
    restored = 0
    for record in hyps + pending_rows:
        if record.get("episode_id") in opened_episodes:
            continue
        event = tp.opened_event_from_record(record)
        if event is None:
            continue
        append_unique(_partition(root, "episodes", event["decision_time"]), [event], "event_id")
        events.append(event)
        opened_episodes.add(event["episode_id"])
        restored += 1
    job["repair"] = {"opened_events_restored": restored}

    # ---- 1. episodes -------------------------------------------------------------------------
    decisions = tp.assign_episodes(observations, events, cfg)
    roles = Counter(d["role"] for d in decisions)
    opens = sorted((d for d in decisions if d["role"] == "OPEN"),
                   key=lambda d: (d["cohort"] != tp.COHORT_ELIGIBLE,
                                  -(d["observation"].get("total_score") or 0.0), d["observation"]["symbol"]))
    selected, deferred, ineligible_taken = [], [], 0
    for d in opens:
        over_total = len(selected) >= caps["max_new_per_cycle"]
        over_inel = d["cohort"] == tp.COHORT_INELIGIBLE and ineligible_taken >= caps["max_new_ineligible_per_cycle"]
        if over_total or over_inel:
            deferred.append(d)         # no record: a still-triggering symbol opens at a later boundary
            continue
        ineligible_taken += d["cohort"] == tp.COHORT_INELIGIBLE
        selected.append(d)
    job["episodes"] = {
        "triggers_seen": len(decisions), "opened": len(selected), "attached": roles.get("ATTACH", 0),
        "duplicates": roles.get("DUPLICATE", 0), "deferred_by_cap": len(deferred),
        "deferred_symbols": [d["observation"]["symbol"] for d in deferred[:10]],
        "eligible_triggers": sum(d["cohort"] == tp.COHORT_ELIGIBLE for d in decisions),
        "ineligible_triggers": sum(d["cohort"] == tp.COHORT_INELIGIBLE for d in decisions),
    }
    if deferred:
        degraded.append("episodes_deferred_by_cap")

    def too_late() -> bool:
        return time.monotonic() - cycle_started > fetch["phase_start_deadline_seconds"]

    # ---- 2. freeze hypotheses on a fresh, post-knowledge BBO --------------------------------------
    # A transient entry-BBO failure (transport error, 5xx, rate limit, symbol missing from one book, stale
    # quote) does not spend the episode: a pending-entry record is appended and the SAME episode /
    # hypothesis identity is retried on later boundaries, until it freezes or the config-driven attempt
    # count / grace runs out (then DATA_UNAVAILABLE).  Permanent invalidity is terminal at once.
    pending = _pending_entries(pending_rows, known_ids)
    pending_ids = {p["hypothesis_id"] for p in pending}
    fresh = [d for d in selected if (tp.hypothesis_id(d["episode_id"]) not in known_ids
                                     and tp.hypothesis_id(d["episode_id"]) not in pending_ids)]
    pend = {"pending_before": len(pending), "retried": 0, "frozen_after_retry": 0, "new_pending": 0,
            "exhausted": 0, "still_pending": 0, "deferred_late": 0}
    late = too_late()
    if fresh and late:
        # Deferred, not guessed: no BBO is fetched, nothing is recorded, and the still-triggering
        # symbols open (or attach) at a later boundary.
        selected, fresh = [], []
        job["episodes"]["opened"], job["episodes"]["deferred_by_cap"] = 0, len(opens)
        degraded.append("phase_deferred_cycle_late")
    grace_over = [p for p in pending if now_ms > p["known_at_ms"] + entry_cfg["pending_grace_ms"]]
    over_ids = {p["hypothesis_id"] for p in grace_over}
    retry = [p for p in pending if p["hypothesis_id"] not in over_ids and p["last_boundary"] != decision_time]
    if retry and late:
        pend["deferred_late"] = len(retry)          # no attempt is spent; the grace clock keeps running
        retry = []
        degraded.append("entry_retry_deferred_cycle_late")
    book: dict[str, Any] = {"error": None, "quotes": {}}
    if fresh or retry:
        try:
            if not hasattr(sources, "entry_book"):
                raise AttributeError("entry_book_unsupported")
            book = sources.entry_book(cfg, now_ms)
        except Exception as exc:
            book = {"error": f"entry_book:{type(exc).__name__}", "quotes": {}}
        if book.get("error"):
            degraded.append(f"entry_bbo:{book['error']}")
    frozen_at = max(int(clock()), as_of_ms, ready_ms)
    counts = {"frozen": 0, "unavailable": 0}

    def commit(hyp: dict[str, Any]) -> None:       # hypothesis first, then (if unproven) its terminal outcome
        append_unique(_partition(root, "hypotheses", hyp["opening_observation"]["decision_time"]),
                      [hyp], "hypothesis_id")
        hyps.append(hyp)
        known_ids.add(hyp["hypothesis_id"])
        if hyp["state"] == "FROZEN":
            counts["frozen"] += 1
            return
        counts["unavailable"] += 1
        outcome = tp.unavailable_outcome(hyp, known_at_ms=frozen_at)
        append_unique(_partition(root, "outcomes", hyp["opening_observation"]["decision_time"]),
                      [outcome], "outcome_id")
        outcomes.append(outcome)

    def settle(hyp: dict[str, Any], *, snapshot: Mapping[str, Any], attempt: int, known_at: int,
               last_reasons: list[str]) -> str:
        """Commit a frozen / permanently unproven hypothesis, keep a transient failure pending, or exhaust it."""
        if tp.entry_failure_kind(hyp) == "TRANSIENT":
            cause = ("attempts" if attempt >= entry_cfg["pending_max_attempts"]
                     else "grace" if frozen_at > known_at + entry_cfg["pending_grace_ms"] else None)
            if cause is None:
                record = tp.pending_record(hyp, snapshot=snapshot, attempt=attempt, decision_time=decision_time,
                                           attempted_at_ms=frozen_at, known_at_ms=known_at, cfg=cfg)
                append_unique(_partition(root, PENDING_KIND, snapshot["decision_time"]), [record], "pending_id")
                pending_rows.append(record)
                return "PENDING"
            hyp["unavailable_reasons"] = (hyp["unavailable_reasons"]
                                          + [f"entry_retry_exhausted:{cause}:attempts={attempt}"]
                                          + [f"last:{r}" for r in last_reasons[:1]])
            pend["exhausted"] += 1
        commit(hyp)
        return "FROZEN" if hyp["state"] == "FROZEN" else "UNAVAILABLE"

    for d in fresh:
        hyp = tp.build_hypothesis(
            observation=d["observation"], cohort=d["cohort"], episode=d["episode_id"],
            entry_bbo=_entry_bbo(book, d["observation"]["symbol"]), frozen_at_ms=frozen_at, cfg=cfg,
            known_at_ms=ready_ms)
        if settle(hyp, snapshot=tp.observation_snapshot(d["observation"], ready_ms), attempt=1,
                  known_at=ready_ms, last_reasons=[]) == "PENDING":
            pend["new_pending"] += 1
    for p in retry:
        pend["retried"] += 1
        hyp = tp.build_hypothesis(
            observation=p["snapshot"], cohort=p["cohort"], episode=p["episode_id"],
            entry_bbo=_entry_bbo(book, p["symbol"]), frozen_at_ms=frozen_at, cfg=cfg,
            known_at_ms=p["known_at_ms"], entry_attempt=p["attempts"] + 1)
        result = settle(hyp, snapshot=p["snapshot"], attempt=p["attempts"] + 1, known_at=p["known_at_ms"],
                        last_reasons=p["last_reasons"])
        if result == "FROZEN":
            pend["frozen_after_retry"] += 1
        elif result == "PENDING":
            pend["still_pending"] += 1
    for p in grace_over:                                   # grace ran out with no request (e.g. a long cron outage)
        hyp = tp.build_hypothesis(
            observation=p["snapshot"], cohort=p["cohort"], episode=p["episode_id"],
            entry_bbo={"state": "MISSING", "reason": "retry_grace_expired"}, frozen_at_ms=frozen_at, cfg=cfg,
            known_at_ms=p["known_at_ms"], entry_attempt=p["attempts"])
        hyp["unavailable_reasons"] = (hyp["unavailable_reasons"]
                                      + [f"entry_retry_exhausted:grace:attempts={p['attempts']}"]
                                      + [f"last:{r}" for r in p["last_reasons"][:1]])
        pend["exhausted"] += 1
        commit(hyp)
    retried_ids = {p["hypothesis_id"] for p in retry}
    pend["still_pending"] += sum(1 for p in pending
                                 if p["hypothesis_id"] not in retried_ids and p["hypothesis_id"] not in over_ids)
    job["entry_pending"] = pend
    selected_events = {d["event_id"] for d in selected}
    new_events = [tp.episode_event(d) for d in decisions
                  if d["role"] == "ATTACH" or (d["role"] == "OPEN" and d["event_id"] in selected_events)]
    for event in new_events:
        append_unique(_partition(root, "episodes", event["decision_time"]), [event], "event_id")
        events.append(event)
    job["entry_bbo"] = {
        "requested": bool(fresh or retry), "error": book.get("error"), "quotes": len(book.get("quotes") or {}),
        "requested_at_ms": book.get("requested_at_ms"), "received_at_ms": book.get("received_at_ms"),
        "frozen": counts["frozen"], "unavailable": counts["unavailable"],
        "pending": pend["new_pending"] + pend["still_pending"],
    }

    # ---- 3. track open hypotheses on closed 1m bars -------------------------------------------------
    done = {o["hypothesis_id"] for o in outcomes}
    for hyp in hyps:                       # crash repair: an UNAVAILABLE hypothesis always ends in DATA_UNAVAILABLE
        if hyp.get("state") != "FROZEN" and hyp["hypothesis_id"] not in done:
            repaired = tp.unavailable_outcome(hyp, known_at_ms=frozen_at)
            append_unique(_partition(root, "outcomes", _opening_time(hyp)), [repaired], "outcome_id")
            outcomes.append(repaired)
            done.add(hyp["hypothesis_id"])
    pending = [h for h in hyps if h.get("state") == "FROZEN" and h["hypothesis_id"] not in done]
    cycle_index = decision_time // FIVE_MINUTES_MS
    bar_ms = path_cfg["bar_ms"]
    due, not_started = [], 0
    for hyp in pending:
        if now_ms < hyp["first_bar_open_ms"] + bar_ms + path_cfg["settle_ms"]:
            not_started += 1                    # no post-entry bar can be closed yet
            continue
        stagger = (cycle_index + int(hyp["hypothesis_id"][:8], 16)) % path_cfg["poll_every_cycles"] == 0
        if now_ms >= hyp["horizon_end_ms"] or stagger:
            due.append(hyp)
    if due and too_late():
        degraded.append("tracking_deferred_cycle_late")
        due = []
    due.sort(key=lambda h: _hypothesis_priority(h, decision_time, now_ms, cfg))
    polled, backlog = due[:fetch["max_requests_per_cycle"]], max(0, len(due) - fetch["max_requests_per_cycle"])
    tracking: dict[str, Any] = {
        "open": len(pending), "not_started": not_started, "due": len(due), "polled": len(polled),
        "backlog": backlog, "requests": 0, "deadline_hit": False, "rate_limited": False,
        "fetch_errors": {}, "terminal_written": 0, "states": {}, "still_pending": 0,
    }
    if backlog:
        degraded.append("tracking_backlog")
    results: dict[str, Any] = {}
    if polled:
        items = []
        for hyp in polled:
            total = (hyp["horizon_end_ms"] + 1 - hyp["first_bar_open_ms"]) // bar_ms
            limit = max(1, min(total, (now_ms - hyp["first_bar_open_ms"]) // bar_ms + 1))
            items.append((hyp["hypothesis_id"], hyp["symbol"], hyp["first_bar_open_ms"],
                          hyp["horizon_end_ms"], limit))
        try:
            if not hasattr(sources, "target_bars"):
                raise AttributeError("target_bars_unsupported")
            report = sources.target_bars(items, cfg=cfg, now_ms=now_ms)
            results = report.get("results") or {}
            tracking.update(requests=report.get("requests"), deadline_hit=bool(report.get("deadline_hit")),
                            rate_limited=bool(report.get("rate_limited")))
        except Exception as exc:
            results = {}
            degraded.append(f"target_bars:{type(exc).__name__}")
    known_at = max(int(clock()), now_ms)
    fetch_errors: Counter = Counter()
    states: Counter = Counter()
    for hyp in polled:
        fetched = results.get(hyp["hypothesis_id"]) or {"bars": None, "error": "not_fetched"}
        error = fetched.get("error")
        if error:
            fetch_errors[str(error)[:60]] += 1
        evaluation = tp.evaluate_path(hyp, fetched.get("bars"), known_at_ms=known_at, cfg=cfg)
        outcome = tp.terminal_outcome(hyp, evaluation, known_at_ms=known_at, now_ms=now_ms, cfg=cfg)
        if outcome is None:
            tracking["still_pending"] += 1
            continue
        if outcome["state"] == tp.EXPIRED and error:
            outcome["reason"] = f"fetch_error:{error}"[:160]
        append_unique(_partition(root, "outcomes", hyp["opening_observation"]["decision_time"]),
                      [outcome], "outcome_id")
        outcomes.append(outcome)
        states[outcome["state"]] += 1
        tracking["terminal_written"] += 1
    tracking["states"] = dict(states)
    tracking["fetch_errors"] = dict(fetch_errors.most_common(8))
    if fetch_errors:
        degraded.append("tracking_fetch_errors")
    if tracking["deadline_hit"]:
        degraded.append("tracking_deadline_hit")
    if tracking["rate_limited"]:
        degraded.append("tracking_rate_limited")
    job["tracking"] = tracking

    # ---- 4. bounded read model -----------------------------------------------------------------
    window_start = decision_time - window_days * DAY_MS
    in_window = [h for h in hyps if _opening_time(h) >= window_start]
    ids = {h["hypothesis_id"] for h in in_window}
    window_outcomes = [o for o in outcomes if o.get("hypothesis_id") in ids]
    window_events = [e for e in events if e.get("decision_time", 0) >= window_start]
    if degraded:
        job["state"] = "DEGRADED"
    job["duration_ms"] = int((time.monotonic() - started) * 1000)
    updated = max(int(clock()), now_ms)
    _atomic_write(root / TARGET_LATEST, {
        **base, "updated_at_ms": updated,
        "geometry": {"version": geometry["version"], "risk_atr_multiple": geometry["risk_atr_multiple"],
                     "stop_r": geometry["stop_r"], "target_r": geometry["target_r"],
                     "horizon_ms": geometry["horizon_ms"], "entry_basis": "Long ask / Short bid",
                     "path_bars": "closed public 1m full bars, strictly after entry",
                     "notes": tp.PROXY_NOTE},
        "contract": {"outcome_claim": tp.OUTCOME_SEMANTICS, "not_absolute_first_hit": True,
                     "blind_prefix": "entry-containing partial minute (0 < x <= 60 s) is never observed",
                     "blind_suffix": "final partial horizon minute is never observed",
                     "note": tp.COVERAGE_NOTE},
        "episode": {"quiet_reset_ms": episode_cfg["quiet_reset_ms"],
                    "track_ineligible": episode_cfg["track_ineligible"]},
        "checkpoints_ms": list(path_cfg["checkpoints_ms"]), "window_days": window_days,
        "cohorts": _with_pending(tp.summarize(in_window, window_outcomes, window_events), pending_rows,
                                 known_ids, window_start),
        "recent": tp.recent_rows(in_window, window_outcomes, window_events,
                                 limit=cfg["read_model"]["recent"], now_ms=updated, cfg=cfg),
        "job": job,
    })
    return job


def run_tracking_only(root: Path, sources: Any, *, clock: Callable[[], int],
                      config_path: Path | None = None) -> dict[str, Any]:
    """Refresh only already-frozen target paths between the 5-minute scans.

    The latest complete observation boundary remains the lineage anchor.  Passing an
    empty observation list means this helper cannot create or attach an episode; it can
    only retry terminal path evaluation for hypotheses already present in the append-only
    ledgers.  The main EXPLOSION single-writer lock is shared so this minute tracker can
    never race the 5-minute observation cycle.
    """
    root = Path(root).resolve()
    latest = _read_object(root / TARGET_LATEST)
    if not latest:
        return {"state": "NO_BASELINE"}
    decision_time = latest.get("decision_time")
    as_of_ms = latest.get("knowledge_cutoff_ms")
    ready_ms = latest.get("knowledge_ready_ms")
    if not all(type(value) is int for value in (decision_time, as_of_ms, ready_ms)):
        return {"state": "INVALID_BASELINE"}
    with _Lock(root / DEFAULT_LOCK) as lock:
        if not lock.held:
            return {"state": "SKIPPED_MAIN_CYCLE_ACTIVE"}
        return run_target_phase(
            root, sources, [], decision_time=decision_time, as_of_ms=as_of_ms,
            knowledge_ready_ms=ready_ms, clock=clock, config_path=config_path,
            started_monotonic=time.monotonic(),
        )
