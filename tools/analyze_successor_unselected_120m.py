"""Extend sealed formation events with one bounded committed PUBLIC path."""
import argparse, importlib, json, sys, types
from collections import defaultdict, Counter
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
from statistics import mean, median
from tools.read_successor_committed_window import scan
from tools.analyze_successor_historical_price_layer import sha

COHORT_SHA='efed0247bcc400d22993f1ded02c3d5d9b0414c3d5282a5d1287e8855ac286ac'
FIVE=300000


def validate_archived_history(b, recorded):
    if (b.get('receipt_origin')!='REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT'
            or b.get('schema_version')!='CPCSuccessorClosed5mReceiptV2'
            or b.get('runtime_authority')!='NONE' or b.get('execution_authority')!='NONE'):
        raise ValueError('archived_history_identity')
    if (b['open_time']%FIVE or b['close_time']!=b['open_time']+FIVE-1
            or not b['close_time']<b['received_at_ms']<=recorded):raise ValueError('archived_history_clock')
    vals={k:D(str(b[k])) for k in ('open','high','low','close')}
    if (any(not v.is_finite() or v<=0 for v in vals.values()) or vals['low']>min(vals['open'],vals['close'])
            or vals['high']<max(vals['open'],vals['close'])):raise ValueError('archived_history_price')


def category(features):
    if features is None:return 'UNKNOWN_ENTRY_FEATURES'
    c,v=features['formation_tr_over_prior'],features['signal_volume_over_formation']
    if c is None or v is None:return 'UNKNOWN_TR_OR_VOLUME'
    if c==1 or v==1:return 'EQUALITY_NOT_GROUPED_AS_EXPANSION_OR_COMPRESSION'
    return ('COMPRESSED' if c<1 else 'NOT_COMPRESSED')+'_'+('VOLUME_EXPANDED' if v>1 else 'VOLUME_NOT_EXPANDED')


def path(event, prices, conflicts):
    entry=event['entry'];signal=entry['signal_receipt'];s=entry['symbol'];at=signal['close_time']
    active=entry['entry_owner']['state']['active'];side=active['side']
    sign=D(1 if side=='long' else -1)
    if side not in ('long','short'):raise ValueError('side')
    upper,lower=D(str(active['upper']['price'])),D(str(active['lower']['price']))
    width=upper-lower;reference=D(str(signal['close']));level=upper if sign>0 else lower
    if width<=0 or sign*(reference-level)<=0:raise ValueError('entry_geometry')
    clocks=[at+i*FIVE for i in range(1,25)]
    missing=[t for t in clocks if (s,t) not in prices];bad=[t for t in clocks if (s,t) in conflicts]
    common=dict(event_id=event['event_id'],symbol=s,side=side,entry_sha256=event['entry_sha256'],
                hypothesis=category(entry['features']),signal_close_time=at,horizon_end=clocks[-1],
                missing_close_times=missing,conflicting_close_times=bad,
                archived_history_close_times=[t for t in clocks if (s,t) in prices and
                    prices[(s,t)].get('followup_observation_basis')=='ARCHIVED_REST_HISTORY'])
    if missing or bad:return dict(common,quality='UNAVAILABLE',facts=None)
    bars=[prices[(s,t)] for t in clocks]
    signed=[sign*(D(str(b['close']))-reference) for b in bars]
    mfe=max(D(0),*(sign*(D(str(b['high' if sign>0 else 'low']))-reference) for b in bars))
    mae=max(D(0),*(-sign*(D(str(b['low' if sign>0 else 'high']))-reference) for b in bars))
    inside=next((b['close_time'] for b in bars if sign*(D(str(b['close']))-level)<=0),None)
    return dict(common,quality='COMPLETE_24_CLOSED_BARS',facts=dict(
        signed_terminal_fraction=str(signed[-1]/reference),signed_terminal_width=str(signed[-1]/width),
        mfe_width=str(mfe/width),mae_width=str(mae/width),first_closed_return_inside=inside))


def summarize(rows):
    result=[]
    for side in ('all','long','short'):
        for label in sorted({r['hypothesis'] for r in rows}):
            allrows=[r for r in rows if r['hypothesis']==label and (side=='all' or r['side']==side)]
            chosen=[r for r in allrows if r['facts'] is not None]
            result.append(dict(side=side,hypothesis=label,denominator=len(allrows),complete=len(chosen),
                quality=dict(Counter(r['quality'] for r in allrows)),
                favorable_directional_close=sum(D(r['facts']['signed_terminal_fraction'])>0 for r in chosen),
                closed_return_inside=sum(r['facts']['first_closed_return_inside'] is not None for r in chosen),
                mean_signed_terminal_fraction=str(mean(D(r['facts']['signed_terminal_fraction']) for r in chosen)) if chosen else None,
                mean_signed_terminal_width=str(mean(D(r['facts']['signed_terminal_width']) for r in chosen)) if chosen else None,
                median_mfe_width=str(median(D(r['facts']['mfe_width']) for r in chosen)) if chosen else None,
                median_mae_width=str(median(D(r['facts']['mae_width']) for r in chosen)) if chosen else None))
    return result


def main():
    p=argparse.ArgumentParser()
    for key in ('root','cohort','implementation-root','contract','output'):p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--archived-history',action='store_true')
    p.add_argument('--captured-source',type=Path)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    if sha(a.cohort)!=COHORT_SHA or a.cohort.stat().st_size>32*1024**2:raise ValueError('pinned_cohort')
    cohort=json.loads(a.cohort.read_bytes())
    package=types.ModuleType('frozen_formation_followup');package.__path__=[str(a.implementation_root)]
    sys.modules[package.__name__]=package
    mod=importlib.import_module(package.__name__+'.formation_cohort_v3');mod.validate(cohort)
    if len(cohort['events'])!=2280 or len(cohort['owners'])!=522:raise ValueError('full_population')
    wanted=set();symbols=set();signals={}
    for event in cohort['events'].values():
        entry=event['entry'];s=entry['symbol'];at=entry['signal_receipt']['close_time'];symbols.add(s)
        signals[(s,at)]=entry['signal_receipt']
        wanted.update((s,at+i*FIVE) for i in range(1,25))
    prices={};conflicts=set();counts=Counter()
    def visit(event):
        kind=event.get('kind')
        receipts=([event['receipt']] if kind=='LIVE_CLOSED_RECEIPT' else
                  event.get('receipts',[]) if a.archived_history and kind=='REST_HISTORY_OBSERVATION' else [])
        for b in receipts:admit(event,b,kind)
    def admit(event,b,kind):
        key=(b['symbol'],b['close_time']);live=kind=='LIVE_CLOSED_RECEIPT'
        if key not in wanted and (not live or key not in signals):return
        for field,eventkey in (('membership','membership_sha256'),('feed','policy_sha256'),('entry','entry_policy_sha256')):
            if event[eventkey]!=cohort['contracts'][field]:raise ValueError('source_contract_drift')
        if ((live and b.get('receipt_origin')!='LIVE_WS_CLOSED_EVENT') or b.get('market_environment')!='binance_usdm_public'
                or b.get('timeframe')!='5m' or b.get('closed') is not True):raise ValueError('source_origin')
        if b['received_at_ms']>event['recorded_at_ms']:raise ValueError('receipt_clock')
        if live:mod.visible_public_bars([b],symbol=b['symbol'],as_of_ms=b['received_at_ms'],max_close_delay_ms=15000)
        else:validate_archived_history(b,event['recorded_at_ms'])
        if live and key in signals and any(D(str(b[k]))!=D(str(signals[key][k])) for k in ('open','high','low','close')):
            raise ValueError('sealed_signal_price_conflict')
        if key not in wanted:return
        old=prices.get(key)
        if old and any(D(str(old[k]))!=D(str(b[k])) for k in ('open','high','low','close')):conflicts.add(key)
        selected=dict(b,followup_observation_basis='LIVE_WS' if live else 'ARCHIVED_REST_HISTORY')
        if old is None or b['received_at_ms']<old['received_at_ms']:prices[key]=selected
        counts['matched_receipts']+=1
        if len(prices)>100000:raise ValueError('retained_price_bound')
    start=min(t for _,t in wanted)
    captured=None
    if a.captured_source:
        prior=json.loads(a.captured_source.read_bytes())
        if prior['cohort_sha256']!=COHORT_SHA:raise ValueError('captured_source_cohort')
        captured=prior['proof']['captured_head']
    proof=scan(a.root/'data_lake/cpc_successor/entry_v2_coverage',datetime.fromtimestamp(start/1000,timezone.utc).date().isoformat(),visit,captured=captured)
    rows=[path(e,prices,conflicts) for e in cohort['events'].values()]
    result=dict(rows=rows,groups=summarize(rows),proof=proof,entry_events=2280,cohort_sha256=COHORT_SHA,
        preserved_entry_seals=2280,contract_sha256=sha(a.contract),implementation_sha256=sha(Path(__file__)),
        formation_implementations=mod.implementations(),retained_price_count=len(prices),counts=dict(counts),
        archived_history_used=a.archived_history,
        followup_basis_counts=dict(Counter(b['followup_observation_basis'] for b in prices.values())),
        horizon='EXACT_24_CLOSED_PUBLIC_5M_BARS',threshold_search=False,economic_validation=False,
        runtime_authority='NONE',execution_authority='NONE',exchange_requests=0,financial_writes=0)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(sha256=sha(a.output),entry_events=2280,quality=dict(Counter(r['quality'] for r in rows)),groups=result['groups'])))


if __name__=='__main__':main()
