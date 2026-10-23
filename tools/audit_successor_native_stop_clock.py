"""Trace native stop creation and bounded pre-fill MARK exposure, no market IO."""
import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal as D
import hashlib,json
from pathlib import Path
from research_lab.cpc_successor_v1.setup_lifecycle_v3 import Bar,FIVE


def measure(row,path=None):
    p=row['pattern'];at=p['signal_close_time'];side=row['side']
    if side not in ('long','short'):raise ValueError('invalid_side')
    bars=sorted((b for b in row['causal_pre_bars'] if b['close_time']<=at),key=lambda b:b['close_time'])[-3:]
    if [b['close_time'] for b in bars]!=[at-2*FIVE,at-FIVE,at]:raise ValueError('native_stop_window_missing')
    if set(row['conflicting_close_times']).intersection(b['close_time'] for b in bars):raise ValueError('stop_window_price_conflict')
    for b in bars:
        Bar.parse(b)
        if b['received_at_ms']>p['as_of_ms']:raise ValueError('future_stop_receipt')
    computed=(min if side=='long' else max)(D(b['low' if side=='long' else 'high']) for b in bars)
    native=D(str(p['stop_price']));reference=D(str(p['signal_reference']))
    match=abs(computed-native)<=max(abs(computed),abs(native))*D('1e-12')
    if (reference-native)*(1 if side=='long' else -1)<=0:raise ValueError('native_risk_invalid')
    result=dict(candidate=row['candidate'],symbol=row['symbol'],side=side,outcome=row['outcome'],
        net=row['net'],signal_close=at,stop_known_at=p['as_of_ms'],computed_stop=str(computed),
        native_stop=str(native),stop_matches_three_bar_extreme=match,
        stop_rows=[b['close_time'] for b in bars],
        precreation_wicks_are_not_post_creation_invalidation=True,
        prefill_state='DEMO_MARK_PATH_NOT_AVAILABLE',actual_fill_safe_side=None)
    if path is None:return result
    if (path['candidate']!=row['candidate'] or path['symbol']!=row['symbol'] or path['side']!=side or
        path['market_environment']!='binance_futures_demo' or path['http_status']!=200 or
        not path['ok'] or path['interval_ms']!=60000 or not path['complete_grid']):
        raise ValueError('unverified_mark_join')
    fill=path['entry_ms'];opened=int(datetime.fromisoformat(row['opened_at']).timestamp()*1000)
    if fill!=opened or fill<p['as_of_ms']:raise ValueError('fill_clock_mismatch')
    low=p['as_of_ms'];cover=[b for b in path['bars'] if b['open_time']<=fill and b['close_time']>=low]
    needed=list(range((low//60000)*60000,(fill//60000)*60000+1,60000))
    if [b['open_time'] for b in cover]!=needed:raise ValueError('prefill_mark_grid_missing')
    for b in cover:
        o,h,l,c=(D(str(b[k])) for k in ('open','high','low','close'))
        if (b['close_time']!=b['open_time']+59999 or not all(v.is_finite() and v>0 for v in (o,h,l,c))
            or l>min(o,c) or h<max(o,c)):raise ValueError('mark_geometry_invalid')
    emitted_stop=D(str(path['original_stop']))
    def touched(b):
        return D(b['low'])<=emitted_stop if side=='long' else D(b['high'])>=emitted_stop
    full=[b for b in cover if b['open_time']>=low and b['close_time']<fill]
    state=('DEFINITE_PREFILL_MARK_STOP_TOUCH' if any(map(touched,full)) else
        'PARTIAL_MINUTE_TOUCH_TIMING_UNKNOWN' if any(map(touched,cover)) else
        'NO_MARK_STOP_TOUCH_IN_COVERING_MINUTES')
    result.update(prefill_state=state,emitted_original_stop=str(emitted_stop),
        fill_ms=fill,plan_to_fill_ms=fill-low,covering_minutes=len(cover),
        actual_fill_safe_side=(D(path['actual_entry'])-emitted_stop)*(1 if side=='long' else -1)>0,
        mark_scope='MARK_NOT_CONTRACT_PRICE_AND_NOT_TICK_SEQUENCE')
    return result


def main():
    parser=argparse.ArgumentParser()
    for name in ('original','later','mark','output'):parser.add_argument(name,type=Path)
    a=parser.parse_args();hashes={};sources={}
    for name in ('original','later','mark'):
        raw=getattr(a,name).read_bytes()
        if len(raw)>32*1024**2:raise ValueError('source_bound')
        hashes[name]=hashlib.sha256(raw).hexdigest();sources[name]=json.loads(raw)
    if len(sources['original']['rows'])!=100 or len(sources['later']['rows'])!=15:raise ValueError('full_cohort_required')
    paths={r['candidate']:r for r in sources['mark']['rows']}
    if len(paths)!=len(sources['mark']['rows']):raise ValueError('duplicate_mark_candidate')
    rows=[];unknown=[]
    for cohort in ('original','later'):
        for r in sources[cohort]['rows']:
            try:rows.append(dict(cohort=cohort,**measure(r,paths.get(r['candidate']))))
            except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(candidate=r['candidate'],reason=str(exc)))
    result=dict(rows=rows,unknown=unknown,source_hashes=hashes,
        stop_matches=sum(r['stop_matches_three_bar_extreme'] for r in rows),
        prefill_states=dict(Counter(r['prefill_state'] for r in rows)),
        all_available_actual_fills_safe=all(r['actual_fill_safe_side'] is True for r in rows if r['actual_fill_safe_side'] is not None),
        prefill_states_by_outcome={out:dict(Counter(r['prefill_state'] for r in rows if r['outcome']==out)) for out in ('stop','profit_lock','tp1')},
        exchange_requests=0,financial_writes=0,economic_validation=False,runtime_authority='NONE',execution_authority='NONE')
    result['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':main()
