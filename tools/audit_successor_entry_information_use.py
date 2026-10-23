"""Native decision information-use falsification, not a profitable gate."""
import argparse
from copy import deepcopy
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from research_lab.cpc_successor_v1.entry_window_v2 import build_entry_window

FIELDS=('status','reason_codes','route','signal_close_time','first_breakout_close_time',
        'signal_reference','stop_price','target_price','frozen_breakout_level',
        'entry_extension_r','remaining_target_space_r')


def decision(structure,bars,barriers,policy,at):
    result=build_entry_window(structure=structure,closed_5m_bars=bars,barriers=barriers,policy=policy,as_of_ms=at)
    return {key:result.get(key) for key in FIELDS}


def measure(row,context,policy):
    p=row['pattern'];at=p['signal_close_time'];cutoff=p['as_of_ms']
    if row['candidate']!=context['candidate'] or row['symbol']!=context['symbol'] or row['side']!=context['side']:
        raise ValueError('context_owner_mismatch')
    if context.get('context_present') is not True or context.get('conflicting_context') is not False:
        raise ValueError('causal_context_unavailable')
    start=p['decision_time']-11*300_000
    if any(start<=t<=at for t in row['conflicting_close_times']):raise ValueError('used_price_conflict')
    bars=[b for b in row['causal_pre_bars'] if start<=b['close_time']<=at]
    if any(type(b.get('received_at_ms')) is not int or b['received_at_ms']>cutoff for b in bars):
        raise ValueError('post_entry_price_not_allowed')
    structure=deepcopy(context['context']['structures'][row['side']])
    if structure['decision_time']!=p['decision_time'] or structure['regime']!=p['regime_context']:
        raise ValueError('frozen_context_mismatch')
    barriers=[p['barrier_evidence']] if p['barrier_evidence'] else []
    baseline=decision(structure,bars,barriers,policy,cutoff)
    if baseline['status']!='ENTRY_WINDOW_OBSERVED':raise ValueError('original_window_not_reproduced')
    for field in ('route','signal_close_time','first_breakout_close_time'):
        if baseline[field]!=p[field]:raise ValueError('original_clock_route_mismatch')
    for field in ('signal_reference','stop_price','target_price','frozen_breakout_level'):
        if not math.isclose(float(baseline[field]),float(p[field]),rel_tol=1e-12):raise ValueError('original_geometry_mismatch')
    without=deepcopy(structure)
    for field in ('momentum','movement'):without.pop(field,None)
    a=decision(without,bars,barriers,policy,cutoff)
    zero_volume=[dict(b,volume=0,volume_quality='OK') for b in bars]
    b=decision(structure,zero_volume,barriers,policy,cutoff)
    return dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
        original_native_reproduced=True,without_momentum_movement_same_decision=a==baseline,
        zero_5m_volume_same_decision=b==baseline,baseline=baseline,
        omitted_fields=[field for field in ('momentum','movement') if field in structure],
        interpretation='FIELD_CONSUMPTION_FACT_NOT_PROVEN_CAUSE_OF_LOSS_OR_NEW_GATE')


def analyze(source,contexts,policy):
    index={r['candidate']:r for r in contexts['rows']}
    if len(index)!=len(contexts['rows']):raise ValueError('duplicate_context')
    rows=[];unknown=[]
    for row in source['rows']:
        try:rows.append(measure(row,index[row['candidate']],policy))
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(candidate=row.get('candidate'),reason=str(exc)))
    return dict(rows=rows,unavailable=unknown,comparables=len(rows),outcomes=dict(Counter(r['outcome'] for r in rows)),
        unchanged_without_momentum_movement=sum(r['without_momentum_movement_same_decision'] for r in rows),
        unchanged_zero_5m_volume=sum(r['zero_5m_volume_same_decision'] for r in rows),
        exchange_requests=0,financial_writes=0,economic_validation=False,live_rule_changed=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('source','contexts','policy','output'):parser.add_argument(key,type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_output_required')
    data=[]
    for path in (args.source,args.contexts,args.policy):
        if path.stat().st_size>32*1024**2:raise ValueError('cold_bound')
        data.append(path.read_bytes())
    report=analyze(*(json.loads(b) for b in data));report['source_sha256']=[hashlib.sha256(b).hexdigest() for b in data]
    import research_lab.cpc_successor_v1.entry_window_v2 as native
    report['native_source_sha256']=hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest()
    args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('rows','unavailable')}))
    print(json.dumps(report['unavailable']))


if __name__=='__main__':main()
