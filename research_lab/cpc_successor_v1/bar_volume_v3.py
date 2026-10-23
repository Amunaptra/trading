"""Read-only candle volume evidence; never substitute zero for absent volume.

Base-asset candle volume is NOT aggressor buy/sell pressure or quote liquidity.
No orders, new subscription, request, threshold or economic admission.
"""
import hashlib
import json
import math
from .five_minute_source_v2 import visible_public_bars


def normalize_volume(raw):
    if raw is None:return dict(volume=None,volume_quality='MISSING')
    try:
        if isinstance(raw,bool) or (isinstance(raw,str) and len(raw)>64):raise ValueError('bounded_scalar_volume')
        value=float(raw)
        if not math.isfinite(value) or value<0:raise ValueError('invalid_volume')
    except (ValueError,TypeError,OverflowError):return dict(volume=None,volume_quality='INVALID')
    return dict(volume=value,volume_quality='OK' if value>0 else 'NO_RECORDED_TRADES')


def receipt_volume(row,*,as_of_ms=None):
    data=normalize_volume(row.get('volume'))
    observed=row.get('volume_observed_at_ms',row.get('received_at_ms'))
    if type(observed) is not int or observed<=0:
        return dict(volume=None,volume_quality='INVALID',volume_observed_at_ms=row.get('received_at_ms'))
    if as_of_ms is not None and observed>as_of_ms:
        return dict(volume=None,volume_quality='NOT_YET_VISIBLE',volume_observed_at_ms=observed)
    if row.get('volume_quality') in ('INVALID','CONFLICT'):
        data=dict(volume=None,volume_quality=row['volume_quality'])
    return dict(data,volume_observed_at_ms=observed)


def merge_same_price_volume(first,second):
    """Keep first price receipt/TTL, mark volume conflict at its observation time.

    Never upgrade an earlier missing-volume event into a historical observation.
    This metadata has no bearing on native price admission/market authority.
    """
    earliest=min((first,second),key=lambda row:row['received_at_ms'])
    from .aggressor_flow_observations_v2 import merge_observations
    if not any('volume' in row or 'volume_quality' in row for row in (first,second)):
        return merge_observations(first,second,earliest)
    result=dict(earliest);a,b=receipt_volume(first),receipt_volume(second)
    known=('OK','NO_RECORDED_TRADES')
    if (a['volume_quality']=='CONFLICT' or b['volume_quality']=='CONFLICT'
            or (a['volume_quality'] in known and b['volume_quality'] in known and a['volume']!=b['volume'])):
        existing=[v['volume_observed_at_ms'] for v in (a,b) if v['volume_quality']=='CONFLICT']
        result.update(volume=None,volume_quality='CONFLICT',volume_observed_at_ms=
            min(existing) if existing else max(a['volume_observed_at_ms'],b['volume_observed_at_ms']))
    return merge_observations(first,second,result)


def volume_evidence(receipts,*,symbol,as_of_ms,max_close_delay_ms):
    source=visible_public_bars(receipts,symbol=symbol,as_of_ms=as_of_ms,max_close_delay_ms=max_close_delay_ms)
    bars=[]
    for price_bar in source['bars']:
        matches=[r for r in receipts if r['received_at_ms']<=as_of_ms and r.get('close_time')==price_bar['close_time']]
        first=min(matches,key=lambda r:r['received_at_ms'])
        values=[receipt_volume(r,as_of_ms=as_of_ms) for r in matches]
        volume=receipt_volume(first,as_of_ms=as_of_ms)
        known={v['volume'] for v in values if v['volume_quality'] in ('OK','NO_RECORDED_TRADES')}
        if len(known)>1:volume=dict(volume=None,volume_quality='CONFLICT',
            volume_observed_at_ms=max(v['volume_observed_at_ms'] for v in values
                if v['volume_quality'] in ('OK','NO_RECORDED_TRADES')))
        bars.append(dict(close_time=price_bar['close_time'],received_at_ms=first['received_at_ms'],
            source_ref=first['source_ref'],**volume))
    data=dict(schema_version='CPCSuccessorCandleVolumeEvidenceV3-research',symbol=symbol,
        source_evidence_id=source['source_evidence_id'],as_of_ms=as_of_ms,bars=bars,
        volume_unit='BASE_ASSET',role='CANDLE_VOLUME_NOT_AGGRESSOR_FLOW',
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
        economic_validation=False,request_count=0)
    data['volume_evidence_id']=hashlib.sha256(json.dumps(data,sort_keys=True,allow_nan=False).encode()).hexdigest()
    return data
