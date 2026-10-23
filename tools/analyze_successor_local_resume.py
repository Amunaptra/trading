"""Predeclared local correction confirmation; cold price anatomy only."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_resume_pairs import load_stage,resume_touch,FIVE
from tools.analyze_successor_unselected_geometry_path import measure as baseline_measure

KINDS=('LOCAL_LEVEL_CONTACT_RESUME','LOCAL_NO_LEVEL_CONTACT_RESUME')


def find_local_resume(event,history,lifecycle):
    entry=event['entry'];active=entry['entry_owner']['state']['active']
    first=lifecycle.Bar.parse(entry['signal_receipt']);side=active['side']
    if side not in ('long','short'):raise ValueError('side_invalid')
    sign=1 if side=='long' else -1
    upper,lower=active['upper']['price'],active['lower']['price']
    level=upper if sign>0 else lower
    if (active['first_cross']!=first.close_time or not active['formed_at']<first.close_time or
        not upper>lower>0 or sign*(first.close-level)<=0):raise ValueError('entry_owner_invalid')
    index={b['close_time']:b for b in history}
    if len(index)!=len(history):raise ValueError('duplicate_receipt')
    previous=first;correction=None;extreme=None;touched=False
    for i in range(1,25):
        clock=first.close_time+i*FIVE
        if clock not in index:return dict(state='SOURCE_RIGHT_CENSORED',observed_bars=i-1)
        raw=index[clock];bar=lifecycle.Bar.parse(raw)
        if (raw['symbol']!=entry['symbol'] or raw['market_environment']!='binance_usdm_public' or
            raw['timeframe']!='5m' or raw['closed'] is not True or
            type(raw['received_at_ms']) is not int or not clock<raw['received_at_ms']<clock+FIVE):
            raise ValueError('forward_receipt_visibility_invalid')
        if sign*(bar.close-level)<=0:
            return dict(state='CLOSED_FAILURE_BEFORE_RESUME',at=clock,observed_bars=i)
        adverse=bar.low if sign>0 else bar.high
        # A correction must have been observed on an earlier closed candle.
        had_correction=correction is not None
        if not had_correction and sign*(bar.close-previous.close)<0:
            correction=clock;extreme=adverse
        if correction is not None:
            extreme=min(extreme,adverse) if sign>0 else max(extreme,adverse)
            touched=touched or (bar.low<=level if sign>0 else bar.high>=level)
            trigger=previous.high if sign>0 else previous.low
            if had_correction and sign*(bar.close-trigger)>0 and sign*(bar.close-bar.open)>0:
                return dict(state=KINDS[0] if touched else KINDS[1],at=clock,
                    delay_minutes=i*5,receipt=raw,correction_started=correction,
                    correction_stop=str(extreme),confirmation_level=trigger,
                    confirmation_level_clock=previous.close_time,setup_id=active['setup_id'],
                    seed_upper=upper,seed_lower=lower)
        previous=bar
    return dict(state='NO_RESUME_WITHIN_120M',observed_bars=24)


def analyze(cohort,archive,lifecycle):
    acquisitions=[];rows=[];unknown=[]
    for event in cohort['events'].values():
        try:
            history=archive['histories'][event['entry']['symbol']]
            resume=find_local_resume(event,history,lifecycle)
            acquisition=dict(event_id=event['event_id'],symbol=event['entry']['symbol'],
                side=event['entry']['entry_owner']['state']['active']['side'],
                **{k:v for k,v in resume.items() if k!='receipt'})
            if resume['state'] in KINDS:
                pairs=[]
                for minutes in (15,60,120):
                    baseline=baseline_measure(event,history,minutes)
                    alternative=resume_touch(event,resume,history,minutes)
                    pairs.append(dict(event_id=event['event_id'],side=acquisition['side'],
                        resume_type=resume['state'],horizon_minutes=minutes,
                        delay_minutes=resume['delay_minutes'],baseline=baseline,resume=alternative,
                        risk_distance_ratio=str(D(alternative['risk_price'])/D(baseline['risk_price']))))
                rows.extend(pairs)
            acquisitions.append(acquisition)
        except (ValueError,KeyError,TypeError) as exc:
            unknown.append(dict(event_id=event.get('event_id'),reason=str(exc)))
    groups=[]
    for minutes in (15,60,120):
        for kind in KINDS:
            for side in ('all','long','short'):
                subset=[r for r in rows if r['horizon_minutes']==minutes and r['resume_type']==kind
                    and (side=='all' or r['side']==side)]
                if subset:groups.append(dict(minutes=minutes,type=kind,side=side,n=len(subset),
                    baseline=dict(Counter(r['baseline']['state'] for r in subset)),
                    resume=dict(Counter(r['resume']['state'] for r in subset))))
    return dict(acquisitions=acquisitions,rows=rows,unavailable=unknown,groups=groups,
        entry_events=len(cohort['events']),acquisition_counts=dict(Counter(r['state'] for r in acquisitions)),
        exchange_requests=0,financial_writes=0,economic_validation=False,native_strategy_backtest=False,
        threshold_search=False,role='LOCAL_CORRECTION_CONFIRMATION_DIAGNOSTIC_NOT_LIVE_GATE')


def main():
    parser=argparse.ArgumentParser()
    for key in ('cohort','archive','proof','contract','output'):parser.add_argument(key,type=Path)
    parser.add_argument('--stage-root',type=Path,default=Path(__file__).resolve().parents[1]/'tmp/successor_setup_geometry')
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_output_required')
    data=[]
    for path in (args.cohort,args.archive,args.proof,args.contract):
        if path.stat().st_size>96*1024**2:raise ValueError('cold_bound')
        data.append(path.read_bytes())
    cohort,archive,proof=(json.loads(b) for b in data[:3]);sha=lambda b:hashlib.sha256(b).hexdigest()
    if (not proof['archive_reconstruction_verified'] or proof['cohort_file_sha256']!=sha(data[0]) or
        proof['archive_file_sha256']!=sha(data[1])):raise ValueError('source_proof_mismatch')
    if archive['unavailable'] or archive['contracts']!=cohort['contracts']:raise ValueError('archive_contract')
    lifecycle,module=load_stage(args.stage_root);module.validate(cohort)
    result=analyze(cohort,archive,lifecycle);result['source_sha256']=[sha(b) for b in data]
    result['lifecycle_sha256']=sha(Path(lifecycle.__file__).read_bytes())
    result['implementation_sha256']=sha(Path(__file__).read_bytes())
    args.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','acquisitions')}))


if __name__=='__main__':main()
