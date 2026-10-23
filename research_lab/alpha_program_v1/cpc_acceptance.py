"""Bounded CPC demo cost acceptance and durable portfolio reservations.

This module performs no network or exchange writes.  Callers must supply a
    fresh demo book quote and timestamped *actual account* commission evidence.
    Both quote and commission maximum ages are explicit caller policy inputs;
    there is deliberately no hidden/default evidence lifetime.
Reservations are durable SQLite records; states which may represent exchange
exposure are never expired or released without successful reconciliation.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from contextlib import closing
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Mapping

from .cpc_execution_contract import _hash

ACTIVE_STATES = ("RESERVED", "SUBMITTING", "OPEN", "UNKNOWN")
STATES = ACTIVE_STATES + ("RELEASED",)


def _d(value: Any, name: str, *, allow_zero: bool = False) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"{name}_invalid")
    if not result.is_finite() or result < 0 or (result == 0 and not allow_zero):
        raise ValueError(f"{name}_invalid")
    return result


def _positive_int(value: Any, name: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name}_invalid")
    try:
        result = int(value)
    except (ValueError, TypeError):
        raise ValueError(f"{name}_invalid")
    if result <= 0 or str(result) != str(value):
        raise ValueError(f"{name}_invalid")
    return result


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name}_missing")
    return value.strip()


def _fmt(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _reference(prefix: str, content: Mapping[str, Any]) -> str:
    raw = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return f"{prefix}:{hashlib.sha256(raw.encode()).hexdigest()}"


def estimate_cost_acceptance(
    *, draft_id: str, candidate_id: str, geometry: Mapping[str, Any],
    commission: Mapping[str, Any], quote: Mapping[str, Any],
    max_cost_r: Any, adverse_slippage_band_bp: Any, max_demo_spread_bp: Any,
    now_ms: int, max_quote_age_ms: int, max_commission_age_ms: int,
) -> dict[str, Any]:
    """Estimate (never claim realized) round-trip cost and accept within R cap.

    Formula: ``2 * entry_notional * taker_rate + quantity * (ask-bid) +
    2 * entry_notional * adverse_band_bp / 10000``.  R is the exact current
    geometry's ``quantity * abs(entry_anchor-stop)``.
    """
    try:
        now = _positive_int(now_ms, "now_ms")
        age_limit = _positive_int(max_quote_age_ms, "max_quote_age_ms")
        commission_age_limit = _positive_int(max_commission_age_ms, "max_commission_age_ms")
        did, cid = _text(draft_id, "draft_id"), _text(candidate_id, "candidate_id")
        if not isinstance(geometry, Mapping):
            raise ValueError("geometry_missing")
        if geometry.get("draft_id") != did or geometry.get("candidate_id") != cid:
            raise ValueError("geometry_identity_mismatch")
        qty = _d(geometry.get("quantity"), "quantity")
        entry = _d(geometry.get("entry_anchor"), "entry_anchor")
        stop = _d(geometry.get("stop"), "stop")
        risk = qty * abs(entry - stop)
        if risk <= 0:
            raise ValueError("stop_risk_invalid")
        if not isinstance(commission, Mapping):
            raise ValueError("commission_evidence_missing")
        if commission.get("execution_environment") != "binance_futures_demo":
            raise ValueError("commission_not_demo")
        if commission.get("symbol") != geometry.get("symbol"):
            raise ValueError("commission_symbol_mismatch")
        rate = _d(commission.get("taker_rate"), "taker_rate", allow_zero=True)
        commission_ref = _text(commission.get("source_ref"), "commission_source_ref")
        commission_at = _positive_int(commission.get("observed_at_ms"), "commission_observed_at_ms")
        if commission_at > now:
            raise ValueError("commission_observed_in_future")
        if now - commission_at > commission_age_limit:
            raise ValueError("commission_not_current")
        if not isinstance(quote, Mapping):
            raise ValueError("quote_missing")
        if quote.get("execution_environment") != "binance_futures_demo":
            raise ValueError("quote_not_demo")
        if geometry.get("symbol") is not None and quote.get("symbol") != geometry.get("symbol"):
            raise ValueError("quote_symbol_mismatch")
        bid, ask = _d(quote.get("best_bid"), "best_bid"), _d(quote.get("best_ask"), "best_ask")
        if bid > ask:
            raise ValueError("crossed_book")
        mid = (bid + ask) / Decimal(2)
        if mid <= 0:
            raise ValueError("book_mid_invalid")
        spread_bp = (ask - bid) / mid * Decimal(10000)
        spread_cap = _d(max_demo_spread_bp, "max_demo_spread_bp")
        quote_at = _positive_int(quote.get("observed_at_ms", quote.get("demo_observed_at_ms")), "quote_observed_at_ms")
        if quote_at > now or now - quote_at > age_limit:
            raise ValueError("quote_not_current")
        cap = _d(max_cost_r, "max_cost_r", allow_zero=True)
        band = _d(adverse_slippage_band_bp, "adverse_slippage_band_bp", allow_zero=True)
        notional = qty * entry
        fees = Decimal(2) * notional * rate
        spread = qty * (ask - bid)
        adverse = Decimal(2) * notional * band / Decimal(10000)
        total = fees + spread + adverse
        cost_r = total / risk
        geometry_hash = _hash(geometry)
        details = {
            "schema_version": "cpc_cost_estimate_v1", "label": "ESTIMATED_NOT_REALIZED",
            "draft_id": did, "candidate_id": cid, "geometry_hash": geometry_hash,
            "commission_source_ref": commission_ref, "commission_observed_at_ms": commission_at,
            "quote_observed_at_ms": quote_at, "taker_rate": _fmt(rate),
            "roundtrip_fee_usdt": _fmt(fees), "spread_cost_usdt": _fmt(spread),
            "adverse_slippage_cost_usdt": _fmt(adverse), "estimated_total_cost_usdt": _fmt(total),
            "stop_risk_usdt": _fmt(risk), "estimated_cost_r": _fmt(cost_r), "max_cost_r": _fmt(cap),
            "adverse_slippage_band_bp_each_way": _fmt(band),
            "measured_demo_spread_bp": _fmt(spread_bp),
            "max_demo_spread_bp": _fmt(spread_cap),
        }
        reference = _reference("cpc-cost", details)
        if spread_bp > spread_cap:
            return {"status": "REJECTED", "reference": reference, "accepted_at_ms": now,
                    "reason": "demo_spread_exceeds_maximum", "estimate": details}
        if cost_r > cap:
            return {"status": "REJECTED", "reference": reference, "accepted_at_ms": now,
                    "reason": "estimated_cost_exceeds_max_cost_r", "estimate": details}
        return {"status": "ACCEPTED", "reference": reference, "accepted_at_ms": now,
                "estimate": details}
    except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
        return {"status": "REJECTED", "reference": None, "accepted_at_ms": None,
                "reason": str(exc), "estimate": None}


class ReservationLedger:
    """SQLite portfolio-capacity ledger safe across restarts and contenders."""

    def __init__(self, path: str | Path):
        self.path = str(path)
        with closing(self._connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("""CREATE TABLE IF NOT EXISTS reservations(
                reference TEXT PRIMARY KEY, draft_id TEXT NOT NULL,
                candidate_id TEXT NOT NULL UNIQUE, geometry_hash TEXT NOT NULL,
                risk_usdt TEXT NOT NULL, content_hash TEXT NOT NULL,
                state TEXT NOT NULL, accepted_at_ms INTEGER NOT NULL,
                updated_at_ms INTEGER NOT NULL, reconciliation_ref TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS accepted_selections(
                candidate_id TEXT PRIMARY KEY, symbol TEXT NOT NULL,
                decision_time_ms INTEGER NOT NULL, accepted_at_ms INTEGER NOT NULL,
                reservation_reference TEXT NOT NULL UNIQUE,
                FOREIGN KEY(reservation_reference) REFERENCES reservations(reference))""")

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA synchronous=FULL")
        return db

    def reserve(self, *, draft_id: str, candidate_id: str, geometry_hash: str,
                risk_usdt: Any, max_positions: int, total_risk_usdt: Any,
                accepted_at_ms: int | None = None) -> dict[str, Any]:
        now = accepted_at_ms if accepted_at_ms is not None else int(time.time() * 1000)
        did, cid, gh = (_text(draft_id, "draft_id"), _text(candidate_id, "candidate_id"),
                        _text(geometry_hash, "geometry_hash"))
        risk, cap = _d(risk_usdt, "risk_usdt"), _d(total_risk_usdt, "total_risk_usdt")
        positions = _positive_int(max_positions, "max_positions")
        timestamp = _positive_int(now, "accepted_at_ms")
        content = {"draft_id": did, "candidate_id": cid, "geometry_hash": gh,
                   "risk_usdt": _fmt(risk)}
        content_hash = _reference("content", content)
        reference = _reference("cpc-reservation", content)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT * FROM reservations WHERE candidate_id=?", (cid,)).fetchone()
            if existing:
                db.execute("COMMIT")
                if existing["content_hash"] == content_hash:
                    if existing["state"] == "RESERVED":
                        return self._evidence(existing)
                    reason = ("candidate_already_released" if existing["state"] == "RELEASED"
                              else "reservation_not_submittable")
                    return {"status": "REJECTED", "reference": existing["reference"],
                            "accepted_at_ms": None, "reason": reason, "state": existing["state"]}
                return {"status": "REJECTED", "reference": None, "accepted_at_ms": None,
                        "reason": "candidate_reservation_conflict"}
            active = db.execute("SELECT risk_usdt FROM reservations WHERE state IN (?,?,?,?)", ACTIVE_STATES).fetchall()
            if len(active) >= positions:
                db.execute("ROLLBACK")
                return {"status": "REJECTED", "reference": None, "accepted_at_ms": None,
                        "reason": "max_positions_exceeded"}
            if sum((_d(r[0], "stored_risk") for r in active), Decimal(0)) + risk > cap:
                db.execute("ROLLBACK")
                return {"status": "REJECTED", "reference": None, "accepted_at_ms": None,
                        "reason": "total_risk_usdt_exceeded"}
            db.execute("INSERT INTO reservations VALUES(?,?,?,?,?,?,?,?,?,NULL)",
                       (reference, did, cid, gh, _fmt(risk), content_hash, "RESERVED", timestamp, timestamp))
            row = db.execute("SELECT * FROM reservations WHERE reference=?", (reference,)).fetchone()
            db.execute("COMMIT")
            return self._evidence(row)

    @staticmethod
    def _evidence(row: sqlite3.Row) -> dict[str, Any]:
        return {"status": "ACCEPTED", "reference": row["reference"],
                "accepted_at_ms": row["accepted_at_ms"], "state": row["state"],
                "draft_id": row["draft_id"], "candidate_id": row["candidate_id"],
                "geometry_hash": row["geometry_hash"]}

    def transition(self, *, reference: str, draft_id: str, candidate_id: str,
                   to_state: str, at_ms: int | None = None,
                   reconciliation: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Move owned reservation. Release after submission needs exchange proof."""
        if to_state not in STATES:
            raise ValueError("invalid_state")
        now = _positive_int(at_ms if at_ms is not None else int(time.time() * 1000), "at_ms")
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM reservations WHERE reference=?", (reference,)).fetchone()
            if not row or row["draft_id"] != draft_id or row["candidate_id"] != candidate_id:
                db.execute("ROLLBACK")
                raise ValueError("reservation_ownership_mismatch")
            current = row["state"]
            if now < row["updated_at_ms"]:
                db.execute("ROLLBACK")
                raise ValueError("transition_time_not_monotonic")
            allowed = {"RESERVED": {"SUBMITTING", "RELEASED", "UNKNOWN"},
                       "SUBMITTING": {"OPEN", "UNKNOWN", "RELEASED"},
                       "OPEN": {"UNKNOWN", "RELEASED"}, "UNKNOWN": {"OPEN", "RELEASED"},
                       "RELEASED": set()}
            if to_state == current:
                db.execute("COMMIT")
                return self._evidence(row)
            if to_state not in allowed[current]:
                db.execute("ROLLBACK")
                raise ValueError("invalid_state_transition")
            reconcile_ref = None
            if to_state == "RELEASED" and current != "RESERVED":
                if not isinstance(reconciliation, Mapping) or reconciliation.get("status") != "SUCCESS":
                    db.execute("ROLLBACK")
                    raise ValueError("successful_exchange_reconciliation_required")
                reconcile_ref = _text(reconciliation.get("reference"), "reconciliation_reference")
                observed = _positive_int(reconciliation.get("observed_at_ms"), "reconciliation_observed_at_ms")
                if (observed < row["updated_at_ms"] or observed > now
                        or reconciliation.get("candidate_id") != candidate_id):
                    db.execute("ROLLBACK")
                    raise ValueError("reconciliation_evidence_mismatch")
                if reconciliation.get("has_open_exposure") is not False:
                    db.execute("ROLLBACK")
                    raise ValueError("reconciliation_reports_exposure")
            db.execute("UPDATE reservations SET state=?,updated_at_ms=?,reconciliation_ref=? WHERE reference=?",
                       (to_state, now, reconcile_ref, reference))
            updated = db.execute("SELECT * FROM reservations WHERE reference=?", (reference,)).fetchone()
            db.execute("COMMIT")
            return self._evidence(updated)

    def get(self, reference: str) -> dict[str, Any] | None:
        with closing(self._connect()) as db:
            row = db.execute("SELECT * FROM reservations WHERE reference=?", (reference,)).fetchone()
            return self._evidence(row) if row else None

    def accept_selection(self, *, candidate_id: str, symbol: str,
                         decision_time_ms: int, accepted_at_ms: int,
                         reservation_reference: str) -> dict[str, Any]:
        """Persist accepted-selection cooldown independently from fill state."""
        cid = _text(candidate_id, "candidate_id")
        sym = _text(symbol, "symbol").upper()
        decision = _positive_int(decision_time_ms, "decision_time_ms")
        accepted = _positive_int(accepted_at_ms, "accepted_at_ms")
        reference = _text(reservation_reference, "reservation_reference")
        if accepted < decision:
            raise ValueError("selection_acceptance_before_decision")
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            reservation = db.execute(
                "SELECT candidate_id,state FROM reservations WHERE reference=?", (reference,)
            ).fetchone()
            if (not reservation or reservation["candidate_id"] != cid
                    or reservation["state"] == "RELEASED"):
                db.execute("ROLLBACK")
                raise ValueError("selection_reservation_not_active")
            existing = db.execute(
                "SELECT * FROM accepted_selections WHERE candidate_id=?", (cid,)
            ).fetchone()
            if existing:
                db.execute("COMMIT")
                if (existing["symbol"] != sym
                        or existing["decision_time_ms"] != decision
                        or existing["reservation_reference"] != reference):
                    raise ValueError("selection_identity_conflict")
                return dict(existing)
            db.execute(
                "INSERT INTO accepted_selections VALUES(?,?,?,?,?)",
                (cid, sym, decision, accepted, reference),
            )
            row = db.execute(
                "SELECT * FROM accepted_selections WHERE candidate_id=?", (cid,)
            ).fetchone()
            db.execute("COMMIT")
            return dict(row)

    def last_selected(self) -> dict[str, int]:
        """Return latest accepted decision time per symbol for fixed cooldown."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT symbol,MAX(decision_time_ms) AS decision_time_ms "
                "FROM accepted_selections GROUP BY symbol"
            ).fetchall()
            return {str(row["symbol"]): int(row["decision_time_ms"]) for row in rows}

    def active_reservations(self) -> list[dict[str, Any]]:
        """Expose bounded recovery metadata; exchange remains authoritative."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT r.*,s.symbol,s.decision_time_ms FROM reservations r "
                "LEFT JOIN accepted_selections s ON s.reservation_reference=r.reference "
                "WHERE r.state IN (?,?,?,?) ORDER BY r.accepted_at_ms,r.reference",
                ACTIVE_STATES,
            ).fetchall()
            return [dict(row) for row in rows]
