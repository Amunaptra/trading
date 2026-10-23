"""Pure EXPLOSION target-path research math (ZERO AUTHORITY, forward-only).

This is an additive, versioned lane beside the EXPLOSION observation lane.  The
older aggregate forward outcomes start at ``decision_time`` and are not
executable target proofs, because an observation only becomes known later.  Here
one immutable hypothesis is frozen per independent explosion *episode* and its
path is tracked causally from the moment the trigger was known and a fresh
public BBO was observed::

    entry  = Long ask / Short bid, first BBO requested at or after trigger knowledge
    R      = risk_atr_multiple x the prior ATR already sealed in the observation
    stop   = entry -/+ stop_r x R,   target = entry +/- target_r x R,   horizon 4h
    path   = closed public 1m bars whose open is strictly after the entry time

Every outcome is CONDITIONAL on that observed full-minute path.  The entry-containing
partial minute (blind prefix, ``0 < x <= 60 s``) and the final partial horizon minute
(blind suffix) are never observed, so a result is never an absolute first hit over the
whole ``entry .. entry + horizon`` interval; the states say so (``OBSERVED_*``).

Nothing here reads a file, the network or a clock.  It never creates a candidate,
intent, plan or order, and it is not read by CPC, V4 or the Collector.  ``1 ATR =
1R`` is an experimental proxy, not the CPC structural stop; every level is gross
(no fees, slippage or funding) and carries ``economic_validation=NONE``.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .cpc_explosion_telemetry import (
    FIVE_MINUTES_MS,
    HYPOTHESIS_LABEL,
    canonical_bytes,
    horizon_label,
    plan_fetch_makespan_seconds,
)

CONFIG_SCHEMA = "CPCExplosionTargetPathConfigV1"
# V2: outcome semantics are conditional on the observed full-minute path (ADR-006 rev 2).
HYPOTHESIS_SCHEMA = "CPCExplosionTargetHypothesisV2"
OUTCOME_SCHEMA = "CPCExplosionTargetOutcomeV2"
EPISODE_EVENT_SCHEMA = "CPCExplosionTargetEpisodeEventV1"
PENDING_SCHEMA = "CPCExplosionTargetPendingEntryV1"
LATEST_SCHEMA = "CPCExplosionTargetPathLatestV2"
OUTCOME_SEMANTICS = "CONDITIONAL_ON_OBSERVED_FULL_1M_BARS"

COHORT_ELIGIBLE = "ELIGIBLE"
COHORT_INELIGIBLE = "INELIGIBLE"
COHORTS = (COHORT_ELIGIBLE, COHORT_INELIGIBLE)
_COHORT_BY_STATUS = {"TRIGGERED": COHORT_ELIGIBLE, "TRIGGERED_INELIGIBLE": COHORT_INELIGIBLE}

# Conditional on the observed full closed 1m bars; never "first hit" over the blind prefix/suffix.
OBSERVED_TARGET_FIRST = "OBSERVED_TARGET_FIRST_AFTER_PREFIX"
OBSERVED_STOP_FIRST = "OBSERVED_STOP_FIRST_AFTER_PREFIX"
AMBIGUOUS = "AMBIGUOUS_SAME_BAR"                 # both levels inside one observed bar
OBSERVED_NEITHER = "OBSERVED_NEITHER_THROUGH_LAST_FULL_BAR"
EXPIRED = "EXPIRED_INCOMPLETE"
UNAVAILABLE = "DATA_UNAVAILABLE"
OPEN = "OPEN"
PENDING_ENTRY = "PENDING_ENTRY"                  # pending-ledger state while a transient entry-BBO failure is retried (no hypothesis yet)
RESOLVED_STATES = (OBSERVED_TARGET_FIRST, OBSERVED_STOP_FIRST, AMBIGUOUS)
OBSERVED_STATES = RESOLVED_STATES + (OBSERVED_NEITHER,)
TERMINAL_STATES = OBSERVED_STATES + (EXPIRED, UNAVAILABLE)

AUTHORITY = {
    "runtime_authority": "NONE", "execution_authority": "NONE",
    "eligible_for_execution": False, "chase_permission": "NONE",
    "economic_validation": "NONE", "research_only": True,
    "gross_only": True, "costs_proven": False,
}
PROXY_NOTE = ("1 ATR = 1R is an experimental proxy, not the live CPC structural stop; "
              "levels are gross of fees, slippage and funding")
COVERAGE_NOTE = ("Outcomes are conditional on the observed full closed 1m bars after entry; the entry-containing "
                 "partial minute (blind prefix) and the final partial horizon minute (blind suffix) are not "
                 "observed, so no state is an absolute first hit over the whole horizon")


def _num(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _pos_int(value: Any) -> bool:
    return type(value) is int and value > 0


def _sha(*parts: Any) -> str:
    return hashlib.sha256(canonical_bytes(list(parts))).hexdigest()[:32]


# --------------------------------------------------------------------------- config
def kline_request_weight(limit: int) -> int:
    """Documented Binance USD-M klines weight by ``limit`` (not measured from this host)."""
    if limit < 100:
        return 1
    if limit < 500:
        return 2
    return 5 if limit <= 1000 else 10


def load_config(source: Path | str | Mapping[str, Any]) -> dict[str, Any]:
    """Validate the experimental target-path config and stamp its content hash."""
    if isinstance(source, Mapping):
        raw = json.loads(json.dumps(source))
    else:
        raw = json.loads(Path(source).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.get("schema_version") != CONFIG_SCHEMA:
        raise ValueError("invalid_target_config_schema")
    if raw.get("runtime_authority") != "NONE" or raw.get("execution_authority") != "NONE":
        raise ValueError("target_config_must_be_zero_authority")
    if raw.get("status") != "EXPERIMENTAL_OBSERVATION_ONLY":
        raise ValueError("target_config_must_be_experimental")
    if type(raw.get("enabled")) is not bool:
        raise ValueError("invalid_enabled")
    geometry = raw.get("geometry") or {}
    if not isinstance(geometry.get("version"), str) or not geometry["version"]:
        raise ValueError("invalid_geometry:version")
    for name in ("risk_atr_multiple", "stop_r", "target_r"):
        if not _num(geometry.get(name)) or geometry[name] <= 0:
            raise ValueError(f"invalid_geometry:{name}")
    path = raw.get("path") or {}
    if path.get("bar_ms") != 60_000:
        raise ValueError("invalid_path:bar_ms_must_be_60000")
    for name in ("settle_ms", "grace_ms", "expire_after_ms"):
        if type(path.get(name)) is not int or path[name] < 0:
            raise ValueError(f"invalid_path:{name}")
    if path["expire_after_ms"] < path["grace_ms"]:
        raise ValueError("invalid_path:expire_before_grace")
    horizon = geometry.get("horizon_ms")
    if not _pos_int(horizon) or horizon % path["bar_ms"]:
        raise ValueError("invalid_geometry:horizon_ms")
    checkpoints = path.get("checkpoints_ms")
    if (not isinstance(checkpoints, list) or not checkpoints
            or any(not _pos_int(c) or c % path["bar_ms"] or c > horizon for c in checkpoints)
            or checkpoints != sorted(set(checkpoints))):
        raise ValueError("invalid_path:checkpoints_ms")
    if not _pos_int(path.get("poll_every_cycles")):
        raise ValueError("invalid_path:poll_every_cycles")
    episode = raw.get("episode") or {}
    if not _pos_int(episode.get("quiet_reset_ms")) or episode["quiet_reset_ms"] % FIVE_MINUTES_MS:
        raise ValueError("invalid_episode:quiet_reset_ms")
    if type(episode.get("track_ineligible")) is not bool:
        raise ValueError("invalid_episode:track_ineligible")
    entry = raw.get("entry") or {}
    for name in ("max_bbo_age_ms", "max_bbo_future_skew_ms"):
        if type(entry.get(name)) is not int or entry[name] < 0:
            raise ValueError(f"invalid_entry:{name}")
    for name in ("max_bbo_spread_bps", "timeout_seconds"):
        if not _num(entry.get(name)) or entry[name] <= 0:
            raise ValueError(f"invalid_entry:{name}")
    if type(entry.get("attempts")) is not int or not 1 <= entry["attempts"] <= 3:
        raise ValueError("invalid_entry:attempts")
    if not _num(entry.get("retry_seconds")) or not 0 <= entry["retry_seconds"] <= 5:
        raise ValueError("invalid_entry:retry_seconds")
    # Cross-boundary retry of a transient entry-BBO failure (in-request ``attempts`` above are separate).
    # Total entry attempts across 5m boundaries (1 = no retry) and the wall-clock grace after trigger
    # knowledge; whichever runs out first makes the episode terminal DATA_UNAVAILABLE.
    if type(entry.get("pending_max_attempts")) is not int or not 1 <= entry["pending_max_attempts"] <= 12:
        raise ValueError("invalid_entry:pending_max_attempts")
    if (type(entry.get("pending_grace_ms")) is not int or entry["pending_grace_ms"] < 0
            or entry["pending_grace_ms"] > 6 * 3_600_000):
        raise ValueError("invalid_entry:pending_grace_ms")
    caps = raw.get("caps") or {}
    for name in ("max_new_per_cycle", "max_new_ineligible_per_cycle"):
        if type(caps.get(name)) is not int or caps[name] < 0:
            raise ValueError(f"invalid_caps:{name}")
    fetch = raw.get("fetch") or {}
    for name in ("workers", "max_requests_per_cycle", "planned_open_hypotheses", "max_weight_per_cycle"):
        if not _pos_int(fetch.get(name)):
            raise ValueError(f"invalid_fetch:{name}")
    for name in ("pacing_seconds", "timeout_seconds", "cycle_deadline_seconds",
                 "assumed_latency_seconds", "bbo_weight"):
        if not _num(fetch.get(name)) or fetch[name] <= 0:
            raise ValueError(f"invalid_fetch:{name}")
    if type(fetch.get("settle_ms")) is not int or fetch["settle_ms"] < 0:
        raise ValueError("invalid_fetch:settle_ms")
    # Capacity contract: the tracking phase must be able to poll the planned number of
    # open hypotheses inside its own deadline (20% margin at the assumed worst latency)
    # and within the documented weight budget.  Rejected at load, not discovered live.
    for name in ("phase_start_deadline_seconds", "watchdog_seconds"):
        if not _num(fetch.get(name)) or fetch[name] <= 0:
            raise ValueError(f"invalid_fetch:{name}")
    # Timing contract with the external watchdog: a phase step may only start early enough
    # that its worst case (tracking deadline, or the entry BBO with every attempt timing out)
    # still ends 15 s before the watchdog kills the cron process.
    worst_step = max(fetch["cycle_deadline_seconds"],
                     entry["attempts"] * entry["timeout_seconds"] + entry["retry_seconds"] * entry["attempts"])
    if fetch["phase_start_deadline_seconds"] + worst_step > fetch["watchdog_seconds"] - 15:
        raise ValueError("target_phase_can_outlive_watchdog")
    max_limit = horizon // path["bar_ms"]
    worst_weight = fetch["max_requests_per_cycle"] * kline_request_weight(max_limit) + fetch["bbo_weight"]
    if (fetch["max_requests_per_cycle"] < fetch["planned_open_hypotheses"]
            or plan_fetch_makespan_seconds(fetch["planned_open_hypotheses"], fetch,
                                           latency_s=fetch["assumed_latency_seconds"])
            > 0.8 * fetch["cycle_deadline_seconds"]
            or worst_weight > fetch["max_weight_per_cycle"]):
        raise ValueError("target_fetch_cannot_cover_planned_open_hypotheses")
    model = raw.get("read_model") or {}
    if not _pos_int(model.get("summary_window_days")) or not (
            type(model.get("recent")) is int and 1 <= model["recent"] <= 100):
        raise ValueError("invalid_read_model")
    raw["config_sha256"] = hashlib.sha256(canonical_bytes(
        {k: v for k, v in raw.items() if k != "config_sha256"})).hexdigest()
    return raw


# --------------------------------------------------------------------------- identities / episodes
def episode_id(symbol: str, direction: str, cohort: str, opening_observation_id: str) -> str:
    return _sha(HYPOTHESIS_SCHEMA, "episode", symbol, direction, cohort, opening_observation_id)


def hypothesis_id(episode: str) -> str:
    """One frozen hypothesis per episode; deterministic so a rerun cannot duplicate it."""
    return _sha(HYPOTHESIS_SCHEMA, "hypothesis", episode)


def event_id(symbol: str, direction: str, cohort: str, decision_time: int) -> str:
    return _sha(EPISODE_EVENT_SCHEMA, symbol, direction, cohort, int(decision_time))


def cohort_of(observation: Mapping[str, Any]) -> str | None:
    """ELIGIBLE for TRIGGERED, INELIGIBLE for TRIGGERED_INELIGIBLE; nothing else is tracked."""
    if observation.get("direction") not in ("long", "short"):
        return None
    return _COHORT_BY_STATUS.get(observation.get("trigger_status"))


def assign_episodes(observations: Iterable[Mapping[str, Any]], prior_events: Iterable[Mapping[str, Any]],
                    cfg: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Decide OPEN / ATTACH / DUPLICATE for every tracked trigger of one boundary.

    Episode identity is symbol + direction + cohort.  The first trigger with no
    same-key trigger in the previous ``quiet_reset_ms`` opens an episode; a later
    same-key trigger closer than ``quiet_reset_ms`` to the latest one attaches to it
    (the window slides).  A gap of at least ``quiet_reset_ms`` starts a new episode.
    Opposite direction and the other cohort are independent episodes, so eligible and
    ineligible triggers are never mixed.  Re-presenting an already recorded boundary
    is a DUPLICATE, so restarts cannot open a second episode.
    """
    quiet = cfg["episode"]["quiet_reset_ms"]
    track_ineligible = cfg["episode"]["track_ineligible"]
    last: dict[tuple[str, str, str], Mapping[str, Any]] = {}
    for event in prior_events:
        try:
            key = (event["symbol"], event["direction"], event["cohort"])
            if type(event["decision_time"]) is not int or not isinstance(event["episode_id"], str):
                continue
        except (KeyError, TypeError):
            continue
        if key not in last or event["decision_time"] > last[key]["decision_time"]:
            last[key] = event
    decisions = []
    for obs in sorted(observations, key=lambda o: (str(o.get("symbol")), int(o.get("decision_time") or 0))):
        cohort = cohort_of(obs)
        if cohort is None or (cohort == COHORT_INELIGIBLE and not track_ineligible):
            continue
        symbol, direction, decision = obs["symbol"], obs["direction"], obs["decision_time"]
        prior = last.get((symbol, direction, cohort))
        if prior is not None and decision <= prior["decision_time"]:
            role, episode = "DUPLICATE", prior["episode_id"]
        elif prior is not None and decision - prior["decision_time"] < quiet:
            role, episode = "ATTACH", prior["episode_id"]
        else:
            role, episode = "OPEN", episode_id(symbol, direction, cohort, obs["observation_id"])
        decisions.append({"observation": obs, "cohort": cohort, "role": role, "episode_id": episode,
                          "event_id": event_id(symbol, direction, cohort, decision)})
    return decisions


def episode_event(decision: Mapping[str, Any]) -> dict[str, Any]:
    """Compact append-only ledger row for one trigger inside an episode."""
    obs = decision["observation"]
    return {
        "schema_version": EPISODE_EVENT_SCHEMA, "event_id": decision["event_id"],
        "episode_id": decision["episode_id"], "role": "OPENED" if decision["role"] == "OPEN" else "ATTACHED",
        "symbol": obs["symbol"], "direction": obs["direction"], "cohort": decision["cohort"],
        "decision_time": obs["decision_time"], "observation_id": obs["observation_id"],
        "total_score": obs.get("total_score"), "trigger_status": obs.get("trigger_status"),
        "runtime_authority": "NONE", "execution_authority": "NONE",
    }


def _event_from_opening(*, symbol: Any, direction: Any, cohort: Any, episode: Any, decision_time: Any,
                        observation_id: Any, total_score: Any, trigger_status: Any) -> dict[str, Any]:
    return {
        "schema_version": EPISODE_EVENT_SCHEMA, "event_id": event_id(symbol, direction, cohort, decision_time),
        "episode_id": episode, "role": "OPENED", "symbol": symbol, "direction": direction, "cohort": cohort,
        "decision_time": decision_time, "observation_id": observation_id, "total_score": total_score,
        "trigger_status": trigger_status, "runtime_authority": "NONE", "execution_authority": "NONE",
    }


def opened_event_from_record(record: Mapping[str, Any]) -> dict[str, Any] | None:
    """Deterministic OPENED event rebuilt from a hypothesis or pending-entry record.

    Byte-for-byte what ``episode_event`` writes for the opening decision, so a crash
    between the record and its event is repaired to the same row (``event_id`` dedupes).
    Returns ``None`` when the record lacks a provable opening.
    """
    opening = record.get("opening_observation") or record.get("observation") or {}
    try:
        decision = opening["decision_time"]
        if type(decision) is not int or not isinstance(record["episode_id"], str):
            return None
        return _event_from_opening(
            symbol=record["symbol"], direction=record["direction"], cohort=record["cohort"],
            episode=record["episode_id"], decision_time=decision, observation_id=opening.get("observation_id"),
            total_score=opening.get("total_score"), trigger_status=opening.get("trigger_status"))
    except (KeyError, TypeError):
        return None


# --------------------------------------------------------------------------- pending entry
def observation_snapshot(observation: Mapping[str, Any], known_at_ms: int | None) -> dict[str, Any]:
    """The compact, immutable slice of an observation a later retry needs to freeze its hypothesis.

    Same shape ``build_hypothesis`` reads, so a retry at a later boundary uses exactly the
    opening observation's sealed ATR/eligibility and never the (different) current one.
    """
    extension = observation.get("extension") or {}
    eligibility = observation.get("eligibility") or {}
    return {
        "observation_id": observation.get("observation_id"), "symbol": observation.get("symbol"),
        "direction": observation.get("direction"), "decision_time": observation.get("decision_time"),
        "knowledge_cutoff_ms": observation.get("knowledge_cutoff_ms"),
        "knowledge_ready_ms": known_at_ms, "trigger_status": observation.get("trigger_status"),
        "total_score": observation.get("total_score"), "config_sha256": observation.get("config_sha256"),
        "reference_price": observation.get("reference_price"),
        "extension": {k: extension.get(k) for k in ("atr_prior", "late_entry_risk", "extension_atr")},
        "eligibility": {"state": eligibility.get("state"),
                        "reasons": list(eligibility.get("reasons") or [])[:4]},
    }


def entry_failure_kind(hypothesis: Mapping[str, Any]) -> str | None:
    """``TRANSIENT`` when only the entry BBO is missing/stale, ``PERMANENT`` for anything unproven.

    A missing or stale BBO (transport error, 5xx, rate limit, symbol absent from one book)
    can heal at the next boundary.  Bad ATR/direction/timestamps, crossed prices or a BBO
    that precedes trigger knowledge cannot, so they stay immediately terminal.
    """
    if hypothesis.get("state") != "UNAVAILABLE":
        return None
    reasons = hypothesis.get("unavailable_reasons") or []
    if reasons and all(r.startswith(("bbo_unavailable:", "bbo_stale_age_ms:")) for r in reasons):
        return "TRANSIENT"
    return "PERMANENT"


def pending_id(hyp_id: str, decision_time: int) -> str:
    """One attempt record per hypothesis per 5m boundary, so a rerun of a boundary is idempotent."""
    return _sha(PENDING_SCHEMA, hyp_id, int(decision_time))


def pending_record(hypothesis: Mapping[str, Any], *, snapshot: Mapping[str, Any], attempt: int,
                   decision_time: int, attempted_at_ms: int, known_at_ms: int, cfg: Mapping[str, Any]
                   ) -> dict[str, Any]:
    """Append-only note that one boundary failed to prove the entry BBO (the hypothesis stays open)."""
    entry_cfg = cfg["entry"]
    return {
        "schema_version": PENDING_SCHEMA, "pending_id": pending_id(hypothesis["hypothesis_id"], decision_time),
        "hypothesis_id": hypothesis["hypothesis_id"], "episode_id": hypothesis["episode_id"],
        "symbol": hypothesis["symbol"], "direction": hypothesis["direction"], "cohort": hypothesis["cohort"],
        **AUTHORITY, "state": PENDING_ENTRY, "attempt": attempt,
        "max_attempts": entry_cfg["pending_max_attempts"], "boundary_decision_time": decision_time,
        "attempted_at_ms": attempted_at_ms, "trigger_known_at_ms": known_at_ms,
        "grace_deadline_ms": known_at_ms + entry_cfg["pending_grace_ms"],
        "reasons": list(hypothesis.get("unavailable_reasons") or [])[:4],
        "opening_observation": dict(snapshot), "config_sha256": cfg["config_sha256"],
    }


# --------------------------------------------------------------------------- hypothesis
def _bbo_quality(bbo: Mapping[str, Any] | None, known_at_ms: Any, entry_cfg: Mapping[str, Any]
                 ) -> tuple[dict[str, Any], list[str]]:
    """Validate the fresh entry BBO against trigger knowledge; returns (block, reasons)."""
    block: dict[str, Any] = {"state": "MISSING", "bid": None, "ask": None, "spread_bps": None,
                             "requested_at_ms": None, "received_at_ms": None, "exchange_time_ms": None,
                             "age_ms": None, "age_state": "UNPROVEN", "source": None}
    if not isinstance(bbo, Mapping) or bbo.get("state") != "OK":
        reason = (bbo or {}).get("reason") if isinstance(bbo, Mapping) else None
        return block, [f"bbo_unavailable:{reason or 'missing'}"]
    bid, ask = bbo.get("bid"), bbo.get("ask")
    requested, received = bbo.get("requested_at_ms"), bbo.get("received_at_ms")
    block.update(bid=bid if _num(bid) else None, ask=ask if _num(ask) else None,
                 requested_at_ms=requested if type(requested) is int else None,
                 received_at_ms=received if type(received) is int else None,
                 source=bbo.get("source"))
    if not (_num(bid) and _num(ask) and 0 < bid < ask):
        block["state"] = "INVALID"
        return block, ["bbo_invalid_prices"]
    if type(requested) is not int or type(received) is not int or received < requested:
        block["state"] = "INVALID"
        return block, ["bbo_timestamps_unproven"]
    block["spread_bps"] = (ask - bid) / ((ask + bid) / 2.0) * 10_000.0
    if type(known_at_ms) is not int or requested < known_at_ms:
        block["state"] = "PRECEDES_KNOWLEDGE"
        return block, ["bbo_precedes_trigger_knowledge"]
    exchange_time = bbo.get("exchange_time_ms")
    if type(exchange_time) is int:
        age = received - exchange_time
        block.update(exchange_time_ms=exchange_time, age_ms=age)
        if age > entry_cfg["max_bbo_age_ms"]:
            block.update(state="STALE", age_state="STALE")
            return block, [f"bbo_stale_age_ms:{age}"]
        if age < -entry_cfg["max_bbo_future_skew_ms"]:
            block.update(state="INVALID", age_state="FUTURE")
            return block, [f"bbo_time_in_future_ms:{-age}"]
        block["age_state"] = "OK" if age >= 0 else "CLOCK_SKEW_TOLERATED"
    block["state"] = "OK"
    return block, []


def observed_window(entry_time: int, first_bar_open: int, horizon_end: int, bar_ms: int) -> dict[str, Any]:
    """The part of ``entry .. horizon_end`` that full closed 1m bars can ever cover, and the blind rest.

    ``blind_prefix_ms`` is the entry-containing partial minute; ``blind_suffix_ms`` the final
    partial minute before the horizon.  Neither can be observed with whole closed 1m bars.
    """
    bars = max(0, (horizon_end + 1 - first_bar_open) // bar_ms)
    last_close = first_bar_open + bars * bar_ms - 1
    return {"basis": "CLOSED_PUBLIC_1M_FULL_BARS", "start_ms": first_bar_open, "end_ms": last_close, "bars": bars,
            "blind_prefix_ms": first_bar_open - entry_time, "blind_suffix_ms": max(0, horizon_end - last_close)}


def build_hypothesis(*, observation: Mapping[str, Any], cohort: str, episode: str,
                     entry_bbo: Mapping[str, Any] | None, frozen_at_ms: int,
                     cfg: Mapping[str, Any], known_at_ms: int | None = None,
                     entry_attempt: int = 1) -> dict[str, Any]:
    """Freeze one immutable target hypothesis.  Unproven inputs are UNAVAILABLE, never invented.

    ``known_at_ms`` is when the trigger was actually known (observation published, after every
    input was read and computed); the entry BBO must have been requested at or after it.  It
    defaults to the observation's own ``knowledge_cutoff_ms`` (the earlier *input* cutoff).
    """
    geometry, path, entry_cfg = cfg["geometry"], cfg["path"], cfg["entry"]
    symbol, direction = observation["symbol"], observation.get("direction")
    extension = observation.get("extension") or {}
    atr = extension.get("atr_prior")
    input_cutoff = observation.get("knowledge_cutoff_ms")
    known_at = input_cutoff if known_at_ms is None else known_at_ms
    reasons: list[str] = []
    if direction not in ("long", "short"):
        reasons.append("direction_unavailable")
    if not (_num(atr) and atr > 0):
        reasons.append("atr_unavailable")
    if type(known_at) is not int:
        reasons.append("trigger_knowledge_time_unavailable")
    bbo_block, bbo_reasons = _bbo_quality(entry_bbo, known_at, entry_cfg)
    reasons.extend(bbo_reasons)

    price = risk = stop = target = None
    entry_time = first_bar_open = horizon_end = prefix_gap = coverage = None
    if not reasons:
        sign = 1 if direction == "long" else -1
        price = bbo_block["ask"] if direction == "long" else bbo_block["bid"]
        risk = geometry["risk_atr_multiple"] * atr
        stop = price - sign * geometry["stop_r"] * risk
        target = price + sign * geometry["target_r"] * risk
        if not all(_num(v) and v > 0 for v in (price, risk, stop, target)):
            reasons.append("geometry_invalid")
            price = risk = stop = target = None
        else:
            entry_time = bbo_block["received_at_ms"]
            first_bar_open = (entry_time // path["bar_ms"] + 1) * path["bar_ms"]
            horizon_end = entry_time + geometry["horizon_ms"]
            prefix_gap = first_bar_open - entry_time
            coverage = observed_window(entry_time, first_bar_open, horizon_end, path["bar_ms"])
    frozen = not reasons
    spread = bbo_block["spread_bps"]
    if spread is None:
        spread_state = "UNPROVEN"
    else:
        spread_state = "OK" if spread <= entry_cfg["max_bbo_spread_bps"] else "ABOVE_CEILING"
    eligibility = observation.get("eligibility") or {}
    return {
        "schema_version": HYPOTHESIS_SCHEMA,
        "hypothesis_id": hypothesis_id(episode), "episode_id": episode,
        "symbol": symbol, "direction": direction, "cohort": cohort,
        **AUTHORITY, "hypothesis_label": HYPOTHESIS_LABEL,
        "geometry_version": geometry["version"], "config_sha256": cfg["config_sha256"],
        "observation_config_sha256": observation.get("config_sha256"),
        "state": "FROZEN" if frozen else "UNAVAILABLE",
        "unavailable_reasons": reasons,
        "opening_observation": {
            "observation_id": observation.get("observation_id"),
            "decision_time": observation.get("decision_time"),
            "knowledge_cutoff_ms": input_cutoff,          # input cutoff of the sealed observation (unchanged)
            "trigger_status": observation.get("trigger_status"),
            "total_score": observation.get("total_score"),
            "eligibility_state": eligibility.get("state"),
            "eligibility_reasons": list(eligibility.get("reasons") or [])[:4],
            "late_entry_risk": extension.get("late_entry_risk"),
            "extension_atr": extension.get("extension_atr"),
            "reference_price": observation.get("reference_price"),
        },
        "trigger_known_at_ms": known_at if type(known_at) is int else None,
        "knowledge_latency_ms": (known_at - input_cutoff
                                 if type(known_at) is int and type(input_cutoff) is int else None),
        "frozen_at_ms": frozen_at_ms,
        "entry": {"side_basis": {"long": "ask", "short": "bid"}.get(direction), "price": price,
                  "time_ms": entry_time, "bbo": bbo_block, "attempt": entry_attempt,
                  "delay_from_knowledge_ms": (entry_time - known_at if entry_time is not None
                                              and type(known_at) is int else None)},
        "path_coverage": {"claim": OUTCOME_SEMANTICS, "observed_window": coverage, "note": COVERAGE_NOTE},
        "risk": {"atr_prior": atr if _num(atr) else None,
                 "risk_atr_multiple": geometry["risk_atr_multiple"], "r_distance": risk},
        "stop_price": stop, "target_price": target,
        "stop_r": geometry["stop_r"], "target_r": geometry["target_r"],
        "horizon_ms": geometry["horizon_ms"], "horizon_end_ms": horizon_end,
        "first_bar_open_ms": first_bar_open, "unobserved_prefix_ms": prefix_gap,
        "quality": {
            "atr": "OK" if _num(atr) and atr > 0 else "MISSING",
            "bbo": bbo_block["state"], "bbo_age": bbo_block["age_state"],
            "timestamps": "OK" if type(known_at) is int and bbo_block["received_at_ms"] is not None
            else "UNPROVEN",
            "entry_delay": ("IMMEDIATE" if entry_attempt <= 1 else "DELAYED_RETRY") if frozen else "UNAVAILABLE",
            "path_claim": OUTCOME_SEMANTICS,
            "entry_spread": spread_state,
            "geometry": "OK" if frozen else "UNAVAILABLE",
            "cohort_eligibility": eligibility.get("state"),
        },
        "assumptions": PROXY_NOTE,
    }


# --------------------------------------------------------------------------- path evaluation
def _valid_bar(raw: Mapping[str, Any], bar_ms: int) -> dict[str, Any] | None:
    try:
        open_time, close_time = int(raw["open_time"]), int(raw["close_time"])
        o, h, l, c = (float(raw[k]) for k in ("open", "high", "low", "close"))
    except (KeyError, TypeError, ValueError):
        return None
    if (close_time - open_time != bar_ms - 1 or open_time % bar_ms
            or not all(math.isfinite(v) and v > 0 for v in (o, h, l, c)) or h < max(o, c) or l > min(o, c)):
        return None
    return {"open_time": open_time, "close_time": close_time, "open": o, "high": h, "low": l, "close": c}


def _excursions(bars: Sequence[Mapping[str, Any]], price: float, risk: float, sign: int
                ) -> tuple[float, float]:
    """(mfe_r, mae_r) of ``bars`` versus the entry price; MFE >= 0 >= MAE."""
    if not bars:
        return 0.0, 0.0
    high, low = max(b["high"] for b in bars), min(b["low"] for b in bars)
    if sign > 0:
        return max(0.0, (high - price) / risk), min(0.0, (low - price) / risk)
    return max(0.0, (price - low) / risk), min(0.0, (price - high) / risk)


def evaluate_path(hypothesis: Mapping[str, Any], bars: Sequence[Mapping[str, Any]] | None, *,
                  known_at_ms: int, cfg: Mapping[str, Any]) -> dict[str, Any]:
    """Walk closed 1m bars strictly after entry; never guess ordering inside a bar.

    ``status``: RESOLVED (a level was touched by an observed bar), HORIZON_COMPLETE (every
    full bar up to the horizon closed, contiguous, neither level touched) or PENDING.  Bars
    are used only while contiguous from the first post-entry bar, so a gap before a touch
    can never be papered over.  A bar touching both levels is AMBIGUOUS_SAME_BAR.

    Every state is conditional on the observed full-minute path: the entry-containing
    minute (blind prefix) and the final partial horizon minute (blind suffix) are never
    seen, so ``OBSERVED_*_FIRST_AFTER_PREFIX`` is not an absolute first hit and
    ``OBSERVED_NEITHER_THROUGH_LAST_FULL_BAR`` does not exclude a touch in either blind part.

    Path statistics run through resolution.  A resolving bar's favourable extreme is
    not credited beyond the resolving level (its ordering is unprovable); its adverse
    extreme is included, which is conservative.
    """
    path, geometry = cfg["path"], cfg["geometry"]
    bar_ms = path["bar_ms"]
    entry, risk = hypothesis["entry"], hypothesis["risk"]["r_distance"]
    price, entry_time = entry["price"], entry["time_ms"]
    first_open, horizon_end = hypothesis["first_bar_open_ms"], hypothesis["horizon_end_ms"]
    stop, target = hypothesis["stop_price"], hypothesis["target_price"]
    sign = 1 if hypothesis["direction"] == "long" else -1
    total = (horizon_end + 1 - first_open) // bar_ms

    by_open: dict[int, dict[str, Any]] = {}
    poisoned: dict[int, str] = {}
    for raw in bars or ():
        if not isinstance(raw, Mapping):
            continue
        try:
            open_time, close_time = int(raw["open_time"]), int(raw["close_time"])
        except (KeyError, TypeError, ValueError):
            continue
        # causal filter: nothing at or before the entry, nothing unclosed/unknown, nothing past horizon
        if (raw.get("closed") is not True or open_time < first_open or close_time > horizon_end
                or close_time > known_at_ms):
            continue
        bar = _valid_bar(raw, bar_ms)
        if bar is None:
            poisoned[open_time] = "bars_invalid"
        elif open_time in by_open and by_open[open_time] != bar:
            poisoned[open_time] = "bars_conflicting"
        else:
            by_open[open_time] = bar

    prefix: list[dict[str, Any]] = []
    hit_bar: dict[str, Any] | None = None
    hit_state: str | None = None
    pending_reason: str | None = None
    for i in range(total):
        open_time = first_open + i * bar_ms
        if open_time in poisoned:
            pending_reason = poisoned[open_time]
            break
        bar = by_open.get(open_time)
        if bar is None:
            pending_reason = "awaiting_bars" if open_time + bar_ms - 1 > known_at_ms else "bars_gap"
            break
        if sign > 0:
            target_touched, stop_touched = bar["high"] >= target, bar["low"] <= stop
        else:
            target_touched, stop_touched = bar["low"] <= target, bar["high"] >= stop
        if target_touched and stop_touched:
            hit_bar, hit_state = bar, AMBIGUOUS
        elif target_touched:
            hit_bar, hit_state = bar, OBSERVED_TARGET_FIRST
        elif stop_touched:
            hit_bar, hit_state = bar, OBSERVED_STOP_FIRST
        if hit_bar is not None:
            break
        prefix.append(bar)

    if hit_bar is not None:
        status, state = "RESOLVED", hit_state
    elif len(prefix) == total:
        status, state = "HORIZON_COMPLETE", OBSERVED_NEITHER
    else:
        status, state = "PENDING", None

    mfe_r, mae_r = _excursions(prefix, price, risk, sign)
    realized = mark_at_last_bar = None
    if hit_bar is not None:
        _, terminal_mae = _excursions([hit_bar], price, risk, sign)
        mae_r = min(mae_r, terminal_mae)
        if state == OBSERVED_TARGET_FIRST:
            mfe_r, realized = max(mfe_r, geometry["target_r"]), geometry["target_r"]
        elif state == OBSERVED_STOP_FIRST:
            realized = -geometry["stop_r"]
    elif state == OBSERVED_NEITHER:
        mark_at_last_bar = sign * (prefix[-1]["close"] - price) / risk

    resolved_index = len(prefix) if hit_bar is not None else None
    checkpoints: dict[str, dict[str, Any]] = {}
    for h in path["checkpoints_ms"]:
        k = max(0, (entry_time + h + 1 - first_open) // bar_ms)
        item: dict[str, Any] = {"horizon_ms": h, "state": "INCOMPLETE", "mark_r": None, "realized_r": None,
                                "mfe_r": None, "mae_r": None, "bars": k, "checkpoint_bar_close_time": None}
        if resolved_index is not None and resolved_index < k:
            item.update(state=state, realized_r=realized, mfe_r=mfe_r, mae_r=mae_r)
        elif k > 0 and len(prefix) >= k:
            window = prefix[:k]
            f, a = _excursions(window, price, risk, sign)
            item.update(state=OPEN, mark_r=sign * (window[-1]["close"] - price) / risk, mfe_r=f, mae_r=a,
                        checkpoint_bar_close_time=window[-1]["close_time"])
        checkpoints[horizon_label(h)] = item

    resolved_open = hit_bar["open_time"] if hit_bar else None
    resolved_close = hit_bar["close_time"] if hit_bar else None
    return {
        "status": status, "state": state, "pending_reason": pending_reason,
        "bars_contiguous": len(prefix) + (1 if hit_bar else 0),
        "contiguous_through_ms": (hit_bar or (prefix[-1] if prefix else {})).get("close_time"),
        "first_observed_hit_level": {OBSERVED_TARGET_FIRST: "TARGET", OBSERVED_STOP_FIRST: "STOP",
                                     AMBIGUOUS: "BOTH_SAME_BAR"}.get(state),
        "first_observed_hit_bar_open_ms": resolved_open, "first_observed_hit_bar_close_ms": resolved_close,
        "observed_hit_offset_ms": None if hit_bar is None else {
            "min": resolved_open - entry_time, "max": resolved_close - entry_time},
        "realized_r_gross": realized, "mark_r_gross_at_last_full_bar": mark_at_last_bar,
        "mfe_r": mfe_r if (hit_bar is not None or state == OBSERVED_NEITHER or prefix) else None,
        "mae_r": mae_r if (hit_bar is not None or state == OBSERVED_NEITHER or prefix) else None,
        "checkpoints": checkpoints,
    }


def _outcome_base(hypothesis: Mapping[str, Any], *, state: str, reason: str | None,
                  known_at_ms: int) -> dict[str, Any]:
    entry = hypothesis.get("entry") or {}
    return {
        "schema_version": OUTCOME_SCHEMA, "outcome_id": hypothesis["hypothesis_id"],
        "hypothesis_id": hypothesis["hypothesis_id"], "episode_id": hypothesis["episode_id"],
        "symbol": hypothesis["symbol"], "direction": hypothesis["direction"], "cohort": hypothesis["cohort"],
        **AUTHORITY, "geometry_version": hypothesis["geometry_version"],
        "config_sha256": hypothesis["config_sha256"],
        "state": state, "reason": reason, "known_at_ms": known_at_ms,
        "decision_time": hypothesis["opening_observation"]["decision_time"],
        "entry_time_ms": entry.get("time_ms"), "horizon_end_ms": hypothesis.get("horizon_end_ms"),
        "outcome_semantics": OUTCOME_SEMANTICS,
        "path_coverage": {**((hypothesis.get("path_coverage") or {}).get("observed_window") or {}),
                          "prefix_touch_observable": False, "suffix_touch_observable": False,
                          "note": COVERAGE_NOTE},
    }


def unavailable_outcome(hypothesis: Mapping[str, Any], *, known_at_ms: int) -> dict[str, Any]:
    """Terminal record for a hypothesis whose inputs were never proven (no path exists)."""
    reasons = hypothesis.get("unavailable_reasons") or ["unproven"]
    out = _outcome_base(hypothesis, state=UNAVAILABLE, reason=";".join(reasons)[:200], known_at_ms=known_at_ms)
    out.update(first_observed_hit_level=None, first_observed_hit_bar_open_ms=None,
               first_observed_hit_bar_close_ms=None, observed_hit_offset_ms=None,
               realized_r_gross=None, mark_r_gross_at_last_full_bar=None, mfe_r=None, mae_r=None, checkpoints={},
               bars_contiguous=0)
    return out


def terminal_outcome(hypothesis: Mapping[str, Any], evaluation: Mapping[str, Any], *, known_at_ms: int,
                     now_ms: int, cfg: Mapping[str, Any]) -> dict[str, Any] | None:
    """Terminal outcome record, or ``None`` while the path is still legitimately pending.

    A pending path past ``horizon_end + expire_after_ms`` becomes EXPIRED_INCOMPLETE.
    Completed bars found late (after an outage) still finalise: the path is
    deterministic history and the hypothesis was frozen long before.
    """
    if evaluation["status"] in ("RESOLVED", "HORIZON_COMPLETE"):
        state, reason = evaluation["state"], None
    elif now_ms > hypothesis["horizon_end_ms"] + cfg["path"]["expire_after_ms"]:
        state, reason = EXPIRED, evaluation.get("pending_reason") or "window_incomplete"
    else:
        return None
    out = _outcome_base(hypothesis, state=state, reason=reason, known_at_ms=known_at_ms)
    out.update({k: evaluation[k] for k in (
        "first_observed_hit_level", "first_observed_hit_bar_open_ms", "first_observed_hit_bar_close_ms",
        "observed_hit_offset_ms", "realized_r_gross", "mark_r_gross_at_last_full_bar", "mfe_r", "mae_r", "checkpoints", "bars_contiguous",
        "contiguous_through_ms")})
    return out


# --------------------------------------------------------------------------- read model
def wilson_interval(successes: int, n: int, z: float = 1.96) -> list[float] | None:
    if n <= 0:
        return None
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [max(0.0, centre - half), min(1.0, centre + half)]


def _bucket() -> dict[str, Any]:
    return {"hypotheses": 0, OBSERVED_TARGET_FIRST: 0, OBSERVED_STOP_FIRST: 0, AMBIGUOUS: 0, OBSERVED_NEITHER: 0,
            OPEN: 0, EXPIRED: 0, UNAVAILABLE: 0}


def _finish(bucket: dict[str, Any]) -> dict[str, Any]:
    tf, sf = bucket[OBSERVED_TARGET_FIRST], bucket[OBSERVED_STOP_FIRST]
    observed = sum(bucket[s] for s in OBSERVED_STATES)
    n = tf + sf
    bucket["path_observed"] = observed          # hypotheses with a terminal outcome from the observed path
    bucket["unavailable"] = bucket[UNAVAILABLE] + bucket[EXPIRED]
    bucket["observed_decided_n"] = n
    bucket["observed_target_first_rate"] = tf / n if n else None
    bucket["observed_target_first_wilson95"] = wilson_interval(tf, n)
    bucket["observed_target_first_share_of_path_observed"] = tf / observed if observed else None
    return bucket


def summarize(hypotheses: Iterable[Mapping[str, Any]], outcomes: Iterable[Mapping[str, Any]],
              events: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Per-cohort counts with direction and late-entry breakdowns (bounded, allowlisted keys)."""
    by_outcome = {}
    for row in outcomes:
        by_outcome.setdefault(row.get("hypothesis_id"), row)
    attached = {c: 0 for c in COHORTS}
    for event in events:
        if event.get("role") == "ATTACHED" and event.get("cohort") in attached:
            attached[event["cohort"]] += 1
    cohorts: dict[str, Any] = {}
    for cohort in COHORTS:
        cohorts[cohort] = {"total": _bucket(), "by_direction": {"long": _bucket(), "short": _bucket()},
                           "by_late_entry_risk": {k: _bucket() for k in ("FRESH", "EXTENDED", "MATURE", "UNKNOWN")}}
    for hyp in hypotheses:
        cohort = hyp.get("cohort")
        if cohort not in cohorts:
            continue
        outcome = by_outcome.get(hyp.get("hypothesis_id"))
        status = outcome["state"] if outcome and outcome.get("state") in TERMINAL_STATES else OPEN
        risk = (hyp.get("opening_observation") or {}).get("late_entry_risk")
        targets = [cohorts[cohort]["total"]]
        if hyp.get("direction") in ("long", "short"):
            targets.append(cohorts[cohort]["by_direction"][hyp["direction"]])
        targets.append(cohorts[cohort]["by_late_entry_risk"][risk if risk in ("FRESH", "EXTENDED", "MATURE") else "UNKNOWN"])
        for bucket in targets:
            bucket["hypotheses"] += 1
            bucket[status] += 1
    for cohort, body in cohorts.items():
        _finish(body["total"])
        for group in ("by_direction", "by_late_entry_risk"):
            for bucket in body[group].values():
                _finish(bucket)
        body["episodes"] = body["total"]["hypotheses"]
        body["attached_triggers"] = attached[cohort]
    return cohorts


def recent_rows(hypotheses: Sequence[Mapping[str, Any]], outcomes: Iterable[Mapping[str, Any]],
                events: Iterable[Mapping[str, Any]], *, limit: int, now_ms: int,
                cfg: Mapping[str, Any]) -> list[dict[str, Any]]:
    by_outcome = {}
    for row in outcomes:
        by_outcome.setdefault(row.get("hypothesis_id"), row)
    triggers: dict[str, int] = {}
    for event in events:
        triggers[event.get("episode_id")] = triggers.get(event.get("episode_id"), 0) + 1
    ordered = sorted(hypotheses, key=lambda h: (-(h.get("opening_observation") or {}).get("decision_time", 0),
                                                str(h.get("symbol"))))
    rows = []
    for hyp in ordered[:limit]:
        outcome = by_outcome.get(hyp.get("hypothesis_id")) or {}
        entry, opening = hyp.get("entry") or {}, hyp.get("opening_observation") or {}
        state = outcome.get("state")
        if state is None:
            overdue = (type(hyp.get("horizon_end_ms")) is int
                       and now_ms > hyp["horizon_end_ms"] + cfg["path"]["grace_ms"])
            state = "OPEN_OVERDUE" if overdue else OPEN
        hit = outcome.get("observed_hit_offset_ms") or {}
        window = (hyp.get("path_coverage") or {}).get("observed_window") or {}
        rows.append({
            "hypothesis_id": hyp.get("hypothesis_id"), "symbol": hyp.get("symbol"),
            "direction": hyp.get("direction"), "cohort": hyp.get("cohort"),
            "late_entry_risk": opening.get("late_entry_risk"), "total_score": opening.get("total_score"),
            "decision_time": opening.get("decision_time"), "hypothesis_state": hyp.get("state"),
            "entry_price": entry.get("price"), "entry_time_ms": entry.get("time_ms"),
            "entry_side_basis": entry.get("side_basis"),
            "stop_price": hyp.get("stop_price"), "target_price": hyp.get("target_price"),
            "r_distance": (hyp.get("risk") or {}).get("r_distance"),
            "horizon_end_ms": hyp.get("horizon_end_ms"),
            "spread_bps": ((entry.get("bbo") or {}).get("spread_bps")),
            "bbo_age_ms": ((entry.get("bbo") or {}).get("age_ms")),
            "triggers_in_episode": triggers.get(hyp.get("episode_id"), 1),
            "status": state, "first_observed_hit_level": outcome.get("first_observed_hit_level"),
            "first_observed_hit_bar_close_ms": outcome.get("first_observed_hit_bar_close_ms"),
            "observed_hit_offset_ms_max": hit.get("max"), "observed_hit_offset_ms_min": hit.get("min"),
            "blind_prefix_ms": window.get("blind_prefix_ms"), "blind_suffix_ms": window.get("blind_suffix_ms"),
            "realized_r_gross": outcome.get("realized_r_gross"),
            "mark_r_gross_at_last_full_bar": outcome.get("mark_r_gross_at_last_full_bar"),
            "mfe_r": outcome.get("mfe_r"), "mae_r": outcome.get("mae_r"),
            "checkpoints": {label: {k: cp.get(k) for k in ("state", "mark_r", "realized_r")}
                            for label, cp in (outcome.get("checkpoints") or {}).items()},
            "reason": outcome.get("reason") or ";".join(hyp.get("unavailable_reasons") or [])[:120] or None,
        })
    return rows
