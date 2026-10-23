"""Frozen range lifecycle first resume paired price anatomy; no trade authority."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import importlib
import json
from pathlib import Path
import sys
import types
from tools.analyze_successor_unselected_geometry_path import measure as baseline_measure

FIVE=300_000


def load_stage(path):
    name='successor_resume_pair_pure_stage'
    package=types.ModuleType(name);package.__path__=[str(path)]
    sys.modules[name]=package
    return importlib.import_module(name+'.setup_lifecycle_v3'),importlib.import_module(name+'.formation_cohort_v3')


def find_resume(event,history,lifecycle):
    entry=event['entry'];a=entry['entry_owner']['state']['active'];raw=entry['signal_receipt']
    bar=lifecycle.Bar.parse(raw);side=a['side'];sign=1 if side=='long' else -1
    if side not in ('long','short') or a['first_cross']!=bar.close_time or not a['formed_at']<bar.close_time:
        raise ValueError('entry_owner_identity_invalid')
    upper,lower=a['upper']['price'],a['lower']['price']
    if not upper>lower>0 or sign*(bar.close-(upper if sign>0 else lower))<=0:
        raise ValueError('entry_range_cross_invalid')
    state=lifecycle.SetupState(a['setup_id'],entry['symbol'],side,upper,lower,a['formed_at'],bar,
        phase='FIRST_RANGE_CROSS_NOT_QUALIFIED_SETUP',first_cross=bar.close_time,
        peak=bar.high if sign>0 else bar.low)
    index={b['close_time']:b for b in history}
    if len(index)!=len(history):raise ValueError('duplicate_receipt')
    for i in range(1,25):
        clock=bar.close_time+i*FIVE
        if clock not in index:return dict(state='SOURCE_RIGHT_CENSORED',observed_bars=i-1)
        r=index[clock]
        if (r['symbol']!=entry['symbol'] or r['market_environment']!='binance_usdm_public' or
            r['timeframe']!='5m' or r['closed'] is not True or not clock<r['received_at_ms']<clock+FIVE):
            raise ValueError('forward_receipt_visibility_invalid')
        state=lifecycle.advance(state,r,as_of_ms=r['received_at_ms'])
        if state.failed_at is not None:return dict(state='CLOSED_FAILURE_BEFORE_RESUME',at=clock,observed_bars=i)
        if state.phase in ('CLOSED_RETEST_RESUME','CLOSED_MOMENTUM_RESUME_NO_LEVEL_RETEST'):
            return dict(state=state.phase,at=clock,delay_minutes=i*5,receipt=r,
                correction_started=state.completed_correction_started,
                correction_stop=str(state.completed_correction_extreme),setup_id=state.setup_id,
                seed_upper=upper,seed_lower=lower)
    return dict(state='NO_RESUME_WITHIN_120M',observed_bars=24)


def resume_touch(event,resume,history,minutes):
    r=resume['receipt'];side=event['entry']['entry_owner']['state']['active']['side'];sign=D(1 if side=='long' else -1)
    reference=D(str(r['close']));stop=D(resume['correction_stop']);risk=sign*(reference-stop)
    if risk<=0 or not risk.is_finite():raise ValueError('resume_risk_invalid')
    target=reference+sign*2*risk;at=r['close_time'];index={b['close_time']:b for b in history}
    result=dict(state='NO_TOUCH',reference=str(reference),stop=str(stop),target=str(target),risk_price=str(risk))
    for clock in range(at+FIVE,at+minutes*60_000+1,FIVE):
        if clock not in index:return dict(result,state='RIGHT_CENSORED')
        b=index[clock];hi,lo=D(str(b['high'])),D(str(b['low']))
        if b['symbol']!=event['entry']['symbol'] or b['market_environment']!='binance_usdm_public':raise ValueError('foreign_forward_price')
        # Validate all OHLC clocks/geometry using the shared receipt parser in CLI/replay.
        op,cl=D(str(b['open'])),D(str(b['close']))
        if (b['open_time']!=clock-FIVE+1 or b.get('closed') is not True or b.get('timeframe')!='5m' or
            not all(v.is_finite() and v>0 for v in (op,hi,lo,cl)) or lo>min(op,cl) or hi<max(op,cl)):
            raise ValueError('forward_ohlc_invalid')
        sl=lo<=stop if sign>0 else hi>=stop;tp=hi>=target if sign>0 else lo<=target
        if sl or tp:return dict(result,state='PRE_VISIBLE_BAR_AMBIGUOUS' if b['open_time']<r['received_at_ms'] else
            'SAME_BAR_BOTH_AMBIGUOUS' if sl and tp else 'STOP_FIRST' if sl else 'TARGET_FIRST',touch_close=clock)
    return result


def analyze(cohort,archive,lifecycle):
    acquisitions=[];rows=[];unknown=[]
    for event in cohort['events'].values():
        try:
            history=archive['histories'][event['entry']['symbol']];resume=find_resume(event,history,lifecycle)
            acquisition=dict(event_id=event['event_id'],symbol=event['entry']['symbol'],
                side=event['entry']['entry_owner']['state']['active']['side'],**{k:v for k,v in resume.items() if k!='receipt'})
            if resume['state'].startswith('CLOSED_') and resume['state']!='CLOSED_FAILURE_BEFORE_RESUME':
                pairs=[]
                for m in (15,60,120):
                    baseline=baseline_measure(event,history,m);later=resume_touch(event,resume,history,m)
                    pairs.append(dict(event_id=event['event_id'],side=acquisition['side'],resume_type=resume['state'],
                        horizon_minutes=m,delay_minutes=resume['delay_minutes'],baseline=baseline,resume=later,
                        risk_distance_ratio=str(D(later['risk_price'])/D(baseline['risk_price']))))
                rows.extend(pairs)
            acquisitions.append(acquisition)
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(event_id=event.get('event_id'),reason=str(exc)))
    groups=[]
    for m in (15,60,120):
        for kind in ('CLOSED_RETEST_RESUME','CLOSED_MOMENTUM_RESUME_NO_LEVEL_RETEST'):
            for side in ('all','long','short'):
                selected=[r for r in rows if r['horizon_minutes']==m and r['resume_type']==kind and (side=='all' or r['side']==side)]
                if selected:groups.append(dict(minutes=m,type=kind,side=side,n=len(selected),
                    baseline=dict(Counter(r['baseline']['state'] for r in selected)),resume=dict(Counter(r['resume']['state'] for r in selected))))
    return dict(acquisitions=acquisitions,rows=rows,unavailable=unknown,groups=groups,entry_events=len(cohort['events']),
        acquisition_counts=dict(Counter(r['state'] for r in acquisitions)),exchange_requests=0,financial_writes=0,
        economic_validation=False,native_strategy_backtest=False,threshold_search=False,
        role='UNSELECTED_CLOSED_CORRECTION_RESUME_PRICE_DIAGNOSTIC_NOT_FILLS_OR_PROFITABLE_GATE')


def main():
    p=argparse.ArgumentParser()
    for k in ('cohort','archive','proof','contract','output'):p.add_argument(k,type=Path)
    p.add_argument('--stage-root',type=Path,default=Path(__file__).resolve().parents[1]/'tmp/successor_setup_geometry');a=p.parse_args()
    if a.output.exists():raise ValueError('new_output_required')
    raw=[]
    for path in (a.cohort,a.archive,a.proof,a.contract):
        if path.stat().st_size>96*1024**2:raise ValueError('cold_bound')
        raw.append(path.read_bytes())
    cohort,archive,proof=(json.loads(b) for b in raw[:3]);sha=lambda b:hashlib.sha256(b).hexdigest()
    if not proof['archive_reconstruction_verified'] or proof['cohort_file_sha256']!=sha(raw[0]) or proof['archive_file_sha256']!=sha(raw[1]):
        raise ValueError('source_proof_mismatch')
    if archive['unavailable'] or archive['contracts']!=cohort['contracts']:raise ValueError('archive_contract')
    lifecycle,module=load_stage(a.stage_root);module.validate(cohort)
    result=analyze(cohort,archive,lifecycle);result['source_sha256']=[sha(b) for b in raw]
    result['lifecycle_sha256']=sha(Path(lifecycle.__file__).read_bytes())
    a.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','acquisitions')}))


if __name__=='__main__':main()
