"""All retained closures on one declared 5m origin convention; no fitted gate."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib,json
from pathlib import Path
from statistics import median
from research_lab.cpc_successor_v1.impulse_origin_v3 import create,advance,evidence


def measure(row):
    p=row['pattern'];end=p['signal_close_time'];cutoff=p['as_of_ms']
    bars=row['causal_pre_bars']
    if not bars or max(b['close_time'] for b in bars)!=end:raise ValueError('signal_prefix_missing')
    if any(b['close_time']>end or type(b.get('received_at_ms')) is not int
           or b['received_at_ms']>cutoff for b in bars):raise ValueError('late_or_future_prefix')
    times={b['close_time'] for b in bars}
    if len(times)!=len(bars):raise ValueError('duplicate_prefix_clock')
    if times.intersection(row['conflicting_close_times']):raise ValueError('prefix_price_conflict')
    state=create(row['symbol'])
    for raw in sorted(bars,key=lambda b:b['close_time']):
        state=advance(state,raw,as_of_ms=cutoff)
    observed=evidence(state,row['side'])
    return dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],
        outcome=row['outcome'],net=row['net'],cohort=row.get('cohort'),
        native_route=p['route'],native_first_cross=p['first_breakout_close_time'],
        native_extension_r=p['entry_extension_r'],origin=observed)


def analyze(source):
    rows=[];unknown=[]
    for row in source['rows']:
        try:rows.append(measure(row))
        except (ValueError,KeyError,TypeError) as exc:
            unknown.append(dict(candidate=row['candidate'],reason=str(exc)))
    groups=[]
    for cohort,side,status in sorted({(r.get('cohort') or 'source_cohort',r['side'],r['origin']['status']) for r in rows}):
        chosen=[r for r in rows if (r.get('cohort') or 'source_cohort',r['side'],r['origin']['status'])==(cohort,side,status)]
        groups.append(dict(cohort=cohort,side=side,status=status,n=len(chosen),
            outcomes=dict(Counter(r['outcome'] for r in chosen)),
            actual_net=str(sum((D(r['net']) for r in chosen),D(0))),
            median_native_extension_r=median(r['native_extension_r'] for r in chosen),
            median_age_since_origin=median(r['origin']['bars_since_origin'] for r in chosen)
                if status!='NO_CAUSAL_TWO_TURN_LEG_OBSERVED' else None,
            median_age_since_cross=median(r['origin']['bars_since_first_cross'] for r in chosen)
                if status!='NO_CAUSAL_TWO_TURN_LEG_OBSERVED' else None))
    return dict(denominator=len(source['rows']),rows=rows,unknown=unknown,groups=groups,
        interpretation='DESCRIPTIVE_TWO_TURN_CONVENTION_NOT_UNIQUE_IMPULSE_OR_PROFITABLE_ENTRY_MODEL',
        unknown_pre_prefix_history=True,threshold_search=False,financial_writes=0,
        exchange_requests=0,economic_validation=False,runtime_authority='NONE',execution_authority='NONE')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('output',type=Path);p.add_argument('sources',type=Path,nargs='+');a=p.parse_args()
    reports=[];hashes=[];seen=set()
    for source in a.sources:
        if source.stat().st_size>32*1024**2:raise ValueError('cold_bound')
        raw=source.read_bytes();value=json.loads(raw)
        ids={r['candidate'] for r in value['rows']}
        if len(ids)!=len(value['rows']) or ids.intersection(seen):raise ValueError('duplicate_cohort_candidate')
        seen.update(ids);reports.append(analyze(value));hashes.append(hashlib.sha256(raw).hexdigest())
    import research_lab.cpc_successor_v1.impulse_origin_v3 as native
    result=dict(cohorts=reports,source_sha256=hashes,
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        observer_sha256=hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest())
    with a.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
    print(json.dumps([dict(denominator=r['denominator'],unknown=r['unknown'],groups=r['groups']) for r in reports]))


if __name__=='__main__':main()
