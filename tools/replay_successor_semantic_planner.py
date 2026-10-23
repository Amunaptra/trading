"""Same original contexts/selected barriers; compare staged planner without orders."""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
from research_lab.cpc_successor_v1.entry_window_v2 import build_entry_window
from tools.test_successor_semantic_planner import staged_builder,CANDIDATE_POLICY

FIELDS=('status','route','frozen_breakout_level','signal_reference','stop_price','risk_distance',
    'target_price','entry_extension_r','remaining_target_space_r','signal_close_time','first_breakout_close_time')


def same(a,b):
    return all(math.isclose(a.get(k),b.get(k),rel_tol=1e-10) if isinstance(a.get(k),float)
        and isinstance(b.get(k),(int,float)) else a.get(k)==b.get(k) for k in FIELDS)


def analyze(source,contexts,policy):
    by_id={r['candidate']:r for r in contexts['rows']}
    rows=[];unknown=[]
    for row in source['rows']:
        try:
            p=row['pattern'];ctx=by_id[row['candidate']]
            if not ctx.get('context_present') or ctx.get('conflicting_context') or not ctx.get('pattern_regime_matches'):
                raise ValueError('original_context_unverified')
            if any(t<=p['signal_close_time'] for t in row['conflicting_close_times']):
                raise ValueError('causal_price_conflict')
            structure=ctx['context']['structures'][row['side']]
            if ctx['context']['receipt_cutoff_ms']>p['as_of_ms']:raise ValueError('late_context')
            # Original chosen barrier only, not regenerated inventory/global replay.
            barrier=p.get('barrier_evidence')
            args=dict(structure=structure,closed_5m_bars=row['causal_pre_bars'],
                barriers=[barrier] if barrier else [],policy=policy,as_of_ms=p['as_of_ms'])
            before=build_entry_window(**args);after=staged_builder()(**{**args,'policy':CANDIDATE_POLICY})
            if not same(before,p):raise ValueError('baseline_geometry_replay_mismatch')
            rows.append(dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],
                outcome=row['outcome'],historical_net=row['net'],original_route=p['route'],
                original_version=before['version'],candidate_version=after['version'],
                before={k:before.get(k) for k in FIELDS},after={k:after.get(k) for k in FIELDS},
                phase=after['setup_lifecycle']['phase'],pattern_wait_reason=after.get('pattern_wait_reason'),
                first_break_geometry_unchanged=same(before,after) if p['route']=='CLOSED_5M_BREAKOUT' else None,
                execution_authority=after['execution_authority'],eligible_for_execution=after['eligible_for_execution']))
        except (ValueError,KeyError,TypeError,IndexError) as exc:
            unknown.append(dict(candidate=row.get('candidate'),reason=str(exc)))
    retests=[r for r in rows if r['original_route']=='CLOSED_5M_RETEST_RECLAIM']
    waits=[r for r in retests if r['after']['status']=='WAIT_RETEST']
    return dict(rows=rows,unavailable=unknown,comparable=len(rows),
        first_break_count=sum(r['first_break_geometry_unchanged'] is not None for r in rows),
        first_break_geometry_mismatches=sum(r['first_break_geometry_unchanged'] is False for r in rows),
        retest_statuses=dict(Counter(r['after']['status'] for r in retests)),
        deferred_historical_outcomes=dict(Counter(r['outcome'] for r in waits)),
        deferred_historical_net=str(sum((Decimal(r['historical_net']) for r in waits),Decimal(0))),
        interpretation='SEMANTIC_PLAN_REPLAY_NOT_TRADING_BACKTEST_OR_COUNTERFACTUAL_NET',
        barrier_scope='ORIGINAL_CHOSEN_BARRIER_NOT_FULL_RECONSTRUCTED_INVENTORY',
        exchange_requests=0,financial_writes=0,economic_validation=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('source','contexts','policy','output'):parser.add_argument(name,type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_artifact_required')
    data={};hashes={}
    for name in ('source','contexts','policy'):
        raw=getattr(args,name).read_bytes()
        if len(raw)>32*1024**2:raise ValueError('cold_input_bound')
        data[name]=json.loads(raw);hashes[name]=hashlib.sha256(raw).hexdigest()
    proof=analyze(**data);proof['source_hashes']=hashes
    proof['candidate_source_sha256']=hashlib.sha256((Path(__file__).resolve().parents[1]/'tmp/successor_semantic_contract/entry_window_v2.py').read_bytes()).hexdigest()
    proof['candidate_policy_sha256']=hashlib.sha256(json.dumps(CANDIDATE_POLICY,sort_keys=True).encode()).hexdigest()
    args.output.write_text(json.dumps(proof,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({k:v for k,v in proof.items() if k!='rows'}))

if __name__=='__main__':main()
