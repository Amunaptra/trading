"""Observed closed-cohort exposure and cash chronology, no sizing counterfactual."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

PIN = 'c7eabd5b50ffce495e73a909827ca35e4d47ad87bd7983e0e242843c9db78654'

def clock(value):
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('timezone_required')
    delta = parsed.astimezone(timezone.utc) - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days*86400 + delta.seconds)*1_000_000 + delta.microseconds

def summarize(rows):
    return dict(n=len(rows), outcomes=dict(Counter(r['outcome'] for r in rows)),
        net=str(sum((D(r['net']) for r in rows), D(0))),
        initial_risk=str(sum((D(r['initial_risk']) for r in rows), D(0))),
        gross=str(sum((D(r['gross']) for r in rows), D(0))),
        commissions=str(sum((D(r['commission']) for r in rows), D(0))))

def analyze(rows):
    ids = [r['candidate'] for r in rows]
    if len(set(ids)) != len(ids):
        raise ValueError('duplicate_candidate')
    spans = {}
    for r in rows:
        start, end = clock(r['opened_at']), clock(r['closed_at'])
        if start >= end or r['side'] not in ('long', 'short'):
            raise ValueError('invalid_interval_or_side')
        if D(r['initial_risk']) <= 0 or D(r['actual_entry_notional']) <= 0:
            raise ValueError('invalid_risk_or_notional')
        if abs(D(r['net']) - D(r['gross']) + D(r['commission']) - D(r['other_net_adjustment'])) > D('1e-20'):
            raise ValueError('net_identity')
        spans[r['candidate']] = (start, end)
    entry_evidence = []
    for r in sorted(rows, key=lambda r: (spans[r['candidate']][0], r['candidate'])):
        at, end = spans[r['candidate']]
        # Includes simultaneous entries together; closed-at-start is not open.
        active = [x for x in rows if spans[x['candidate']][0] <= at < spans[x['candidate']][1]]
        peers = [x for x in active if x['candidate'] != r['candidate']]
        overlapping = [x for x in rows if x['candidate'] != r['candidate']
            and spans[x['candidate']][0] < end and at < spans[x['candidate']][1]]
        entry_evidence.append(dict(candidate=r['candidate'],symbol=r['symbol'],side=r['side'],
            at_us=at, observed_open_count=len(active), same_side_peer_count=sum(x['side']==r['side'] for x in peers),
            same_symbol_peer_count=sum(x['symbol']==r['symbol'] for x in peers),
            overlapping_peer_count=len(overlapping),
            observed_initial_stop_risk=str(sum((D(x['initial_risk']) for x in active),D(0))),
            observed_notional=str(sum((D(x['actual_entry_notional']) for x in active),D(0))),
            signed_observed_notional=str(sum((D(x['actual_entry_notional'])*(1 if x['side']=='long' else -1) for x in active),D(0))),
            active_candidates=sorted(x['candidate'] for x in active)))
    # Connected interval episodes, not statistical correlation or independent samples.
    episodes=[]; current=[]; ending=None
    for r in sorted(rows,key=lambda r:(spans[r['candidate']][0],r['candidate'])):
        start,end=spans[r['candidate']]
        if current and start >= ending:
            episodes.append(current); current=[]
        current.append(r); ending=max(ending,end) if len(current)>1 else end
    if current: episodes.append(current)
    episode_rows=[dict(episode=i, start_us=min(spans[x['candidate']][0] for x in group),
        end_us=max(spans[x['candidate']][1] for x in group), candidates=[x['candidate'] for x in group],
        **summarize(group)) for i,group in enumerate(episodes)]
    entry_map={r['candidate']:r for r in entry_evidence}
    groups=[]
    for side in ('all','long','short'):
        for key in ('isolated_entire_lifetime','overlaps_anywhere','alone_at_entry','has_same_side_peer_at_entry'):
            chosen=[r for r in rows if (side=='all' or r['side']==side) and {
                'isolated_entire_lifetime':entry_map[r['candidate']]['overlapping_peer_count']==0,
                'overlaps_anywhere':entry_map[r['candidate']]['overlapping_peer_count']>0,
                'alone_at_entry':entry_map[r['candidate']]['observed_open_count']==1,
                'has_same_side_peer_at_entry':entry_map[r['candidate']]['same_side_peer_count']>0}[key]]
            groups.append(dict(side=side,group=key,**summarize(chosen)))
    # Same-time cash closes aggregate before drawdown: no arbitrary tie ordering.
    events=defaultdict(list)
    for r in rows: events[spans[r['candidate']][1]].append(r)
    equity=peak=D(0); worst=D(0); cash_events=[]
    for at,group in sorted(events.items()):
        delta=sum((D(r['net']) for r in group),D(0)); equity+=delta; peak=max(peak,equity)
        dd=peak-equity; worst=max(worst,dd)
        cash_events.append(dict(at_us=at, candidates=sorted(r['candidate'] for r in group),
            net_delta=str(delta),cumulative_net=str(equity),realized_cash_drawdown=str(dd)))
    if equity != sum((D(r['net']) for r in rows),D(0)):
        raise ValueError('cash_chronology_identity')
    return dict(entries=entry_evidence, episodes=episode_rows, groups=groups,
        cash_events=cash_events, realized_cash_drawdown=str(worst), total=summarize(rows),
        peak_observed_open_count=max((r['observed_open_count'] for r in entry_evidence),default=0),
        peak_observed_initial_stop_risk=str(max((D(r['observed_initial_stop_risk']) for r in entry_evidence),default=D(0))),
        runtime_authority='NONE',financial_writes=0,exchange_requests=0,
        scope='FIXED_CLOSED204_ONLY_NOT_ALL_ACCOUNT_EXPOSURE',
        full_account_exposure_verified=False, mark_to_market_drawdown=False,
        overlap_implies_price_correlation=False, economic_validation=False)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();raw=args.input.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PIN:raise ValueError('input_pin')
    source=json.loads(raw)
    if len(source['rows'])!=204:raise ValueError('population')
    result=analyze(source['rows']);result.update(input_sha256=PIN,
        canonical_updated_at=source['canonical_updated_at'],
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with args.output.open('x',encoding='utf-8',newline='\n') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:result[k] for k in ('total','groups','realized_cash_drawdown',
        'peak_observed_open_count','peak_observed_initial_stop_risk')}))

if __name__=='__main__':main()
