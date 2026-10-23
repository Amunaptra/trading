"""Cold, causal candle participation evidence. No signal, IO or order authority.

Keep original units and decimal strings. Buy/sell describe executed aggressors,
not new long/short positions, resting liquidity or future continuation.
"""
from decimal import Decimal, InvalidOperation, localcontext
import hashlib
import json

from .five_minute_source_v2 import visible_public_bars

FIELDS = ('base_volume', 'quote_volume', 'taker_buy_base', 'taker_buy_quote', 'trade_count')


def _decimal(value):
    if type(value) not in (str, int) or len(str(value)) > 64:
        raise ValueError('bounded_decimal_required')
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError('invalid_decimal') from exc
    if not number.is_finite() or number < 0 or (number and abs(number.adjusted()) > 64):
        raise ValueError('nonnegative_bounded_decimal_required')
    return number


def normalize_flow(raw):
    """Absent/invalid flow never rejects otherwise valid legacy price evidence."""
    result = dict(quality='MISSING', values=None, reason='incomplete_flow_fields')
    if not isinstance(raw, dict):
        return dict(quality='INVALID', values=None, reason='flow_object_required')
    if any(raw.get(name) is None for name in FIELDS):
        return result
    try:
        numbers = {name: _decimal(raw[name]) for name in FIELDS[:-1]}
        count = raw['trade_count']
        if type(count) is not int or not 0 <= count <= 10**15:
            raise ValueError('invalid_trade_count')
        base, quote, buy_base, buy_quote = (numbers[name] for name in FIELDS[:-1])
        if buy_base > base or buy_quote > quote:
            raise ValueError('taker_buy_exceeds_total')
        if (base == 0) != (quote == 0) or (base == 0) != (count == 0):
            raise ValueError('incoherent_zero_volume_count')
        if (buy_base == 0) != (buy_quote == 0):
            raise ValueError('incoherent_zero_buy_units')
        with localcontext() as context:
            context.prec = 160
            sell_base, sell_quote = base-buy_base, quote-buy_quote
            if (sell_base == 0) != (sell_quote == 0):
                raise ValueError('incoherent_zero_sell_units')
            values = {name: str(value) for name, value in numbers.items()}
            values.update(trade_count=count, taker_sell_base=str(sell_base),
                          taker_sell_quote=str(sell_quote), signed_quote_delta=str(buy_quote-sell_quote))
        return dict(quality='OK' if base else 'NO_RECORDED_TRADES', values=values, reason=None)
    except ValueError as exc:
        return dict(quality='INVALID', values=None, reason=str(exc))


def flow_evidence(receipts, *, symbol, as_of_ms, max_close_delay_ms):
    """Own observation clock: a later complete receipt is never backdated.

    Disagreement between complete visible observations is CONFLICT, not last wins.
    Pure side evidence leaves the legacy price evidence ID exactly unchanged.
    """
    source = visible_public_bars(receipts, symbol=symbol, as_of_ms=as_of_ms,
                                 max_close_delay_ms=max_close_delay_ms)
    bars = []
    for bar in source['bars']:
        rows = sorted((row for row in receipts if row['received_at_ms'] <= as_of_ms
                       and row['close_time'] == bar['close_time']), key=lambda row: row['received_at_ms'])
        observations = []
        for row in rows:
            flow = row.get('aggressor_flow')
            if not isinstance(flow, dict) or flow.get('schema_version') != 'CPCSuccessorAggressorFlowV1-research':
                continue
            if flow.get('observed_at_ms') != row['received_at_ms'] or flow.get('source_ref') != row['source_ref']:
                raise ValueError('flow_receipt_clock_or_reference_mismatch')
            if flow.get('runtime_authority') != 'NONE' or flow.get('execution_authority') != 'NONE':
                raise ValueError('flow_authority_mismatch')
            measured = normalize_flow(flow.get('raw_fields', {}))
            if any(measured[key] != flow.get(key) for key in measured):
                raise ValueError('flow_measurement_mismatch')
            observations.append(dict(measured, observed_at_ms=row['received_at_ms'], source_ref=row['source_ref']))
        complete = [item for item in observations if item['quality'] in ('OK', 'NO_RECORDED_TRADES')]
        if complete:
            item = complete[0]
            def identity(values):
                return tuple(Decimal(str(values[name])) for name in FIELDS)
            conflicts = [other for other in complete[1:]
                         if identity(other['values']) != identity(item['values'])]
            if conflicts:
                item = dict(quality='CONFLICT', values=None, reason='complete_observations_disagree',
                            observed_at_ms=conflicts[0]['observed_at_ms'], source_ref=None)
        else:
            item = observations[0] if observations else dict(quality='MISSING', values=None,
                    reason='no_retained_flow', observed_at_ms=rows[0]['received_at_ms'], source_ref=rows[0]['source_ref'])
        bars.append(dict(close_time=bar['close_time'], **item))
    result = dict(schema_version='CPCSuccessorAggressorFlowEvidenceV1-research',
        symbol=symbol, as_of_ms=as_of_ms, price_evidence_id=source['source_evidence_id'], bars=bars,
        runtime_authority='NONE', execution_authority='NONE', eligible_for_execution=False,
        economic_validation=False, request_count=0)
    result['evidence_id'] = hashlib.sha256(json.dumps(result, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return result
