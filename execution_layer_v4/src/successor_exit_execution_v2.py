"""Frozen successor TP transport and authenticated exit-quantity conservation.

No order authority, IO, stop weakening or price re-computation. Adoption by
the dispatcher requires exchange trigger/partial-fill/race acceptance first.
"""
from decimal import Decimal

from .successor_v4_intent_v2 import same_exchange_entry_price

TP_TYPES = frozenset(('TAKE_PROFIT_MARKET', 'TAKE_PROFIT'))
TERMINAL = frozenset(('FILLED', 'CANCELED', 'EXPIRED', 'EXPIRED_IN_MATCH'))


def target_request(request, *, order_type='TAKE_PROFIT_MARKET'):
    """Use the already rounded original trigger as the exact TP price bound."""
    if order_type not in TP_TYPES:
        raise ValueError('successor_tp_order_type_invalid')
    out = dict(request)
    if out.get('reduceOnly') not in (True, 'true') or out.get('closePosition'):
        raise ValueError('successor_tp_reduce_only_required')
    out['type'] = order_type
    out.pop('price', None)
    out.pop('timeInForce', None)
    if order_type == 'TAKE_PROFIT':
        price = Decimal(str(out['stopPrice']))
        if not price.is_finite() or price <= 0:
            raise ValueError('successor_tp_price_invalid')
        out.update(price=out['stopPrice'], timeInForce='GTC')
    return out


def exit_progress(*, entry, position, exits, owned_order_ids, submitted_at_ms):
    """Require exact owned fills plus remaining position to equal original fill.

    An open TP may have positive executedQty; it is not a CLOSED transaction.
    Partial TP then SL must aggregate BOTH exits; quantity disappearance, a
    manual exit, unrelated fills or duplicate rows are not ownership evidence.
    Caller obtains owned IDs from exact Algo->child reads, never symbol history.
    """
    symbol = entry['symbol']
    qty = Decimal(entry['executedQty'])
    amount = Decimal(position['positionAmt'])
    if (not qty.is_finite() or qty <= 0 or not amount.is_finite()
            or entry.get('side') not in ('BUY', 'SELL')
            or position.get('symbol') != symbol or position.get('positionSide') != 'BOTH'):
        raise ValueError('successor_exit_position_identity_invalid')
    sign = Decimal(1) if entry['side'] == 'BUY' else Decimal(-1)
    remaining = sign * amount
    if not 0 <= remaining <= qty:
        raise ValueError('successor_exit_position_side_or_size_changed')
    if remaining and not same_exchange_entry_price(position['entryPrice'], entry['avgPrice'], entry_order=entry):
        raise ValueError('successor_exit_entry_price_changed')
    ids = set()
    executed = Decimal(0)
    evidence = []
    for row in exits:
        identity = row.get('orderId')
        filled = Decimal(row['executedQty'])
        original = Decimal(row['origQty'])
        if (type(identity) is not int or identity not in owned_order_ids or identity in ids
                or row.get('symbol') != symbol or row.get('positionSide') != 'BOTH'
                or row.get('side') != ('SELL' if sign == 1 else 'BUY')
                or row.get('reduceOnly') not in (True, 'true')
                or row.get('status') not in TERMINAL | {'NEW', 'PARTIALLY_FILLED'}
                or not filled.is_finite() or not original.is_finite() or not 0 <= filled <= original <= qty
                or int(row['updateTime']) < submitted_at_ms):
            raise ValueError('successor_exit_order_identity_invalid')
        if row['status'] == 'FILLED' and filled != original:
            raise ValueError('successor_exit_fill_quantity_inconsistent')
        if row['status'] == 'NEW' and filled != 0:
            raise ValueError('successor_exit_new_order_has_fills')
        ids.add(identity)
        executed += filled
        evidence.append(dict(row))
    if executed + remaining != qty:
        raise ValueError('successor_exit_quantity_not_conserved')
    # A fully reduced position may still have a resting child remainder; it
    # cannot release the symbol until exact cleanup verifies terminal children.
    pending = [r['orderId'] for r in evidence if r['status'] not in TERMINAL]
    return dict(original_quantity=str(qty), exited_quantity=str(executed),
        remaining_quantity=str(remaining), partial_exit=0 < executed < qty,
        flat=remaining == 0, pending_child_order_ids=pending,
        closure_ready=remaining == 0 and not pending, exit_orders=evidence)
