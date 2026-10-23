"""Price-controlled TP engineering contract. NOT a live order owner.

Consumes exact gateway reads; never discovers orders by symbol, renews a target,
submits a MARKET fallback, cancels a stop, or releases a reservation. Persist the
frozen contract in the existing reservation before submitting its conditional.
Natural activation requires separate exchange acceptance, not fixture success.
"""
from copy import deepcopy
from decimal import Decimal
import hashlib
import json

from .successor_exit_execution_v2 import TERMINAL, exit_progress, target_request

SCHEMA = 'SuccessorTPPriceControlV1'


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def _positive(value):
    number = Decimal(str(value))
    if not number.is_finite() or number <= 0:
        raise ValueError('tp_control_positive_number_required')
    return number


def freeze(*, entry, target, stop, submitted_at_ms, timeout_ms,
           timeout_action='KEEP_LIMIT'):
    """Timeout starts at exact child activation, NOT placement or restart.

    Timeout is explicit engineering policy, not a fitted profitability threshold.
    KEEP_LIMIT retains both orders; CANCEL_AND_HOLD_STOP cancels only the exact
    triggered TP child and retains protection. Neither authorizes market exit.
    """
    if (type(submitted_at_ms) is not int or submitted_at_ms <= 0
            or type(timeout_ms) is not int or timeout_ms <= 0
            or timeout_action not in ('KEEP_LIMIT', 'CANCEL_AND_HOLD_STOP')):
        raise ValueError('tp_control_policy_invalid')
    request = target_request(target, order_type='TAKE_PROFIT')
    side = 'SELL' if entry.get('side') == 'BUY' else 'BUY'
    if (entry.get('side') not in ('BUY', 'SELL')
            or type(entry.get('orderId')) is not int or entry['orderId'] <= 0
            or request.get('symbol') != entry['symbol'] or request.get('side') != side
            or request.get('positionSide') != 'BOTH'
            or request.get('workingType') != 'MARK_PRICE'
            or _positive(request['quantity']) != _positive(entry['executedQty'])
            or not request.get('newClientOrderId')):
        raise ValueError('tp_control_target_identity_invalid')
    price, initial, loss = map(_positive, (request['price'], entry['avgPrice'], stop))
    if not (loss < initial < price if entry['side'] == 'BUY' else price < initial < loss):
        raise ValueError('tp_control_geometry_invalid')
    value = dict(schema_version=SCHEMA, entry=deepcopy(entry), target=request,
                 original_stop=str(loss), submitted_at_ms=submitted_at_ms,
                 timeout_ms=timeout_ms, timeout_action=timeout_action)
    return dict(value, contract_hash=_hash(value))


def assess(contract, *, position, exits, owned_order_ids, tp_algo,
           stop, stop_algo_id, observed_at_ms, now_ms,
           max_read_age_ms, cleanup_verified=False):
    """Pure bounded decision; exchange writes and durable claims stay in V4.

    tp_algo must come from exact original clientAlgoId lookup, not open lists.
    Missing/stale reads are UNKNOWN, never permission for a new closing order.
    exit_progress enforces all owned fills + authenticated remaining = entry.
    Caller performs its existing fresh-read/claim protocol before any action.
    """
    value = {k: v for k, v in contract.items() if k != 'contract_hash'}
    if value.get('schema_version') != SCHEMA or contract.get('contract_hash') != _hash(value):
        raise ValueError('tp_control_contract_changed')
    result = dict(schema_version=SCHEMA, contract_hash=contract['contract_hash'],
                  state='RECONCILE_REQUIRED', actions=[], release_reservation=False,
                  market_fallback_allowed=False)
    clocks = (observed_at_ms, now_ms, max_read_age_ms)
    if (any(type(v) is not int for v in clocks) or max_read_age_ms <= 0
            or not contract['submitted_at_ms'] <= observed_at_ms <= now_ms
            or now_ms-observed_at_ms > max_read_age_ms):
        return dict(result, reason='read_missing_stale_or_future')
    expected = contract['target']
    if (tp_algo.get('clientAlgoId') != expected['newClientOrderId']
            or tp_algo.get('symbol') != expected['symbol']
            or tp_algo.get('side') != expected['side']
            or tp_algo.get('positionSide') != 'BOTH'
            or tp_algo.get('orderType') != 'TAKE_PROFIT'
            or tp_algo.get('reduceOnly') not in (True, 'true')
            or tp_algo.get('workingType') != 'MARK_PRICE'
            or tp_algo.get('timeInForce') != 'GTC'
            or _positive(tp_algo.get('price', 0)) != _positive(expected['price'])
            or _positive(tp_algo.get('triggerPrice', 0)) != _positive(expected['stopPrice'])
            or _positive(tp_algo.get('quantity', 0)) != _positive(expected['quantity'])):
        return dict(result, reason='original_tp_algo_identity_mismatch')
    actual = tp_algo.get('actualOrderId')
    if isinstance(actual, bool) or not str(actual).isascii() or not str(actual).isdigit() or int(actual) <= 0:
        return dict(result, reason='exact_tp_child_unknown')
    tp_child_id = int(actual)
    triggered_at_ms = tp_algo.get('triggerTime')
    children = [r for r in exits if r.get('orderId') == tp_child_id]
    if len(children) != 1 or tp_child_id not in owned_order_ids:
        return dict(result, reason='exact_tp_child_missing_or_duplicate')
    child = children[0]
    if (child.get('type') != 'LIMIT' or child.get('timeInForce') != 'GTC'
            or _positive(child.get('price', 0)) != _positive(expected['price'])
            or _positive(child.get('origQty', 0)) != _positive(expected['quantity'])):
        return dict(result, reason='tp_child_frozen_price_or_quantity_mismatch')
    progress = exit_progress(entry=contract['entry'], position=position, exits=exits,
                             owned_order_ids=owned_order_ids,
                             submitted_at_ms=contract['submitted_at_ms'])
    result['progress'] = progress
    if Decimal(child['executedQty']) > 0:
        average = _positive(child.get('avgPrice', 0))
        bound = Decimal(expected['price'])
        if not (average <= bound if child['side'] == 'BUY' else average >= bound):
            return dict(result, reason='tp_fill_outside_frozen_price_bound')
    if progress['flat']:
        ready = progress['closure_ready'] and cleanup_verified is True
        return dict(result, state='CLOSED_ELIGIBLE' if ready else 'FLAT_CLEANUP_PENDING',
                    reason='owned_conserved_flat', release_reservation=False)
    # A stale/missing protective leg never becomes a reason to remove the TP.
    sign = 1 if contract['entry']['side'] == 'BUY' else -1
    stop_price = Decimal(str(stop.get('triggerPrice', 'NaN')))
    remaining = Decimal(progress['remaining_quantity'])
    stop_qty = Decimal(str(stop.get('quantity', 'NaN')))
    if (type(stop_algo_id) is not int or stop_algo_id <= 0
            or stop.get('algoId') != stop_algo_id or stop.get('symbol') != expected['symbol']
            or stop.get('positionSide') != 'BOTH' or stop.get('side') != expected['side']
            or stop.get('orderType') != 'STOP_MARKET' or stop.get('algoStatus') != 'NEW'
            or stop.get('reduceOnly') not in (True, 'true')
            or stop.get('workingType') != 'MARK_PRICE'
            or not stop_price.is_finite() or stop_price <= 0
            or not stop_qty.is_finite() or stop_qty < remaining
            or sign*(stop_price-Decimal(contract['original_stop'])) < 0):
        return dict(result, reason='stop_protection_not_verified')
    if (type(triggered_at_ms) is not int
            or not contract['submitted_at_ms'] <= triggered_at_ms <= observed_at_ms):
        return dict(result, reason='original_trigger_clock_unknown')
    if child['status'] in TERMINAL:
        return dict(result, state='HOLD_STOP', reason='tp_terminal_remaining_position')
    expired = now_ms >= triggered_at_ms+contract['timeout_ms']
    if not expired:
        return dict(result, state='PARTIAL_LIMIT' if progress['partial_exit'] else 'WAIT_LIMIT',
                    reason='original_price_bound_active')
    if contract['timeout_action'] == 'KEEP_LIMIT':
        return dict(result, state='TIMEOUT_LIMIT_RETAINED', reason='nonfill_stop_and_limit_retained')
    # Cancellation ACK alone never moves this into HOLD_STOP. Next exact read
    # must prove terminal state and conserve any fills that raced cancellation.
    return dict(result, state='CANCEL_CHILD_REQUIRED', reason='explicit_timeout_policy',
                actions=[dict(kind='CANCEL_EXACT_TP_CHILD', symbol=expected['symbol'],
                              order_id=tp_child_id,
                              action_key=_hash([contract['contract_hash'], tp_child_id, 'cancel']))])
