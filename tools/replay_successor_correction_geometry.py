"""Cold selected-candidate geometry projection, not hypothetical fills or returns."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from tools.test_successor_geometry_owner_chain import owner,planner,POLICY_PATH


def analyze(source):
    policy=json.loads(POLICY_PATH.read_text())
    rows=[];unknown=[]
    for r in source['rows']:
        try:
            p=r['pattern'];decision=p['decision_time'];at=p['signal_close_time']
            if any(t<=at for t in r['conflicting_close_times']):raise ValueError('causal_price_conflict')
            pre=sorted([owner.Bar.parse(b) for b in r['causal_pre_bars'] if b['close_time']<=at],key=lambda b:b.close_time)
            if any(b.close_time-a.close_time!=owner.FIVE for a,b in zip(pre,pre[1:])):
                raise ValueError('causal_price_gap_or_duplicate')
            seed=[b for b in pre if b.close_time<=decision][-12:]
            if len(seed)!=12 or seed[-1].close_time!=decision:raise ValueError('seed_missing')
            state=owner.create_owner(r['symbol'],r['side'],[vars(b) for b in seed],context_close=decision,as_of_ms=decision)
            recovered=state
            for b in pre:
                if decision<b.close_time<=at:
                    state=owner.consume_bar(state,vars(b),as_of_ms=b.close_time)
                    recovered=owner.consume_bar(recovered,vars(b),as_of_ms=b.close_time)
                    recovered=owner.restore_checkpoint(owner.checkpoint(recovered),as_of_ms=b.close_time)
            if state!=recovered:raise ValueError('restart_geometry_diverged')
            if state.state.last_bar.close_time!=at:raise ValueError('signal_missing')
            first=state.state.phase=='FIRST_RANGE_CROSS_NOT_QUALIFIED_SETUP'
            retest=state.state.phase=='CLOSED_RETEST_RESUME'
            sign=1 if r['side']=='long' else -1
            recent=state.recent[-3:]
            recent_stop=min(b.low for b in recent) if sign>0 else max(b.high for b in recent)
            if abs(recent_stop-float(p['stop_price']))>abs(recent_stop)*1e-12:
                raise ValueError('original_stop_not_reproduced')
            projected=None
            if first or retest:
                stop=state.state.completed_correction_extreme if retest else recent_stop
                projected=planner.observe_geometry({},vars(state.state.last_bar),[vars(b) for b in recent],
                    state.state.upper if sign>0 else state.state.lower,
                    [p['barrier_evidence']] if p.get('barrier_evidence') else [],decision,policy,sign,owned_stop=stop)
            rows.append(dict(candidate=r['candidate'],symbol=r['symbol'],side=r['side'],historical_outcome=r['outcome'],
                original_route=p['route'],phase=state.state.phase,original_stop=p['stop_price'],original_target=p['target_price'],
                projected_stop=projected.get('stop_price') if projected else None,
                projected_target=projected.get('target_price') if projected else None,
                projected_status=projected.get('status') if projected else 'NO_CURRENT_SEMANTIC_ENTRY',
                stop_changed=abs(projected['stop_price']-float(p['stop_price']))>abs(float(p['stop_price']))*1e-12 if projected else None,
                restart_equivalent=True,completed_correction_extreme=state.state.completed_correction_extreme))
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(candidate=r['candidate'],reason=str(exc)))
    changed=[r for r in rows if r['stop_changed']]
    return dict(rows=rows,unavailable=unknown,comparables=len(rows),phases=dict(Counter(r['phase'] for r in rows)),
        changed_current_stop_count=len(changed),changed_historical_outcomes=dict(Counter(r['historical_outcome'] for r in changed)),
        same_current_stop_count=sum(r['stop_changed'] is False for r in rows),
        no_current_semantic_entry=sum(r['stop_changed'] is None for r in rows),
        scope='SELECTED_ORIGINAL_ENTRY_OWNER_GEOMETRY_REPLAY_NOT_QUALIFIED_DISCOVERY_OR_EXECUTION_BACKTEST',
        economic_validation=False,exchange_requests=0,financial_writes=0,threshold_search=False)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_output_required')
    raw=args.source.read_bytes()
    if len(raw)>32*1024**2:raise ValueError('cold_bound')
    report=analyze(json.loads(raw));report['source_sha256']=hashlib.sha256(raw).hexdigest()
    args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='rows'}))
