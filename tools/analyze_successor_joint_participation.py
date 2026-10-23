"""Original controls + causal hourly participation + frozen OI; no fitted rule."""
from collections import Counter,defaultdict
from decimal import Decimal as D
import json
from statistics import fmean,median

from research_lab.cpc_successor_v1.aggressor_flow_v1 import normalize_flow

HOUR=3600000


def context_hour(close_time):return (close_time//HOUR)*HOUR-1


def identity(row):return (row.get('candidate',row.get('candidate_id')),json.dumps(row['versions'],sort_keys=True))


def pressure(raw, *, side, as_of, hourly_close):
    if raw is None:return dict(state='MISSING',sign='UNKNOWN',aligned_fraction=None)
    if (raw['received_at_ms']>as_of or raw['close_time']!=hourly_close
            or raw['received_at_ms']<=raw['close_time']):raise ValueError('causal_flow_clock')
    measured=normalize_flow(dict(base_volume=raw.get('volume'),quote_volume=raw.get('quote_volume'),
        taker_buy_base=raw.get('taker_buy_base'),taker_buy_quote=raw.get('taker_buy_quote'),trade_count=raw.get('trade_count')))
    result=dict(state=measured['quality'],sign='UNKNOWN',aligned_fraction=None,measurement=measured,
        selected_receipt=raw,age_ms=as_of-hourly_close,received_age_ms=as_of-raw['received_at_ms'])
    if measured['quality']=='OK':
        if side not in ('long','short'):raise ValueError('side')
        fraction=D(measured['values']['signed_quote_delta'])/D(measured['values']['quote_volume'])
        aligned=fraction*(1 if side=='long' else -1)
        result.update(aligned_fraction=str(aligned),sign='ALIGNED' if aligned>0 else 'OPPOSED' if aligned<0 else 'BALANCED')
    return result


def summarize(rows):
    groups=defaultdict(list)
    for row in rows:
        for status in ('ALL',row['structural']):
            groups[(row['side'],status,row['oi_sign'],row['flow']['sign'])].append(row)
    summaries=[]
    for (side,status,oi,flow),rs in sorted(groups.items()):
        known=[float(r['price_path']['signed_fraction']) for r in rs if r['price_path']['quality']=='COMPLETE_CLOSED_PUBLIC_PATH']
        summaries.append(dict(side=side,structural=status,oi_sign=oi,flow_sign=flow,n=len(rs),
            price_known=len(known),price_unknown=len(rs)-len(known),
            mean_signed_fraction=fmean(known) if known else None,
            median_signed_fraction=median(known) if known else None))
    return dict(groups=summaries,flow_states=dict(Counter(r['flow']['state'] for r in rows)))


def join(source,oi,flows):
    index={identity(r):r for r in oi['rows']};rows=[];seen=set()
    if len(index)!=len(oi['rows']):raise ValueError('duplicate_oi_identity')
    for c in source['rows']:
        key=identity(c)
        if key in seen:raise ValueError('duplicate_control_identity')
        seen.add(key);r=index[key]
        for field in ('symbol','side','close_time','structural'):
            if c[field]!=r[field]:raise ValueError('original_identity')
        if c['path']!=r['price_path']:raise ValueError('original_price_path_changed')
        at=c['original_geometry']['as_of_ms'];hour=context_hour(c['close_time'])
        f=flows[key]
        measured=pressure(f.get('selected'),side=c['side'],as_of=at,hourly_close=hour)
        if f['conflicts']:measured=dict(state='CONFLICT',sign='UNKNOWN',aligned_fraction=None,conflicts=f['conflicts'])
        rows.append(dict(candidate=r['candidate'],symbol=r['symbol'],side=r['side'],close_time=r['close_time'],
            versions=r['versions'],structural=r['structural'],original_as_of_ms=at,hourly_context_close=hour,
            oi_sign=r['oi_sign'],oi_quantity_change_30m=r['oi'].get('oi_quantity_change_30m'),
            oi_latest_point_ms=r['oi'].get('latest_point_ms'),flow=measured,price_path=r['price_path'],
            original_hourly_receipt_cutoff_ms=None))
    if seen!=set(index) or set(flows)!=seen:raise ValueError('full_population_required')
    return dict(rows=rows,**summarize(rows),denominator=len(rows),runtime_authority='NONE',
        economic_validation=False,threshold_search=False,financial_writes=0,request_count=0)
