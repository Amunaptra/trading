"""Apply existing, unchanged source measurements to all 43 later closures.

No threshold fitting, new feature recipe, simulated trades or promotion.
"""
import argparse
from collections import Counter,defaultdict
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_eleven_sources import measure


def analyze(source,expected=43):
    if source['expected']!=expected or source['matched']!=expected or source['missing'] or len(source['rows'])!=expected:
        raise ValueError('complete_frozen_population_required')
    if len({r['candidate'] for r in source['rows']})!=expected:raise ValueError('duplicate_candidate')
    rows=[];groups=defaultdict(list)
    for original in source['rows']:
        r=measure(original);native=original['original_native_result']
        regime=native['regime_context'];direction=regime.get('direction')
        expected_direction='UP' if r['side']=='long' else 'DOWN'
        alignment='ALIGNED' if direction==expected_direction else 'OPPOSED' if direction in ('UP','DOWN') else 'UNDEFINED_OR_FLAT'
        age=r['origin'].get('bars_since_first_cross')
        leg_class='UNOBSERVED_TWO_TURN_LEG' if age is None else 'FIRST_OBSERVED_LEG_CROSS' if age==0 else 'PRIOR_OBSERVED_LEG_CROSS'
        body=r['shape']['directional_body_label']
        r.update(regime_alignment=alignment,regime_direction=direction,regime_state=regime.get('state'),
            observed_leg_class=leg_class,signal_body_label=body)
        rows.append(r)
        for key in ('ALL',r['side'],r['outcome'],'regime:'+alignment,'leg:'+leg_class,'body:'+body,
                    'side_regime:'+r['side']+':'+alignment,'side_leg:'+r['side']+':'+leg_class):
            groups[key].append(r)
    summary={k:dict(count=len(v),outcomes=dict(Counter(r['outcome'] for r in v)),
        net=str(sum((D(str(r['net'])) for r in v),D(0))),
        symbols=len({r['symbol'] for r in v}),source_clocks=len({r['source_close'] for r in v})) for k,v in sorted(groups.items())}
    return dict(rows=rows,groups=summary,measured=len(rows),threshold_search=False,
        measurement_recipe='UNCHANGED_ELEVEN_SOURCE_MEASUREMENTS_WITH_REGIME_DIRECTION_AND_ZERO_CROSS_LABELS',
        full_birth_cohort_included=False,full_pre_entry_history_observed=False,
        independent_trade_sample=False,causality_of_losses_proved=False,economic_validation=False,
        runtime_authority='NONE',financial_writes=0,exchange_requests=0)


def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--expected-count',type=int,choices=(5,16,43),default=43)
    args=p.parse_args();raw=args.source.read_bytes();out=analyze(json.loads(raw),args.expected_count)
    out['source_sha256']=hashlib.sha256(raw).hexdigest()
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    out['measurement_implementation_sha256']=hashlib.sha256(Path(measure.__code__.co_filename).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()
