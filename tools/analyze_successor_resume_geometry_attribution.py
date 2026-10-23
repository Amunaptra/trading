"""Disentangle entry-clock and protective geometry on already sealed resumes."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_resume_pairs import FIVE


def touch(history,symbol,side,start,visible,stop,target,end):
    sign=1 if side=='long' else -1
    index={r['close_time']:r for r in history}
    if len(index)!=len(history):raise ValueError('duplicate_receipt')
    for clock in range(start+FIVE,end+1,FIVE):
        if clock not in index:return dict(state='RIGHT_CENSORED')
        b=index[clock];op,hi,lo,cl=(D(str(b[k])) for k in ('open','high','low','close'))
        if (b['symbol']!=symbol or b['market_environment']!='binance_usdm_public' or
            b['timeframe']!='5m' or b['closed'] is not True or b['open_time']!=clock-FIVE+1 or
            not all(v.is_finite() and v>0 for v in (op,hi,lo,cl)) or
            lo>min(op,cl) or hi<max(op,cl)):
            raise ValueError('source_geometry_invalid')
        sl=lo<=stop if sign>0 else hi>=stop;tp=hi>=target if sign>0 else lo<=target
        if sl or tp:return dict(state='PRE_VISIBLE_BAR_AMBIGUOUS' if b['open_time']<visible else
            'SAME_BAR_BOTH_AMBIGUOUS' if sl and tp else 'STOP_FIRST' if sl else 'TARGET_FIRST',touch_close=clock)
    return dict(state='NO_TOUCH')


def measure(event,pair,history):
    baseline=pair['baseline'];alternative=pair['resume'];sign=D(1 if pair['side']=='long' else -1)
    initial=event['entry']['signal_receipt'];clock=initial['close_time']+pair['delay_minutes']*60_000
    receipts=[b for b in history if b['close_time']==clock]
    if len(receipts)!=1:raise ValueError('confirmation_receipt_missing')
    reference=D(alternative['reference']);stop=D(baseline['stop']);target=D(baseline['target'])
    if D(str(receipts[0]['close']))!=reference:raise ValueError('confirmation_price_mismatch')
    before=touch(history,event['entry']['symbol'],pair['side'],initial['close_time'],
        initial['received_at_ms'],stop,target,clock)
    result=dict(event_id=pair['event_id'],side=pair['side'],type=pair['resume_type'],
        prior_original_plan=before,delay_minutes=pair['delay_minutes'])
    if before['state']!='NO_TOUCH':return dict(result,status='ORIGINAL_PLAN_NOT_SURVIVING_OR_UNKNOWN')
    risk=sign*(reference-stop);reward=sign*(target-reference)
    if risk<=0 or reward<=0:return dict(result,status='ORIGINAL_GEOMETRY_NOT_BRACKETING')
    paths=[]
    for minutes in (15,60,120):
        end=clock+minutes*60_000;visible=receipts[0]['received_at_ms']
        original=touch(history,event['entry']['symbol'],pair['side'],clock,visible,stop,target,end)
        correction=touch(history,event['entry']['symbol'],pair['side'],clock,visible,
            D(alternative['stop']),D(alternative['target']),end)
        paths.append(dict(minutes=minutes,fixed_original=original,correction_geometry=correction))
    return dict(result,status='SURVIVING_MATCHED_CLOCK',remaining_original_reward_risk=str(reward/risk),
        signed_entry_displacement_original_r=str(sign*(reference-D(baseline['reference']))/D(baseline['risk_price'])),
        paths=paths)


def analyze(cohort,archive,pairs):
    rows=[];unknown=[]
    # One row per acquired event, not three copies of the same acquisition.
    inputs=[r for r in pairs['rows'] if r['horizon_minutes']==120]
    if len({r['event_id'] for r in inputs})!=len(inputs):raise ValueError('duplicate_acquisition')
    for pair in inputs:
        try:
            e=cohort['events'][pair['event_id']]
            rows.append(measure(e,pair,archive['histories'][e['entry']['symbol']]))
        except (KeyError,ValueError,TypeError) as exc:unknown.append(dict(event_id=pair['event_id'],reason=str(exc)))
    groups=[]
    for minutes in (15,60,120):
        for kind in sorted({r['type'] for r in rows}):
            subset=[p for r in rows if r['type']==kind and r['status']=='SURVIVING_MATCHED_CLOCK'
                for p in r['paths'] if p['minutes']==minutes]
            transitions=Counter(p['fixed_original']['state']+' -> '+p['correction_geometry']['state'] for p in subset)
            groups.append(dict(minutes=minutes,type=kind,n=len(subset),transitions=dict(transitions)))
    return dict(rows=rows,unavailable=unknown,groups=groups,acquired_events=len(inputs),
        statuses=dict(Counter(r['status'] for r in rows)),
        pre_entry_original_states=dict(Counter(r['prior_original_plan']['state'] for r in rows)),
        exchange_requests=0,financial_writes=0,economic_validation=False,native_strategy_backtest=False)


def main():
    parser=argparse.ArgumentParser()
    for k in ('cohort','archive','pairs','contract','output'):parser.add_argument(k,type=Path)
    a=parser.parse_args()
    if a.output.exists():raise ValueError('new_output_required')
    data=[]
    for path in (a.cohort,a.archive,a.pairs,a.contract):
        if path.stat().st_size>96*1024**2:raise ValueError('source_bound')
        data.append(path.read_bytes())
    cohort,archive,pairs=(json.loads(b) for b in data[:3]);sha=lambda b:hashlib.sha256(b).hexdigest()
    if pairs['source_sha256'][:2]!=[sha(data[0]),sha(data[1])] or pairs['unavailable']:
        raise ValueError('verified_pair_sources_required')
    result=analyze(cohort,archive,pairs);result['source_sha256']=[sha(b) for b in data]
    result['implementation_sha256']=sha(Path(__file__).read_bytes())
    a.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','groups')}))


if __name__=='__main__':main()
