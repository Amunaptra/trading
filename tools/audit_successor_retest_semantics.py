"""Causal semantic audit, not a retest rejection rule or PnL backtest.

Native V2 permits a current same-bar level rejection; staged V3 requires a
separate closed retreat AND a later close beyond its prior favorable extreme.
Those are different contracts. Failing V3 does not establish a native V2 bug.
Closed OHLC cannot reconstruct the intrabar order of level contact and reversal.
"""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import importlib
import json
import math
from pathlib import Path
import sys
import types

# Audit loads ONLY pure owner/lifecycle sources, never the planner/V4 test graph.
_stage=Path(__file__).resolve().parents[1]/'tmp/successor_setup_geometry'
_name='successor_retest_semantics_stage'
_package=types.ModuleType(_name);_package.__path__=[str(_stage)]
sys.modules[_name]=_package
owner=importlib.import_module(_name+'.setup_owner_v3')


def measure(row):
    p=row['pattern'];decision=p['decision_time'];at=p['signal_close_time']
    if not Decimal(row['net']).is_finite():raise ValueError('historical_net_invalid')
    side=row['side'];sign=1 if side=='long' else -1
    if side not in ('long','short') or decision>at:raise ValueError('identity_clock')
    if any(t<=at for t in row['conflicting_close_times']):raise ValueError('causal_price_conflict')
    bars=sorted((owner.Bar.parse(b) for b in row['causal_pre_bars'] if b['close_time']<=at),key=lambda b:b.close_time)
    seed=[b for b in bars if b.close_time<=decision][-12:]
    post=[b for b in bars if decision<b.close_time<=at]
    used=seed+post
    if len(seed)!=12 or seed[-1].close_time!=decision or not post or post[-1].close_time!=at:
        raise ValueError('native_seed_or_signal_missing')
    if any(b.close_time-a.close_time!=owner.FIVE for a,b in zip(used,used[1:])):
        raise ValueError('native_used_price_gap_or_duplicate')
    level=max(b.high for b in seed) if sign>0 else min(b.low for b in seed)
    if not math.isclose(level,float(p['frozen_breakout_level']),rel_tol=1e-12):raise ValueError('native_level_mismatch')
    first=next((i for i,b in enumerate(post) if sign*(b.close-level)>0),None)
    if first is None or post[first].close_time!=p['first_breakout_close_time']:raise ValueError('native_first_cross_mismatch')
    if any(sign*(b.close-level)<=0 for b in post[first+1:]):raise ValueError('native_closed_invalidation_before_signal')
    current=post[-1]
    if not math.isclose(current.close,float(p['signal_reference']),rel_tol=1e-12):raise ValueError('signal_reference_mismatch')
    native_route='CLOSED_5M_BREAKOUT' if first==len(post)-1 else 'CLOSED_5M_RETEST_RECLAIM'
    touch=current.low<=level if sign>0 else current.high>=level
    directional=sign*(current.close-current.open)>0
    if native_route=='CLOSED_5M_RETEST_RECLAIM' and not (touch and directional):raise ValueError('native_retest_predicate_failed')
    if native_route!=p['route']:raise ValueError('native_route_mismatch')
    retreat_clocks=[b.close_time for a,b in zip(post[first:],post[first+1:-1]) if sign*(b.close-a.close)<0]
    # Describe observed earlier retreat, not prove intrabar V-shaped ordering.
    label=('NATIVE_FIRST_CLOSED_CROSS' if native_route=='CLOSED_5M_BREAKOUT' else
        'NATIVE_LEVEL_RECLAIM_WITH_PRIOR_CLOSED_RETREAT' if retreat_clocks else
        'NATIVE_SAME_BAR_LEVEL_REJECTION_NO_PRIOR_CLOSED_RETREAT')
    state=owner.create_owner(row['symbol'],side,[vars(b) for b in seed],context_close=decision,as_of_ms=decision)
    for b in post:state=owner.consume_bar(state,vars(b),as_of_ms=b.close_time)
    strict=state.state.phase
    return dict(candidate=row['candidate'],symbol=row['symbol'],side=side,historical_outcome=row['outcome'],
        historical_net=row['net'],original_route=p['route'],native_contract_predicates_match=True,
        description=label,prior_closed_retreat_clocks=retreat_clocks,strict_v3_phase=strict,
        strict_requires_peak_recross=True,strict_current_retest_resume=strict=='CLOSED_RETEST_RESUME',
        intrabar_touch_reversal_sequence='UNKNOWN_FROM_CLOSED_5M_OHLC',
        is_proven_invalid_entry=False,signal_close=at,
        price_evidence_role='ARCHIVED_OHLC_NOT_CONTEMPORANEOUS_RECEIPT_OR_AUTHENTICATED_FILL')


def analyze(source):
    rows=[];unknown=[]
    for row in source['rows']:
        try:rows.append(measure(row))
        except (ValueError,KeyError,TypeError,IndexError) as exc:unknown.append(dict(candidate=row.get('candidate'),reason=str(exc)))
    groups=[]
    for label in sorted({r['description'] for r in rows}):
        selected=[r for r in rows if r['description']==label]
        groups.append(dict(description=label,count=len(selected),outcomes=dict(Counter(r['historical_outcome'] for r in selected)),
            actual_historical_net=str(sum((Decimal(r['historical_net']) for r in selected),Decimal(0))),
            strict_current_retest_resume=sum(r['strict_current_retest_resume'] for r in selected)))
    violations={'native_level_mismatch','native_first_cross_mismatch','native_closed_invalidation_before_signal',
        'native_retest_predicate_failed','native_route_mismatch'}
    return dict(rows=rows,unavailable=unknown,comparables=len(rows),groups=groups,
        observed_native_contract_disagreements=sum(r['reason'] in violations for r in unknown),
        strict_v3_definition_not_economic_or_native_bug_proof=True,
        strategies_simulated=0,thresholds_searched=False,economic_validation=False,
        runtime_authority='NONE',execution_authority='NONE',exchange_requests=0,financial_writes=0)


def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);args=p.parse_args()
    if args.output.exists():raise ValueError('immutable_new_output_required')
    if args.source.stat().st_size>32*1024**2:raise ValueError('source_bound')
    raw=args.source.read_bytes();result=analyze(json.loads(raw))
    result.update(source_sha256=hashlib.sha256(raw).hexdigest(),
        native_contract_reference='ENTRY_WINDOW_V2_CONTRACT.md:current wick retest and closed directional reclaim',
        strict_owner_source_sha256=hashlib.sha256(Path(owner.__file__).read_bytes()).hexdigest(),
        strict_lifecycle_source_sha256=hashlib.sha256(Path(importlib.import_module(owner.__package__+'.setup_lifecycle_v3').__file__).read_bytes()).hexdigest())
    with args.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','unavailable')}))

if __name__=='__main__':main()
