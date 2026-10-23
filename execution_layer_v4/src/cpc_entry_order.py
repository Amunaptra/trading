"""Pure CPC entry-order construction for the INITIAL DEMO bounded-IOC lane.

No IO, no network, no BinanceClient. The caller (submit_entry_once.py's CPC
build_intent branch) supplies an already-fetched, timestamped quote and
already-loaded exchange symbol rules; this module never fetches a quote,
never invents one, and never accepts a quantity larger than the plan's
already risk-card-approved value.

INITIAL DEMO POLICY (operator-authorized, 2026-09-13): bounded_marketable_ioc
is the only supported CPC entry-execution model; there is no MARKET
fallback. The IOC limit price is bounded to at most
CPC_INITIAL_DEMO_MAX_ADVERSE_BAND_BP basis points worse than the current
marketable side of the book (best_ask for a long entry, best_bid for a
short entry), tick-rounded so it can never land outside that cap. Quantity
is the plan's already-approved value, only ever rounded down to the
exchange step size -- it must never increase.

Frozen CPC geometry (1.25 ATR stop, 2R target) is untouched here: this
module only prices/sizes the entry order, it does not recompute stop/target.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_UP
from typing import Any, Mapping

CPC_INITIAL_DEMO_ENTRY_EXECUTION_MODEL = "bounded_marketable_ioc"
CPC_INITIAL_DEMO_MAX_ADVERSE_BAND_BP = Decimal("15")
CPC_INITIAL_DEMO_MAX_QUOTE_AGE_MS = 2000


def _positive_decimal(value: Any) -> Decimal | None:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return amount if amount.is_finite() and amount > 0 else None


def _fmt_step(value: Decimal, step: Decimal) -> str:
    places = max(0, -step.normalize().as_tuple().exponent)
    return f"{value:.{places}f}"


def build_cpc_entry_order(
    *,
    symbol: str,
    side: str,
    approved_quantity: Any,
    quote: Any,
    rules: Any,
    now_ms: int,
    max_quote_age_ms: int,
    max_adverse_band_bp: Decimal,
    approved_entry_anchor: Any = None,
) -> tuple[dict[str, Any] | None, list[str]]:
    """Build a LIMIT/IOC/RESULT entry order, or reject with explicit reasons.

    Every input is required and caller-supplied: quote and rules are never
    fetched or defaulted here, and max_quote_age_ms / max_adverse_band_bp
    must be passed explicitly by the caller (INITIAL DEMO policy constants
    live in this module but are not implicit defaults on this function).
    """
    reasons: list[str] = []

    symbol = str(symbol or "").upper()
    if not symbol:
        reasons.append("cpc_entry_order_missing_symbol")
    side = str(side or "")
    if side not in ("long", "short"):
        reasons.append("cpc_entry_order_invalid_side")
    approved_qty = _positive_decimal(approved_quantity)
    if approved_qty is None:
        reasons.append("cpc_entry_order_missing_approved_quantity")
    try:
        now = int(now_ms)
    except (TypeError, ValueError):
        now = None
        reasons.append("cpc_entry_order_invalid_now_ms")
    band = _positive_decimal(max_adverse_band_bp)
    if band is None:
        reasons.append("cpc_entry_order_invalid_adverse_band")
    try:
        max_age = int(max_quote_age_ms)
        if max_age < 0:
            raise ValueError("negative_max_age")
    except (TypeError, ValueError):
        max_age = None
        reasons.append("cpc_entry_order_invalid_max_quote_age")
    if reasons:
        return None, reasons

    if not isinstance(quote, Mapping):
        return None, ["cpc_entry_order_quote_not_mapping"]
    if str(quote.get("symbol") or "").upper() != symbol:
        reasons.append("cpc_entry_order_quote_symbol_mismatch")
    if quote.get("ok") is not True:
        reasons.append("cpc_entry_order_quote_not_ok")
    best_bid = _positive_decimal(quote.get("best_bid"))
    best_ask = _positive_decimal(quote.get("best_ask"))
    if best_bid is None or best_ask is None:
        reasons.append("cpc_entry_order_quote_malformed_book")
    elif best_bid > best_ask:
        reasons.append("cpc_entry_order_quote_crossed_book")
    try:
        observed_at_ms = int(quote.get("observed_at_ms"))
    except (TypeError, ValueError):
        observed_at_ms = None
        reasons.append("cpc_entry_order_quote_missing_observed_at")
    if observed_at_ms is not None and now is not None:
        age = now - observed_at_ms
        if age < 0 or age > max_age:
            reasons.append("cpc_entry_order_quote_stale_or_expired")
    if reasons:
        return None, reasons

    if not isinstance(rules, Mapping):
        return None, ["cpc_entry_order_rules_not_mapping"]
    rules_symbol = str(rules.get("symbol") or "").upper()
    if rules_symbol and rules_symbol != symbol:
        reasons.append("cpc_entry_order_rules_symbol_mismatch")
    tick = _positive_decimal(rules.get("tick_size"))
    step = _positive_decimal(rules.get("step_size"))
    min_qty = _positive_decimal(rules.get("min_qty"))
    if tick is None:
        reasons.append("cpc_entry_order_missing_tick_size")
    if step is None:
        reasons.append("cpc_entry_order_missing_step_size")
    if min_qty is None:
        reasons.append("cpc_entry_order_missing_min_qty")
    if reasons:
        return None, reasons
    max_qty = _positive_decimal(rules.get("max_qty")) if rules.get("max_qty") is not None else None

    band_fraction = band / Decimal("10000")
    side_order = "BUY" if side == "long" else "SELL"
    if side_order == "BUY":
        cap = best_ask * (Decimal("1") + band_fraction)
        if approved_entry_anchor is not None:
            anchor = _positive_decimal(approved_entry_anchor)
            if anchor is None:
                return None, ["cpc_entry_order_invalid_approved_anchor"]
            cap = min(cap, anchor)
        price = (cap / tick).to_integral_value(rounding=ROUND_DOWN) * tick
    else:
        cap = best_bid * (Decimal("1") - band_fraction)
        if approved_entry_anchor is not None:
            anchor = _positive_decimal(approved_entry_anchor)
            if anchor is None:
                return None, ["cpc_entry_order_invalid_approved_anchor"]
            cap = max(cap, anchor)
        price = (cap / tick).to_integral_value(rounding=ROUND_UP) * tick
    if price <= 0:
        return None, ["cpc_entry_order_price_invalid_after_rounding"]

    quantity = (approved_qty / step).to_integral_value(rounding=ROUND_DOWN) * step
    if quantity > approved_qty:
        # Unreachable given floor rounding by a positive step, but this is
        # the operator's named policy invariant ("preapproved quantity must
        # not increase"), so it is asserted explicitly rather than only
        # implied by the rounding direction.
        return None, ["cpc_entry_order_quantity_increased_not_allowed"]
    if quantity <= 0 or quantity < min_qty:
        return None, ["cpc_entry_order_quantity_below_minimum"]
    if max_qty is not None and quantity > max_qty:
        return None, ["cpc_entry_order_quantity_above_maximum"]

    order = {
        "symbol": symbol,
        "side": side_order,
        "type": "LIMIT",
        "timeInForce": "IOC",
        "newOrderRespType": "RESULT",
        "quantity": _fmt_step(quantity, step),
        "price": _fmt_step(price, tick),
    }
    return order, []
