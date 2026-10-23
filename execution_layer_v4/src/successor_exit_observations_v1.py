"""Bounded audit-only retention of already-read owned Algo responses.

Never authorizes/releases an order, infers a trigger clock, or edits source plans.
Optional audit errors must not change the established exit/cleanup decision.
"""
import json

SCHEMA = 'SuccessorOwnedExitAlgoObservationsV1'


def retain_exit_algo_observations(payload, evidence):
    observations = evidence.get('algo_observations')
    if observations is None:
        return  # old callers/history remain valid; do not fabricate observations
    try:
        if not isinstance(observations, list) or len(observations) > 64:
            raise ValueError('row_bound')
        entry = payload['entry_order']
        registry = {r['algoId']: r for r in
                    payload.get('protection_history', []) + payload.get('verified_protection', [])}
        pending = (payload.get('pending_stop_move') or {}).get('request')
        owned = set(evidence['owned_algo_ids'])
        children = {r['orderId']: r for r in evidence['orders']}
        previous = payload.get('exit_algo_observations') or {}
        if previous and (previous['candidate_id'] != payload['candidate_id'] or
                         previous['entry_order_id'] != entry['orderId']):
            raise ValueError('previous_owner')
        merged = {r['response']['algoId']: r for r in previous.get('observations', [])}
        seen = set()
        for item in observations:
            row = item['response']; identity = row['algoId']; received = item['received_at_ms']
            saved = registry.get(identity)
            if saved is None and pending and row.get('clientAlgoId') == pending.get('clientAlgoId'):
                saved = pending
            if (type(identity) is not int or identity not in owned or identity in seen or saved is None
                    or type(received) is not int or received <= 0
                    or row.get('symbol') != entry['symbol']
                    or row.get('clientAlgoId') != saved.get('clientAlgoId')):
                raise ValueError('observation_identity')
            actual = row.get('actualOrderId')
            if actual and int(actual) > 0:
                child = children[int(actual)]
                if child['symbol'] != entry['symbol']:
                    raise ValueError('child_identity')
            seen.add(identity)
            # Preserve the response body, not an incomplete field projection.
            # Headers/signing params are never part of this gateway data object.
            encoded = json.dumps(row, allow_nan=False)
            if len(encoded.encode()) > 65536:
                raise ValueError('response_byte_bound')
            observation = dict(received_at_ms=received,
                               response=json.loads(encoded))
            if received >= merged.get(identity, {}).get('received_at_ms', 0):
                merged[identity] = observation
        result = dict(schema_version=SCHEMA, candidate_id=payload['candidate_id'],
                      entry_order_id=entry['orderId'], observations=[merged[k] for k in sorted(merged)],
                      clock_contract='received_at_ms_LOCAL_TRIGGER_TIME_EXCHANGE_OR_UNKNOWN')
        if len(merged) > 64 or len(json.dumps(result, allow_nan=False).encode()) > 65536:
            raise ValueError('byte_bound')
        payload['exit_algo_observations'] = result
        payload.pop('exit_algo_observation_error', None)
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
        # Explicitly degraded audit, not a new trading gate or execution incident.
        payload['exit_algo_observation_error'] = 'INVALID_OR_OVERSIZED_OPTIONAL_AUDIT_OBSERVATION'
