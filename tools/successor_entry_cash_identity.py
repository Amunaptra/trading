"""Audit-only cash VWAP versus quantized order avg; no execution price edits."""
from decimal import Decimal as D,ROUND_DOWN,ROUND_HALF_UP


def verify(row,order):
    qty=D(str(row['qty']));executed=D(str(order['executedQty']))
    canonical=D(str(row['entry_price']));raw=D(str(order['avgPrice']));quote=D(str(order['cumQuote']))
    if any(not x.is_finite() or x<=0 for x in (qty,executed,canonical,raw,quote)):
        raise ValueError('entry_cash_nonfinite_or_nonpositive')
    if qty!=executed:raise ValueError('entry_quantity_identity')
    vwap=quote/executed;unit=D(1).scaleb(raw.as_tuple().exponent)
    # Preserve explicit representation semantics; never a fitted absolute epsilon.
    representations={vwap.quantize(unit,rounding=ROUND_DOWN),vwap.quantize(unit,rounding=ROUND_HALF_UP)}
    if raw not in representations:raise ValueError('order_average_inconsistent_with_executed_cash')
    if canonical not in (raw,vwap):raise ValueError('canonical_entry_neither_cash_vwap_nor_order_summary')
    return dict(quantity=str(qty),executed_quote=str(quote),cash_vwap=str(vwap),order_average=str(raw),canonical_entry=str(canonical),
        canonical_basis='EXECUTED_QUOTE_VWAP' if canonical==vwap else 'QUANTIZED_ORDER_SUMMARY',
        order_summary_differs_from_exact_vwap=raw!=vwap,display_quantum=str(unit),
        raw_average_verified_against_cash=True,execution_rule_changed=False)
