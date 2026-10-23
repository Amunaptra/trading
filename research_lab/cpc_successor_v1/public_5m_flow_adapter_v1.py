"""Opt-in cold wrapper of existing adapter; not imported by live coverage worker.

No network request/subscription; retains fields already in REST/WS payloads.
Original price receipt schema, IDs, clocks and volume normalization are unchanged.
"""
from . import public_5m_feed_v2 as legacy
from .aggressor_flow_v1 import FIELDS, normalize_flow


def _attach(row, raw):
    # Bound research payload even when a malformed field arrives. The original
    # legacy source_ref already hashes the entire transport message.
    fields = {name: value if type(value) in (str, int) and len(str(value)) <= 64
              else None for name, value in raw.items()}
    flow = normalize_flow(raw)
    if fields != raw:
        flow = dict(quality='INVALID', values=None, reason='bounded_decimal_required')
        # Keep replay deterministic for unsupported raw types.
        fields = {name: 'invalid' for name in FIELDS}
        flow = normalize_flow(fields)
    return dict(row, aggressor_flow=dict(flow,
        schema_version='CPCSuccessorAggressorFlowV1-research', raw_fields=fields,
        observed_at_ms=row['received_at_ms'], source_ref=row['source_ref'],
        runtime_authority='NONE', execution_authority='NONE'))


def closed_ws_receipt(payload, *, symbol, received_at_ms):
    row = legacy.closed_ws_receipt(payload, symbol=symbol, received_at_ms=received_at_ms)
    if row is None:
        return None
    candle = payload.get('data', payload)['k']
    raw = dict(zip(FIELDS, (candle.get(key) for key in ('v', 'q', 'V', 'Q', 'n'))))
    return _attach(row, raw)


def bootstrap_receipts(payload, *, symbol, requested_at_ms, received_at_ms):
    rows = legacy.bootstrap_receipts(payload, symbol=symbol, requested_at_ms=requested_at_ms,
                                     received_at_ms=received_at_ms)
    closed = [raw for raw in payload if raw[6] < requested_at_ms]
    return [_attach(row, dict(zip(FIELDS, (raw[index] if len(raw) > index else None
                            for index in (5, 7, 9, 10, 8))))) for row, raw in zip(rows, closed)]
