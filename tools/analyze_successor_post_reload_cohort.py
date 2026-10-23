"""Unchanged source measurements over ALL native arms at the two loss clocks.

Unexecuted arms receive no invented cash or fill timestamp. No fitted thresholds.
"""
import argparse
from collections import Counter,defaultdict
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_impulse_origin import measure as origin_measure
from tools.analyze_successor_native_source_shape import measure as shape_measure
from tools.analyze_successor_opportunity_cohort import analyze as opportunity_analysis


def analyze(cohort,prefixes):
    if len(cohort['clocks']) not in (2,12) or cohort['expected_pattern_pairs']!=522*len(cohort['clocks']) or len(set(cohort['symbols']))!=522:
        raise ValueError('complete_source_clock_denominator')
    selection=opportunity_analysis(cohort)
    by_candidate={r['candidate']:r for r in selection['rows']}
    by_prefix={r['candidate']:r for r in prefixes['rows']}
    if len(by_prefix)!=len(prefixes['rows']) or set(by_prefix)!=set(by_candidate):
        raise ValueError('whole_native_entry_prefixes')
    output=[];groups=defaultdict(list)
    for source in cohort['rows']:
        cid=source['candidate'];prefix=by_prefix[cid];native=source['native'];selection_row=by_candidate[cid]
        if (prefix['symbol'],prefix['side'],prefix['close_time'])!=(source['symbol'],source['side'],source['close_time']):
            raise ValueError('prefix_source_identity')
        if len(prefix['receipts'])!=24 or any(b['received_at_ms']>native['as_of_ms'] for b in prefix['receipts']):
            raise ValueError('original_causal_prefix')
        adapted=dict(candidate=cid,symbol=source['symbol'],side=source['side'],
            outcome=selection_row['canonical_outcome'] or 'NO_CANONICAL_CLOSED_OUTCOME',
            net=selection_row['actual_cash']['net'] if selection_row['actual_cash'] else None,
            pattern=native,causal_pre_bars=prefix['receipts'],conflicting_close_times=[],
            cohort=('ALL_NATIVE_ENTRIES_AT_TWO_CLOSURE_SELECTED_CLOCKS'
                    if len(cohort['clocks'])==2 else cohort['clock_selection']))
        origin=origin_measure(adapted)['origin'];shape=shape_measure(adapted,12)
        direction=native['regime_context']['direction']
        expected='UP' if source['side']=='long' else 'DOWN'
        regime='ALIGNED' if direction==expected else 'OPPOSED' if direction in ('UP','DOWN') else 'NEUTRAL_OR_UNDEFINED'
        row=dict(selection_row,origin=origin,shape=shape,
            native_cross_age_bars=(native['signal_close_time']-native['first_breakout_close_time'])//300000,
            source_regime_direction=direction,source_regime_alignment=regime,
            dmi14_1h=native['regime_context'].get('dmi14_1h'),dmi14_4h=native['regime_context'].get('dmi14_4h'),
            native_risk_geometry_fraction=native['entry_extension_r'])
        output.append(row)
        for key in ('ALL','stage:'+row['selection_stage'],'regime:'+regime,
                    'origin:'+origin['status'],'body:'+shape['directional_body_label']):groups[key].append(row)
    summaries={k:dict(count=len(v),public_paths=dict(Counter(r['source_price_diagnostic']['status'] for r in v)),
        actual_closed_count=sum(r['actual_cash'] is not None for r in v),
        actual_closed_net=str(sum((D(r['actual_cash']['net']) for r in v if r['actual_cash']),D(0))),
        original_source_clocks=len({r['close_time'] for r in v}),
        symbols=len({r['symbol'] for r in v})) for k,v in sorted(groups.items())}
    return dict(rows=output,groups=summaries,threshold_search=False,unexecuted_cash_invented=False,
        full_outcome_independent_birth_cohort=False,price_owner_recipe_changed=False,
        selection_is_cause_of_losses_proved=False,economic_cure=False,
        financial_writes=0,exchange_requests=0,runtime_authority='NONE')


def main():
    p=argparse.ArgumentParser()
    for key in ('cohort','prefixes','output'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();raw={k:getattr(a,k).read_bytes() for k in ('cohort','prefixes')}
    if json.loads(raw['prefixes'])['cohort_sha256']!=hashlib.sha256(raw['cohort']).hexdigest():raise ValueError('prefix_input_pin')
    out=analyze(json.loads(raw['cohort']),json.loads(raw['prefixes']))
    out['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    out['measurement_implementation_sha256']={k:hashlib.sha256(Path(f.__code__.co_filename).read_bytes()).hexdigest()
        for k,f in [('origin',origin_measure),('shape',shape_measure),('selection',opportunity_analysis)]}
    with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()
