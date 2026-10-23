"""Attribute geometry changes without claiming hypothetical trade profits.

The selected five original trades are diagnostic controls, not a complete new
policy cohort. Holding one component fixed here is arithmetic, not an alternate
admission policy or a threshold search.
"""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_delayed_native_trace import decode


def analyze(source, probe, policy):
    if source['missing'] or source['matched'] != 34 or probe['decisions'] != 34:
        raise ValueError('complete_original_trace_required')
    original = {}
    for item in source['rows']:
        native, _ = decode(item)
        key = (item['event']['symbol'], item['event']['close_time'])
        if key in original:
            raise ValueError('duplicate_original_identity')
        original[key] = native
    projections = {}
    for row in probe['rows']:
        key = (row['symbol'], row['close_time'])
        if key in projections:
            raise ValueError('duplicate_projection_identity')
        proposal = row['price_owned_proposal']
        if proposal['eligible_for_execution'] or proposal['execution_authority'] != 'NONE':
            raise ValueError('unexpected_execution_authority')
        if row['full_original_context_pivot_inventory_available']:
            raise ValueError('comparison_scope_changed')
        projections[key] = proposal
    if original.keys() != projections.keys():
        raise ValueError('trace_projection_population_mismatch')
    rows = []
    for request in source['requests']:
        key = (request['symbol'], request['last'])
        native, proposal = original[key], projections[key]
        if native['status'] != 'ENTRY_WINDOW_OBSERVED':
            raise ValueError('original_selected_source_not_entry')
        entry = D(str(native['signal_reference']))
        if D(proposal['entry_reference']) != entry:
            raise ValueError('same_close_price_required')
        old_risk = D(str(native['risk_distance']))
        new_risk = D(proposal['risk_distance'])
        nearest = proposal.get('nearest_known_ahead_reference')
        old_pivot = D(str(native['barrier_price']))
        gap = D(nearest['price']) - entry if nearest else None
        rows.append(dict(
            candidate=request['candidate'], symbol=request['symbol'], source_close=request['last'],
            original_actual_outcome=request['outcome'], new_geometry_status=proposal['status'],
            new_reason=proposal.get('reason'), entry=str(entry),
            original_stop=str(native['stop_price']), proposed_stop=proposal['stop_price'],
            proposed_stop_basis=policy['stop_basis'],
            stop_matches_original=D(str(native['stop_price']))==D(proposal['stop_price']),
            original_risk=str(old_risk), proposed_risk=str(new_risk),
            stop_distance_multiplier=str(new_risk / old_risk),
            original_pivot_price=str(old_pivot), nearest_known_reference=nearest,
            original_pivot_distance_original_r=str((old_pivot-entry)/old_risk),
            same_original_pivot_distance_proposed_r=str((old_pivot-entry)/new_risk),
            nearest_reference_distance_original_r=str(gap/old_risk) if gap is not None else None,
            nearest_reference_distance_proposed_r=str(gap/new_risk) if gap is not None else None,
            original_target=str(native['target_price']), proposed_target=proposal['target_price'],
            numerical_minimum_declared=policy['min_known_reference_distance_r'],
            reference_inventory_complete=False, new_trade_outcome='NOT_SIMULATED',
            original_pnl_reusable_as_new_pnl=False))
    return dict(rows=rows, original_trace_decisions=len(original), selected_actual_sources=len(rows),
        projection_status_counts=dict(Counter(p['status'] for p in projections.values())),
        selection_retrospective=True, complete_new_opportunity_cohort=False,
        economic_validation=False, loss_causality_proved=False, threshold_search=False,
        financial_writes=0, exchange_requests=0, runtime_authority='NONE')


def main():
    parser=argparse.ArgumentParser()
    for name in ('source','probe','policy','output'):
        parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    raw=args.source.read_bytes(); probe_raw=args.probe.read_bytes(); policy_raw=args.policy.read_bytes()
    probe=json.loads(probe_raw)
    if hashlib.sha256(raw).hexdigest()!=probe['source_sha256']:
        raise ValueError('source_parent_hash')
    if hashlib.sha256(policy_raw).hexdigest()!=probe['research_policy_sha256']:
        raise ValueError('policy_parent_hash')
    result=analyze(json.loads(raw),probe,json.loads(policy_raw))
    result['inputs_sha256']={name:hashlib.sha256(value).hexdigest() for name,value in
        (('source',raw),('probe',probe_raw),('policy',policy_raw))}
    result['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as stream:
        json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps(result['rows'],indent=2))


if __name__=='__main__': main()
