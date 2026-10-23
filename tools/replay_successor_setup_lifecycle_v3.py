"""Compare event meanings on original frozen bases, not strategy PnL simulation."""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_entry_phase import measure,FIVE
from research_lab.cpc_successor_v1.setup_lifecycle_v3 import seed_range,advance,evidence


def replay(row):
    measure(row)  # original base price/time identity and signal geometry
    p=row['pattern'];end=p['signal_close_time'];decision=p['decision_time']
    if any(t<=end for t in row.get('conflicting_close_times',[])):
        raise ValueError('causal_price_conflict')
    seed=[b for b in row['causal_pre_bars'] if decision-11*FIVE<=b['close_time']<=decision]
    seed.sort(key=lambda b:b['close_time'])
    state=seed_range(row['symbol'],row['side'],seed,as_of_ms=p['as_of_ms'])
    post=sorted((b for b in row['causal_pre_bars'] if decision<b['close_time']<=end),key=lambda b:b['close_time'])
    for bar in post:state=advance(state,bar,as_of_ms=p['as_of_ms'])
    result=evidence(state)
    if state.last_bar.close_time!=end:raise ValueError('original_signal_bar_missing')
    result.update(candidate=row['candidate'],outcome=row['outcome'],net=row['net'],
        original_route=p['route'],original_source_evidence_id=p.get('source_evidence_id'),
        interpretation='SAME_ORIGINAL_RANGE_SEED_SEMANTIC_COMPARISON_NOT_NEW_STRATEGY',
        original_first_cross_matches=state.first_cross==p['first_breakout_close_time'])
    return result


def analyze(source):
    rows=[];unknown=[]
    for row in source['rows']:
        try:rows.append(replay(row))
        except (ValueError,KeyError,TypeError,IndexError) as exc:
            unknown.append(dict(candidate=row.get('candidate'),reason=str(exc)))
    groups=[]
    for key in sorted({(r['original_route'],r['phase']) for r in rows}):
        group=[r for r in rows if (r['original_route'],r['phase'])==key]
        groups.append(dict(original_route=key[0],phase=key[1],count=len(group),
            outcomes=dict(Counter(r['outcome'] for r in group)),
            net=str(sum((Decimal(r['net']) for r in group),Decimal(0)))))
    return dict(rows=rows,unavailable=unknown,groups=groups,
        first_cross_identity_mismatches=sum(not r['original_first_cross_matches'] for r in rows),
        exchange_requests=0,financial_writes=0,economic_validation=False,
        runtime_authority='NONE',execution_authority='NONE',threshold_search=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_cold_artifact_required')
    raw=args.source.read_bytes()
    if len(raw)>32*1024**2:raise ValueError('cold_input_bound')
    proof=analyze(json.loads(raw));proof.update(source=str(args.source),source_sha256=hashlib.sha256(raw).hexdigest())
    args.output.write_text(json.dumps(proof,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({k:v for k,v in proof.items() if k!='rows'}))

if __name__=='__main__':main()
