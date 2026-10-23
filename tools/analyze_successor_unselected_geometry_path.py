"""Unqualified event-range price-path diagnostic; never native strategy PnL."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import importlib
import json
from pathlib import Path
import sys
import types

FIVE=300_000


def measure(event,history,minutes):
    entry=event['entry'];owner=entry['entry_owner']['state'];active=owner['active']
    side=active['side'];sign=D(1 if side=='long' else -1)
    if side not in ('long','short'):raise ValueError('side_invalid')
    raw=entry['signal_receipt'];at=raw['close_time'];visible=raw['received_at_ms']
    recent=owner['recent'][-3:]
    if [b['close_time'] for b in recent]!=[at-2*FIVE,at-FIVE,at] or active['first_cross']!=at:
        raise ValueError('sealed_entry_history_invalid')
    reference=D(str(raw['close']))
    if D(str(recent[-1]['close']))!=reference:raise ValueError('sealed_signal_mismatch')
    stop=min(D(str(b['low'])) for b in recent) if sign>0 else max(D(str(b['high'])) for b in recent)
    risk=sign*(reference-stop)
    if risk<=0 or not reference.is_finite() or not at<visible<at+FIVE:raise ValueError('reference_or_visibility_invalid')
    target=reference+sign*2*risk;end=at+minutes*60_000
    clocks=list(range(at+FIVE,end+1,FIVE));index={b['close_time']:b for b in history}
    if len(index)!=len(history):raise ValueError('duplicate_forward_receipt')
    result=dict(event_id=event['event_id'],entry_sha256=event['entry_sha256'],symbol=entry['symbol'],side=side,
        signal_close=at,horizon_minutes=minutes,reference=str(reference),stop=str(stop),target=str(target),
        risk_price=str(risk),state='NO_TOUCH',observed_bars=0,entry_feature_available=entry['features'] is not None,
        pre_entry_volume_quality=(entry['features'] or {}).get('formation_volume',{}).get('quality','UNKNOWN'))
    for clock in clocks:
        if clock not in index:
            result['state']='RIGHT_CENSORED';break
        b=index[clock];op,hi,lo,cl=(D(str(b[k])) for k in ('open','high','low','close'))
        if (b.get('symbol')!=entry['symbol'] or b.get('market_environment')!='binance_usdm_public' or
            b.get('closed') is not True or b.get('timeframe')!='5m' or b['open_time']!=clock-FIVE+1 or
            not all(v.is_finite() and v>0 for v in (op,hi,lo,cl)) or lo>min(op,cl) or hi<max(op,cl)):
            raise ValueError('forward_receipt_invalid')
        result['observed_bars']+=1
        sl=lo<=stop if sign>0 else hi>=stop;tp=hi>=target if sign>0 else lo<=target
        if not(sl or tp):continue
        result.update(state='PRE_VISIBLE_BAR_AMBIGUOUS' if b['open_time']<visible else
            'SAME_BAR_BOTH_AMBIGUOUS' if sl and tp else 'STOP_FIRST' if sl else 'TARGET_FIRST',touch_close=clock)
        break
    return result


def analyze(cohort,archive):
    rows=[];unknown=[]
    for event in cohort['events'].values():
        try:
            measured=[measure(event,archive['histories'][event['entry']['symbol']],m) for m in (15,60,120)]
            rows.extend(measured)
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(event_id=event.get('event_id'),reason=str(exc)))
    groups=[]
    for minutes in (15,60,120):
        for side in ('all','long','short'):
            chosen=[r for r in rows if r['horizon_minutes']==minutes and (side=='all' or r['side']==side)]
            groups.append(dict(minutes=minutes,side=side,n=len(chosen),states=dict(Counter(r['state'] for r in chosen))))
    return dict(rows=rows,unavailable=unknown,groups=groups,native_strategy_backtest=False,
        economic_validation=False,financial_writes=0,exchange_requests=0,threshold_search=False,
        role='UNQUALIFIED_EVENT_RANGE_BORROWED_THREE_BAR_STOP_TWO_R_TARGET_PUBLIC_PRICE_TOUCH_NOT_FILLS')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('cohort','archive','proof','contract','output'):parser.add_argument(key,type=Path)
    parser.add_argument('--stage-root',type=Path,default=Path(__file__).resolve().parents[1]/'tmp/successor_setup_geometry')
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_output_required')
    data=[]
    for path in (args.cohort,args.archive,args.proof,args.contract):
        if path.stat().st_size>96*1024**2:raise ValueError('cold_source_bound')
        data.append(path.read_bytes())
    cohort,archive,proof=(json.loads(b) for b in data[:3]);sha=lambda b:hashlib.sha256(b).hexdigest()
    if (proof.get('archive_reconstruction_verified') is not True or proof['cohort_file_sha256']!=sha(data[0]) or
        proof['archive_file_sha256']!=sha(data[1]) or cohort['contracts']!=archive['contracts'] or archive['unavailable']):
        raise ValueError('verified_source_join_required')
    name='successor_unselected_geometry_pure_stage'
    package=types.ModuleType(name);package.__path__=[str(args.stage_root)]
    sys.modules[name]=package;module=importlib.import_module(name+'.formation_cohort_v3')
    module.validate(cohort)
    report=analyze(cohort,archive);report['source_sha256']=[sha(b) for b in data]
    args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('rows','unavailable')}))


if __name__=='__main__':main()
