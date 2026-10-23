"""No-IO receipt contract for timely Public closed-5m entry evidence.

Does not subscribe, poll, write Collector data or normalize Demo into Public.
Receipt and close-age bounds must be declared by the eventual feed owner.
"""
import hashlib
import json
import math

FIVE_MINUTES = 300_000


def visible_public_bars(receipts, *, symbol, as_of_ms, max_close_delay_ms):
    if (not isinstance(symbol,str) or not symbol.isalnum() or not symbol.endswith('USDT') or symbol != symbol.upper()
            or type(as_of_ms) is not int or as_of_ms <= 0
            or type(max_close_delay_ms) is not int or max_close_delay_ms < 0):
        raise ValueError('invalid_source_contract_parameters')
    if len(receipts) > 100:
        raise ValueError('five_minute_receipt_resource_bound')
    latest_closed = ((as_of_ms+1)//FIVE_MINUTES)*FIVE_MINUTES-1
    visible = {}
    for row in receipts:
        if not isinstance(row,dict):
            raise ValueError('receipt_object_missing')
        receipt = row.get('received_at_ms')
        if type(receipt) is not int or receipt <= 0:
            raise ValueError('receipt_clock_missing')
        if receipt > as_of_ms:
            continue
        if (row.get('schema_version') != 'CPCSuccessorClosed5mReceiptV2'
                or row.get('symbol') != symbol or row.get('timeframe') != '5m'
                or row.get('market_environment') != 'binance_usdm_public'
                or row.get('closed') is not True
                or row.get('runtime_authority') != 'NONE'
                or row.get('execution_authority') != 'NONE'):
            raise ValueError('source_identity_environment_or_authority_invalid')
        start, end, event = (row.get(k) for k in ('open_time','close_time','event_time_ms'))
        if any(type(v) is not int for v in (start,end,event)) or (
                start < 0 or start % FIVE_MINUTES or end != start+FIVE_MINUTES-1
                or not end < event <= receipt):
            raise ValueError('closed_bar_event_receipt_order_invalid')
        source_ref = row.get('source_ref')
        if not isinstance(source_ref,str) or not source_ref.strip():
            raise ValueError('source_reference_missing')
        bar = {'open_time':start,'close_time':end}
        for key in ('open','high','low','close'):
            raw = row.get(key)
            if isinstance(raw,bool):raise ValueError('invalid_ohlc')
            try:value = float(raw)
            except (ValueError,TypeError) as exc:raise ValueError('invalid_ohlc') from exc
            if not math.isfinite(value) or value <= 0:raise ValueError('invalid_ohlc')
            bar[key]=value
        if bar['low'] > min(bar['open'],bar['close']) or bar['high'] < max(bar['open'],bar['close']):
            raise ValueError('invalid_ohlc_geometry')
        if end in visible and visible[end]['bar'] != bar:
            raise ValueError('conflicting_closed_5m_receipts')
        if end not in visible or receipt < visible[end]['received_at_ms']:
            visible[end]={'bar':bar,'received_at_ms':receipt,'event_time_ms':event,'source_ref':source_ref}
    ordered=sorted(visible)
    if not ordered or ordered[-1] != latest_closed:
        raise ValueError('latest_closed_5m_not_received')
    if any(b-a != FIVE_MINUTES for a,b in zip(ordered,ordered[1:])):
        raise ValueError('five_minute_receipt_gap')
    if as_of_ms-latest_closed > max_close_delay_ms:
        raise ValueError('current_entry_close_age_exceeded')
    evidence=[visible[t] for t in ordered]
    return {'schema_version':'CPCSuccessorClosed5mSourceEvidenceV2',
            'symbol':symbol,'as_of_ms':as_of_ms,'market_environment':'binance_usdm_public',
            'runtime_authority':'NONE','execution_authority':'NONE','eligible_for_execution':False,
            'latest_close_time':latest_closed,'latest_received_at_ms':evidence[-1]['received_at_ms'],
            'close_to_receipt_ms':evidence[-1]['received_at_ms']-latest_closed,
            'source_evidence_id':hashlib.sha256(json.dumps(evidence,sort_keys=True).encode()).hexdigest(),
            'bars':[r['bar'] for r in evidence],'receipts':evidence}
