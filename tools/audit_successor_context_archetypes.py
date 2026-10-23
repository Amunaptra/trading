"""Descriptive native strategy-context ownership; not a regime veto."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
import math
from pathlib import Path


def classify(side,regime):
    if side not in ('long','short'):raise ValueError('side_invalid')
    sign=1 if side=='long' else -1
    labels=[]
    for key in ('dmi14_1h','dmi14_4h'):
        value=regime[key]
        if isinstance(value,bool) or not math.isfinite(float(value)):raise ValueError('dmi_invalid')
        directional=sign*float(value)
        labels.append('ALIGNED' if directional>0 else 'OPPOSED' if directional<0 else 'NEUTRAL')
    return '/'.join(labels)


def analyze(source):
    rows=[];unknown=[]
    for original in source['rows']:
        try:
            p=original['pattern']
            if not p['decision_time']<p['signal_close_time']<=p['as_of_ms']:
                raise ValueError('native_context_clock_invalid')
            label=classify(original['side'],p['regime_context'])
            rows.append(dict(candidate=original['candidate'],symbol=original['symbol'],side=original['side'],
                actual_outcome=original['outcome'],actual_net=original['net'],context_archetype=label,
                native_route=p['route'],decision=p['decision_time'],signal=p['signal_close_time']))
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(candidate=original.get('candidate'),reason=str(exc)))
    groups=[]
    for label in sorted({r['context_archetype'] for r in rows}):
        for route in ('all','CLOSED_5M_BREAKOUT','CLOSED_5M_RETEST_RECLAIM'):
            selected=[r for r in rows if r['context_archetype']==label and (route=='all' or r['native_route']==route)]
            if selected:groups.append(dict(archetype=label,route=route,n=len(selected),
                actual_outcomes=dict(Counter(r['actual_outcome'] for r in selected)),
                actual_net_usdt=str(sum((D(r['actual_net']) for r in selected),D(0)))))
    return dict(rows=rows,unavailable=unknown,groups=groups,original_denominator=len(source['rows']),
        threshold_search=False,regime_gate_promoted=False,economic_validation=False,
        cash_risk_normalized=False,exchange_requests=0,financial_writes=0)


def main():
    p=argparse.ArgumentParser()
    for key in ('original','holdout','output'):p.add_argument(key,type=Path)
    a=p.parse_args()
    if a.output.exists():raise ValueError('new_output_required')
    data=[]
    for path in (a.original,a.holdout):
        if path.stat().st_size>32*1024**2:raise ValueError('source_bound')
        data.append(path.read_bytes())
    report=dict(cohorts=[analyze(json.loads(b)) for b in data],
        source_sha256=[hashlib.sha256(b).hexdigest() for b in data],
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        role='DESCRIPTIVE_PREOBSERVED_CONTEXT_PARTITION_NOT_PREREGISTERED_STRATEGY_TRIAL')
    a.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps([{k:v for k,v in c.items() if k!='rows'} for c in report['cohorts']]))


if __name__=='__main__':main()
