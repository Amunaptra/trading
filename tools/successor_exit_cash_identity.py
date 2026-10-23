"""Audit-only execution cash proof; never infer cash from rounded avgPrice."""
from decimal import Decimal as D, ROUND_DOWN, ROUND_HALF_UP


def verify(row, entry_order, exit_orders):
    qty = D(str(row['qty']))
    entry_quote = D(str(entry_order['cumQuote']))
    if row['side'] not in ('long', 'short') or qty <= 0 or not qty.is_finite():
        raise ValueError('exit_side_quantity')
    if D(str(entry_order['executedQty'])) != qty or not entry_quote.is_finite() or entry_quote <= 0:
        raise ValueError('entry_executed_cash')
    total_qty = D(0); exit_quote = D(0); summaries = []
    ids = set()
    for order in exit_orders:
        identity = order['orderId']
        if identity in ids:
            raise ValueError('duplicate_exit_order')
        ids.add(identity)
        executed, cash, average = (D(str(order[k])) for k in ('executedQty', 'cumQuote', 'avgPrice'))
        if any(not v.is_finite() or v <= 0 for v in (executed, cash, average)):
            raise ValueError('positive_finite_exit_cash')
        if order['symbol'] != row['symbol'] or order['side'] != ('SELL' if row['side'] == 'long' else 'BUY'):
            raise ValueError('exit_symbol_side')
        vwap = cash / executed
        quantum = D(1).scaleb(average.as_tuple().exponent)
        if average not in {vwap.quantize(quantum, rounding=ROUND_DOWN), vwap.quantize(quantum, rounding=ROUND_HALF_UP)}:
            raise ValueError('exit_average_inconsistent_with_cash')
        total_qty += executed; exit_quote += cash
        summaries.append(dict(order_id=identity, cash=str(cash), quantity=str(executed),
                              cash_vwap=str(vwap), order_average=str(average),
                              rounded_summary_differs=average != vwap))
    if total_qty != qty:
        raise ValueError('exit_quantity_conservation')
    sign = D(1 if row['side'] == 'long' else -1)
    gross = sign * (exit_quote-entry_quote)
    if gross != D(str(row['realized_pnl_usdt'])):
        raise ValueError('executed_cash_gross_identity')
    return dict(entry_executed_cash=str(entry_quote), exit_executed_cash=str(exit_quote),
                gross_from_executed_cash=str(gross), quantity=str(total_qty),
                exit_cash_vwap=str(exit_quote/qty), orders=summaries,
                exchange_requeried=False, runtime_changes=0)
