"""Explicit CPC V4 source registration and conversion.

This is the CPC engine's own source-contract registry. It is deliberately
separate from strategy_source_contracts.py: a CPC intent must never be
recognized by, or routed through, the legacy strategy_v4_source contract
(STRATEGY_CONTRACTS / matches_v4_strategy_contract). CPC gets its own engine
identity, its own allowlist and its own conversion function.

Pure, no IO, no network, deterministic. Consumes the already-produced output
of research_lab/alpha_program_v1/cpc_v4_adapter.py
(`adapt_cpc_geometry_to_v4_intent`'s `intent` payload when
`status == "V4_INTENT_READY"`). It re-validates that payload rather than
trusting it, because the caller may pass a stale, tampered or mismatched
object; a missing/wrong field is rejected, never defaulted.

CPC_V4_ENGINE / CPC_V4_TIMEFRAME / CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION
must stay byte-identical to the same-named literals in
research_lab/alpha_program_v1/cpc_v4_adapter.py and
execution_layer_v4/protect_position_once.py. They are duplicated, not
imported, because those modules deliberately avoid importing across the
research_lab/execution_layer_v4 package boundary (network/BinanceClient
isolation) and this module in turn avoids importing protect_position_once.py
so it stays importable from run_decision_once.py without pulling in
BinanceClient.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

CPC_V4_ENGINE = "cpc_alpha_program_v1"
CPC_V4_TIMEFRAME = "1h"
CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION = "cpc_single_target_source_plan_v1"
CPC_ALLOWED_ADAPTER_VERSIONS = {
    "cpc_v4_adapter_v1",  # retained for already-registered rollback artifacts
    "cpc_v4_adapter_v2",  # approved sizing/margin identity propagation
}
# Must stay byte-identical to MARGIN_TYPE in
# research_lab/alpha_program_v1/cpc_execution_contract.py. Duplicated, not
# imported, for the same package-isolation reason as the other CPC_* literals
# documented in the module docstring above.
CPC_MARGIN_TYPE = "ISOLATED"

CPC_ALLOWED_ENGINES = {CPC_V4_ENGINE}

_REQUIRED_SOURCE_PLAN_IDENTITY_FIELDS = (
    "draft_id",
    "candidate_id",
    "geometry_hash",
    "cost_acceptance_reference",
    "portfolio_reservation_reference",
    "approval_ref",
)
_REQUIRED_SOURCE_PLAN_NUMERIC_FIELDS = ("stop", "target", "quantity", "entry_anchor")


def _positive_decimal(value: Any) -> Decimal | None:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return amount if amount.is_finite() and amount > 0 else None


def _non_empty_text(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _positive_integer(value: Any) -> int | None:
    # These fields are JSON integers, not values to coerce or truncate.
    return value if type(value) is int and value > 0 else None


def cpc_pre_submit_validation(intent: Mapping[str, Any], now_ms: int) -> str | None:
    """Identify CPC independently of validity: corrupt CPC must not fall through."""
    plan = intent.get("source_plan")
    plan = plan if isinstance(plan, Mapping) else {}
    claims_cpc = (
        intent.get("engine") == CPC_V4_ENGINE
        or plan.get("engine") == CPC_V4_ENGINE
        or plan.get("schema_version") == CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION
    )
    if not claims_cpc:
        return None
    if plan.get("engine") != CPC_V4_ENGINE or not matches_cpc_v4_source_plan(plan):
        return "cpc_v4_source_plan_registration_mismatch_at_submit"
    if not cpc_v4_plan_not_expired(plan, now_ms):
        return "cpc_v4_source_plan_expired_at_submit"
    return None


def matches_cpc_v4_source_plan(plan: Any) -> bool:
    """Validate a flat/nested CPC single-target source plan on its own terms.

    Does not check engine/timeframe (those live on the wrapping intent, not
    every embedded copy of the plan); only the plan's own schema, identity
    and geometry fields.
    """
    if not isinstance(plan, Mapping):
        return False
    if str(plan.get("schema_version") or "") != CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION:
        return False
    if _positive_integer(plan.get("target_count")) != 1:
        return False
    if str(plan.get("side") or "") not in ("long", "short"):
        return False
    for field in _REQUIRED_SOURCE_PLAN_IDENTITY_FIELDS:
        if _non_empty_text(plan.get(field)) is None:
            return False
    for field in _REQUIRED_SOURCE_PLAN_NUMERIC_FIELDS:
        if _positive_decimal(plan.get(field)) is None:
            return False
    if _positive_integer(plan.get("expires_at_ms")) is None:
        return False
    if _positive_integer(plan.get("leverage")) is None:
        return False
    if str(plan.get("margin_type") or "") != CPC_MARGIN_TYPE:
        return False
    return True


def matches_cpc_v4_intent(intent: Any) -> bool:
    """Explicit CPC registration check for the adapter's full intent payload.

    Requires the CPC engine/timeframe identity, a plan_hash, and an embedded
    source_plan that independently passes matches_cpc_v4_source_plan and is
    consistent (symbol/side/draft_id/candidate_id/expiry) with the wrapper.
    """
    if not isinstance(intent, Mapping):
        return False
    if str(intent.get("engine") or "") not in CPC_ALLOWED_ENGINES:
        return False
    if str(intent.get("timeframe") or "") != CPC_V4_TIMEFRAME:
        return False
    if str(intent.get("adapter_version") or "") not in CPC_ALLOWED_ADAPTER_VERSIONS:
        return False
    if _non_empty_text(intent.get("plan_hash")) is None:
        return False
    if _non_empty_text(intent.get("symbol")) is None:
        return False
    if str(intent.get("side") or "") not in ("long", "short"):
        return False
    try:
        intent_expires_at = int(intent.get("expires_at_ms") or 0)
    except (TypeError, ValueError):
        return False
    if intent_expires_at <= 0:
        return False

    source_plan = intent.get("source_plan")
    if not matches_cpc_v4_source_plan(source_plan):
        return False
    assert isinstance(source_plan, Mapping)

    if str(source_plan.get("side")) != str(intent.get("side")):
        return False
    try:
        if int(source_plan.get("expires_at_ms") or 0) != intent_expires_at:
            return False
    except (TypeError, ValueError):
        return False
    if _non_empty_text(intent.get("draft_id")) is not None and str(intent.get("draft_id")) != str(source_plan.get("draft_id")):
        return False
    if _non_empty_text(intent.get("candidate_id")) is not None and str(intent.get("candidate_id")) != str(source_plan.get("candidate_id")):
        return False
    return True


def cpc_v4_plan_not_expired(mapping: Any, now_ms: int) -> bool:
    """TTL check shared by the decision and submit consumers.

    Accepts either the flattened plan or the adapter intent: both carry an
    `expires_at_ms` field once registered. Missing/malformed expiry is
    treated as expired, never as "no limit".
    """
    if not isinstance(mapping, Mapping):
        return False
    try:
        expires_at_ms = int(mapping.get("expires_at_ms") or 0)
    except (TypeError, ValueError):
        return False
    if expires_at_ms <= 0:
        return False
    try:
        now = int(now_ms)
    except (TypeError, ValueError):
        return False
    return now < expires_at_ms


_SIZING_DECIMAL_FIELDS = ("quantity", "entry_anchor", "stop", "target")


def cpc_v4_approved_sizing(plan: Any) -> tuple[dict[str, Any] | None, list[str]]:
    """Pure CPC sizing-contract extraction.

    Reads already-approved quantity/leverage/margin_type/geometry verbatim
    off a registered CPC source plan (as produced by
    register_cpc_v4_source_plan / research_lab's cpc_v4_adapter, which in
    turn only ever copies these values from an already-validated
    ApprovedRiskCard). This function never computes, derives or defaults a
    sizing value from settings/margin config; it only reads and validates
    what the plan already carries, and returns granular per-field reasons
    for anything missing or invalid instead of silently proceeding with a
    partial result.

    No IO, no BinanceClient, no submit_entry_once dependency: this is the
    layer submit_entry_once.py's CPC build_intent branch must delegate to
    rather than re-deriving sizing itself.
    """
    reasons: list[str] = []
    if not isinstance(plan, Mapping):
        return None, ["cpc_sizing_plan_not_mapping"]
    if str(plan.get("schema_version") or "") != CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION:
        reasons.append("cpc_sizing_schema_version_mismatch")
    try:
        if int(plan.get("target_count") or 0) != 1:
            reasons.append("cpc_sizing_not_single_target")
    except (TypeError, ValueError):
        reasons.append("cpc_sizing_target_count_invalid")
    side = str(plan.get("side") or "")
    if side not in ("long", "short"):
        reasons.append("cpc_sizing_missing_or_invalid_side")

    decimals: dict[str, Decimal] = {}
    for field in _SIZING_DECIMAL_FIELDS:
        value = _positive_decimal(plan.get(field))
        if value is None:
            reasons.append(f"cpc_sizing_missing_or_invalid_{field}")
        else:
            decimals[field] = value

    leverage: int | None
    leverage = _positive_integer(plan.get("leverage"))
    if leverage is None:
        reasons.append("cpc_sizing_missing_or_invalid_leverage")

    margin_type = str(plan.get("margin_type") or "")
    if margin_type != CPC_MARGIN_TYPE:
        reasons.append(f"cpc_sizing_unsupported_margin_type:{margin_type or 'missing'}")

    if reasons:
        return None, reasons

    return {
        "side": side,
        "quantity": decimals["quantity"],
        "entry": decimals["entry_anchor"],
        "stop": decimals["stop"],
        "target": decimals["target"],
        "leverage": leverage,
        "margin_type": margin_type,
        "notional_usdt": decimals["quantity"] * decimals["entry_anchor"],
    }, []


def register_cpc_v4_source_plan(intent: Any, now_ms: int) -> tuple[dict[str, Any] | None, list[str]]:
    """Explicit CPC source registration + conversion.

    Consumes the adapter's `V4_INTENT_READY` intent payload, re-validates
    identity/TTL and, only if everything matches, returns a flattened plan
    dict shaped for the existing V4 consumers:

    - run_decision_once.py's `sanitize()`/`decide()` treat it like any other
      raw policy plan (top-level symbol/side/engine/timeframe/entry/stop).
    - protect_position_once.py's `is_cpc_single_target_source_plan()` still
      recognizes it (schema_version/target_count preserved at top level).
    - submit_entry_once.py's duplicate guard picks up the adapter's
      deterministic `plan_hash` via the existing `plan.get("plan_hash")`
      lookup in `plan_hash()`, so identity is not re-derived or weakened.

    Returns (None, reasons) on any mismatch or expiry; never fabricates or
    defaults a passing result.
    """
    reasons: list[str] = []
    if not isinstance(intent, Mapping):
        return None, ["cpc_intent_not_mapping"]
    if not matches_cpc_v4_intent(intent):
        reasons.append("cpc_intent_registration_mismatch")
        return None, reasons
    if not cpc_v4_plan_not_expired(intent, now_ms):
        reasons.append("cpc_intent_expired")
        return None, reasons

    source_plan = intent["source_plan"]
    flattened: dict[str, Any] = {
        "schema_version": CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION,
        "target_count": 1,
        "symbol": str(intent["symbol"]).upper(),
        "side": str(source_plan["side"]),
        "engine": CPC_V4_ENGINE,
        "timeframe": CPC_V4_TIMEFRAME,
        "entry": source_plan["entry_anchor"],
        "entry_anchor": source_plan["entry_anchor"],
        "stop": source_plan["stop"],
        "target": source_plan["target"],
        "quantity": source_plan["quantity"],
        "plan_hash": str(intent["plan_hash"]),
        "draft_id": str(source_plan["draft_id"]),
        "candidate_id": str(source_plan["candidate_id"]),
        "geometry_hash": str(source_plan["geometry_hash"]),
        "expires_at_ms": int(intent["expires_at_ms"]),
        "cost_acceptance_reference": str(source_plan["cost_acceptance_reference"]),
        "portfolio_reservation_reference": str(source_plan["portfolio_reservation_reference"]),
        "approval_ref": str(source_plan["approval_ref"]),
        "leverage": int(source_plan["leverage"]),
        "margin_type": str(source_plan["margin_type"]),
        "tradeable": True,
        "source_layer": "cpc_alpha_program_v1",
        "producer": "research_lab/alpha_program_v1/cpc_v4_adapter.py",
        "cpc_v4_source_registration": True,
    }
    # Optional pass-through only: propagated verbatim when the upstream
    # source_plan already carries it, never fabricated or defaulted here.
    if _non_empty_text(source_plan.get("entry_execution_model")) is not None:
        flattened["entry_execution_model"] = str(source_plan["entry_execution_model"])
    return flattened, reasons
