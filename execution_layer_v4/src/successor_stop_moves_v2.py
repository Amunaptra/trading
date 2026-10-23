"""Durable, single-attempt stop movement; no network or independent writer.

Pending identity is committed in the EXISTING reservation payload before POST.
An unknown response never authorizes another POST, nor removal of the old stop.
Exact pending identity remains owned even if the new stop triggers immediately.
"""
import hashlib
import json
from contextlib import closing
from decimal import Decimal
from pathlib import Path
import sqlite3
import time
from .successor_v4_intent_v2 import same_exchange_entry_price


def number(value):
    result = Decimal(str(value))
    if not result.is_finite(): raise ValueError('nonfinite_stop_move_value')
    return result


def validate_pending(payload, pending):
    entry = payload['entry_order']; request = pending['request']
    if (pending['entry_order_id'] != entry['orderId']
            or request['symbol'] != entry['symbol']
            or request['side'] != ('SELL' if entry['side'] == 'BUY' else 'BUY')
            or request['type'] != 'STOP_MARKET' or request['positionSide'] != 'BOTH'
            or request['reduceOnly'] not in (True, 'true') or request.get('closePosition')
            or request['workingType'] != 'MARK_PRICE'
            or not 0 < number(request['quantity']) <= number(entry['executedQty'])
            or number(request['triggerPrice']) <= 0
            or not isinstance(request['clientAlgoId'], str)
            or not request['clientAlgoId'].startswith('v4pl_')
            or pending['state'] != 'SUBMITTING'):
        raise ValueError('pending_stop_move_owner_changed')
    return pending


def read_pending(path, meta):
    """Read existing active owner only; never create a database on the read path."""
    if meta.get('engine') != 'cpc_successor_entry_v2': return None
    path = Path(path)
    if not path.is_file(): return None
    with closing(sqlite3.connect('file:'+path.as_posix()+'?mode=ro', uri=True, timeout=2)) as db:
        row = db.execute("SELECT payload, length(payload) FROM reservations WHERE candidate=? AND state='FILLED'",
                         (meta['candidate_id'],)).fetchone()
    if row is None: return None
    if row[1] > 1048576: raise ValueError('stop_move_owner_payload_exceeds_bound')
    payload = json.loads(row[0]); pending = payload.get('pending_stop_move')
    if payload['entry_order']['orderId'] != meta['entry_order_id']:
        raise ValueError('stop_move_entry_identity_changed')
    return validate_pending(payload, pending) if pending is not None else None


def claim(ledger, *, candidate_id, entry_order_id, request, position, now_ms):
    """Caller holds shared V4 lock and supplies a NEW authenticated position."""
    if type(now_ms) is not int or now_ms <= 0: raise ValueError('stop_move_clock_invalid')
    with ledger._transaction() as db:
        row = db.execute("SELECT payload FROM reservations WHERE candidate=? AND state='FILLED'",
                         (candidate_id,)).fetchone()
        if row is None: raise ValueError('stop_move_verified_fill_required')
        payload = json.loads(row['payload']); entry = payload['entry_order']
        if type(entry_order_id) is not int or entry_order_id != entry['orderId']:
            raise ValueError('stop_move_entry_identity_changed')
        amount = number(position['positionAmt']); qty = number(request['quantity'])
        sign = 1 if entry['side'] == 'BUY' else -1
        if (position.get('symbol') != entry['symbol'] or position.get('positionSide', 'BOTH') != 'BOTH'
                or not 0 < sign*amount <= number(entry['executedQty'])
                or not same_exchange_entry_price(position['entryPrice'], entry['avgPrice'], entry_order=entry)
                or request.get('symbol') != entry['symbol']
                or request.get('side') != ('SELL' if sign == 1 else 'BUY')
                or request.get('type') != 'STOP_MARKET' or request.get('positionSide') != 'BOTH'
                or request.get('reduceOnly') not in (True, 'true') or request.get('closePosition')
                or request.get('workingType') != 'MARK_PRICE' or qty != abs(amount)
                or number(request['triggerPrice']) <= 0):
            raise ValueError('stop_move_position_or_request_invalid')
        pending = payload.get('pending_stop_move')
        if pending is not None:
            validate_pending(payload, pending)
            return dict(pending=pending, first_attempt=False)
        last = payload.get('last_stop_move', {})
        proposed = dict(request); proposed.pop('clientAlgoId', None)
        previous = dict(last.get('request', {})); previous.pop('clientAlgoId', None)
        if last.get('state') == 'REJECTED' and last.get('entry_order_id') == entry_order_id and proposed == previous:
            return dict(pending=last, first_attempt=False, explicit_rejection=True)
        if len(payload.get('rejected_stop_moves', [])) >= 64:
            raise ValueError('stop_move_rejection_history_capacity')
        history = payload.get('protection_history', [])+payload.get('verified_protection', [])
        if len({r['algoId'] for r in history}) >= 64: raise ValueError('stop_move_history_capacity')
        if not any(r.get('orderType', r.get('type')) == 'STOP_MARKET'
                   and r.get('reduceOnly') in (True, 'true') for r in history):
            raise ValueError('stop_move_existing_protection_required')
        sequence = payload.get('stop_move_sequence', 0)+1
        exact = dict(request)
        exact.pop('clientAlgoId', None)
        body = json.dumps([candidate_id, entry_order_id, sequence, exact], sort_keys=True, allow_nan=False)
        exact['clientAlgoId'] = 'v4pl_'+hashlib.sha256(body.encode()).hexdigest()[:24]
        pending = dict(entry_order_id=entry_order_id, request=exact, claimed_at_ms=now_ms,
                       state='SUBMITTING', sequence=sequence)
        payload.update(pending_stop_move=pending, stop_move_sequence=sequence)
        db.execute('UPDATE reservations SET payload=? WHERE candidate=?',
                   (json.dumps(payload, sort_keys=True, allow_nan=False), candidate_id))
        return dict(pending=pending, first_attempt=True)


def validate_observation(pending, order):
    """Exact CID/geometry/order identity, including an immediately triggered stop."""
    request = pending['request']
    if (type(order.get('algoId')) is not int or order['algoId'] <= 0
            or order.get('clientAlgoId') != request['clientAlgoId']
            or order.get('symbol') != request['symbol'] or order.get('side') != request['side']
            or order.get('positionSide', 'BOTH') != 'BOTH'
            or order.get('orderType', order.get('type')) != 'STOP_MARKET'
            or order.get('reduceOnly') not in (True, 'true')
            or order.get('workingType') != request['workingType']
            or number(order['quantity']) != number(request['quantity'])
            or number(order['triggerPrice']) != number(request['triggerPrice'])
            or order.get('algoStatus') not in ('NEW', 'TRIGGERED', 'FINISHED', 'CANCELED', 'EXPIRED', 'REJECTED')):
        raise ValueError('stop_move_exact_observation_invalid')
    return dict(order)


def observe(ledger, *, candidate_id, entry_order_id, order):
    with ledger._transaction() as db:
        row = db.execute("SELECT payload FROM reservations WHERE candidate=? AND state='FILLED'",
                         (candidate_id,)).fetchone()
        if row is None: raise ValueError('stop_move_verified_fill_required')
        payload = json.loads(row['payload']); pending = payload.get('pending_stop_move')
        if pending is None or pending['entry_order_id'] != entry_order_id:
            raise ValueError('stop_move_pending_identity_missing')
        validate_pending(payload, pending)
        exact = validate_observation(pending, order)
        history = {r['algoId']: r for r in payload.get('protection_history', [])+payload.get('verified_protection', [])}
        if exact['algoId'] in history and history[exact['algoId']].get('clientAlgoId') != exact['clientAlgoId']:
            raise ValueError('stop_move_algo_identity_conflict')
        history[exact['algoId']] = exact
        if len(history) > 64: raise ValueError('stop_move_history_capacity')
        payload['protection_history'] = list(history.values())
        payload['last_stop_move'] = dict(pending, state='OBSERVED', algo_id=exact['algoId'],
                                         algo_status=exact['algoStatus'])
        del payload['pending_stop_move']
        db.execute('UPDATE reservations SET payload=? WHERE candidate=?',
                   (json.dumps(payload, sort_keys=True, allow_nan=False), candidate_id))
        return exact


def pending_leg(client, reservation):
    """Read-only ownership recovery used by exits/cleanup, even after flatness.

    NOT_FOUND is not proof that an unknown POST cannot still have created a stop.
    Capacity stays occupied until exact recovery/cleanup proves safe reuse.
    """
    pending = reservation.get('pending_stop_move')
    if pending is None: return None
    validate_pending(reservation, pending)
    params = {'clientAlgoId': pending['request']['clientAlgoId']}
    response = (client.demo_get('/fapi/v1/algoOrder', params) if hasattr(client, 'demo_get')
                else client.signed_get('/fapi/v1/algoOrder', params))
    if response.get('ok') is not True: raise ValueError('pending_stop_move_lookup_unresolved')
    return validate_observation(pending, response['data'])


def recover(client, ledger, *, candidate_id, entry_order_id, pending):
    """GET and durable ownership only. Never POST or cancel the existing stop."""
    params = {'clientAlgoId': pending['request']['clientAlgoId']}
    response = client.signed_get('/fapi/v1/algoOrder', params)
    if response.get('ok') is not True: raise ValueError('pending_stop_move_lookup_unresolved')
    order = ledger.observe_stop_move(candidate_id=candidate_id, entry_order_id=entry_order_id,
                                    order=response['data'])
    return {'ok': order['algoStatus'] == 'NEW', 'matched_by': 'clientAlgoId', 'order': order}


def definite_rejection(response):
    """Only a directly received, unambiguous USD-M immediate-trigger rejection.

    NOT_FOUND, timeouts, generic HTTP errors and conflicting success evidence
    never authorize clearing a pending POST. No historical inference here.
    """
    return (isinstance(response, dict) and response.get('ok') is False
            and type(response.get('http_status')) is int and response['http_status'] == 400
            and isinstance(response.get('error'), dict)
            and type(response['error'].get('code')) is int and response['error']['code'] == -2021
            and response.get('data') is None
            and not any(k in response or k in response['error'] for k in ('algoId', 'orderId', 'clientAlgoId')))


def record_rejection(ledger, *, candidate_id, entry_order_id, pending, response):
    """Durably bind the observed reject to this exact claim; preserve SL/TP."""
    if not definite_rejection(response): raise ValueError('explicit_stop_rejection_required')
    with ledger._transaction() as db:
        row = db.execute("SELECT payload FROM reservations WHERE candidate=? AND state='FILLED'",
                         (candidate_id,)).fetchone()
        if row is None: raise ValueError('stop_move_verified_fill_required')
        payload = json.loads(row['payload'])
        if payload.get('pending_stop_move') != pending or pending['entry_order_id'] != entry_order_id:
            raise ValueError('stop_move_rejection_identity_changed')
        validate_pending(payload, pending)
        rejected = dict(pending, state='REJECTED', rejection=dict(http_status=400, code=-2021),
                        rejected_at_ms=time.time_ns()//1000000)
        history = payload.get('rejected_stop_moves', [])
        if len(history) >= 64: raise ValueError('stop_move_rejection_history_capacity')
        payload['rejected_stop_moves'] = history+[rejected]
        payload['last_stop_move'] = rejected
        del payload['pending_stop_move']
        db.execute('UPDATE reservations SET payload=? WHERE candidate=?',
                   (json.dumps(payload, sort_keys=True, allow_nan=False), candidate_id))
        return rejected


def submit_once(client, ledger, *, candidate_id, entry_order_id, request, position):
    """Commit BEFORE transport, no POST retries, including unknown outcomes."""
    claimed = ledger.claim_stop_move(candidate_id=candidate_id, entry_order_id=entry_order_id,
        request=request, position=position, now_ms=time.time_ns()//1000000)
    pending = claimed['pending']; submit = {'ok': False, 'reason': 'recovery_only_no_resubmit'}
    if claimed.get('explicit_rejection'):
        return pending['request']['clientAlgoId'], submit, dict(ok=False,
            matched_by='explicit_rejection', reason='unchanged_rejected_stop_no_resubmit',
            rejection=pending['rejection'])
    if claimed['first_attempt']:
        try:
            submit = client.submit_algo_order(pending['request'])
        except (OSError, TimeoutError):
            # Outcome is unknown, but an exact authenticated GET may resolve it.
            submit = {'ok': False, 'reason': 'stop_move_transport_outcome_unknown'}
        if definite_rejection(submit):
            rejected = record_rejection(ledger, candidate_id=candidate_id,
                entry_order_id=entry_order_id, pending=pending, response=submit)
            return pending['request']['clientAlgoId'], submit, dict(ok=False,
                matched_by='explicit_rejection', reason='explicit_rejection_keep_existing_stop',
                rejection=rejected['rejection'])
    verification = recover(client, ledger, candidate_id=candidate_id,
        entry_order_id=entry_order_id, pending=pending)
    return pending['request']['clientAlgoId'], submit, verification
