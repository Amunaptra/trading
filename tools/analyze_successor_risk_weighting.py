"""Frozen whole-closure cash/risk decomposition; NOT a resizing simulation."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_current_loss_delta import analyze as validate_delta

BASELINE_SHA='c7eabd5b50ffce495e73a909827ca35e4d47ad87bd7983e0e242843c9db78654'
SNAPSHOT_SHA='c29ba1f106b8363659fc5152b821c512a0ada6449c7577ffa3de42525354b557'


def summarize(rows):
    if not rows:raise ValueError('nonempty_group_required')
    values=[]
    for row in rows:
        risk,gross,fees,net=(D(str(row[k])) for k in ('initial_risk','gross','commission','net'))
        if any(not x.is_finite() for x in (risk,gross,fees,net)) or risk<=0 or fees<0:
            raise ValueError('finite_positive_original_risk_and_cost')
        if gross-fees!=net:raise ValueError('cash_identity')
        values.append((risk,gross,fees,net,net/risk))
    count=D(len(values));net=sum((x[3] for x in values),D(0));rsum=sum((x[4] for x in values),D(0))
    average_risk=sum((x[0] for x in values),D(0))/count
    constant_term=average_risk*rsum
    wins=[x for x in values if x[3]>0];losses=[x for x in values if x[3]<0]
    win_r=sum((x[4] for x in wins),D(0))/len(wins) if wins else None
    loss_r=-sum((x[4] for x in losses),D(0))/len(losses) if losses else None
    gross_r=sum((x[1]/x[0] for x in values),D(0));fee_r=sum((x[2]/x[0] for x in values),D(0))
    return dict(count=len(values),positive=len(wins),negative=len(losses),zero=len(values)-len(wins)-len(losses),
        outcomes=dict(Counter(r['outcome'] for r in rows)),
        gross=str(sum((x[1] for x in values),D(0))),commission=str(sum((x[2] for x in values),D(0))),net=str(net),
        gross_r_sum=str(gross_r),commission_r_sum=str(fee_r),net_r_sum=str(rsum),mean_net_r=str(rsum/count),
        risk_normalized_rounding_residual=str(rsum-(gross_r-fee_r)),
        mean_initial_risk=str(average_risk),minimum_initial_risk=str(min(x[0] for x in values)),
        maximum_initial_risk=str(max(x[0] for x in values)),
        mean_risk_times_net_r_sum=str(constant_term),risk_return_weighting_identity_term=str(net-constant_term),
        mean_positive_r=str(win_r) if win_r is not None else None,
        mean_negative_magnitude_r=str(loss_r) if loss_r is not None else None,
        actual_positive_fraction=str(D(len(wins))/count),
        implied_breakeven_if_same_payoff_magnitudes_repeat=str(loss_r/(win_r+loss_r))
            if win_r is not None and loss_r is not None else None,
        mean_positive_initial_risk=str(sum((x[0] for x in wins),D(0))/len(wins)) if wins else None,
        mean_negative_initial_risk=str(sum((x[0] for x in losses),D(0))/len(losses)) if losses else None)


def analyze(snapshot,baseline):
    delta=validate_delta(snapshot,baseline);rows=baseline['rows']+delta['new_rows']
    if len(rows)!=519 or len({r['candidate'] for r in rows})!=519:raise ValueError('whole_frozen_519_required')
    groups={'ALL':summarize(rows),'original204':summarize(baseline['rows']),
            'later315':summarize(delta['new_rows'])}
    for side in ('long','short'):groups[side]=summarize([r for r in rows if r['side']==side])
    # All observed opening dates, not outcome-selected good/bad periods.
    daily={day:summarize([r for r in rows if r['opened_at'][:10]==day])
           for day in sorted({r['opened_at'][:10] for r in rows})}
    if D(groups['ALL']['net'])!=D(delta['total_net']):raise ValueError('full_net_reconciliation')
    return dict(groups=groups,by_opened_utc_day=daily,rows=rows,
        captured_at=snapshot['captured_at'],entry_policy_counts=dict(Counter(r['policy_sha256'] for r in rows)),
        risk_basis='RECORDED_ENTRY_TO_ORIGINAL_BOUND_STOP_NOT_ALL_QUANTIZED_EXCHANGE_STOPS',
        algebraic_weighting_not_executable_equal_risk_counterfactual=True,
        open_unclosed_positions_not_in_population=True,independent_trade_sample=False,
        funding_excluded_and_prior_asof_reconciliations_not_final=True,
        source_implementation_identity_entire_history_verified=False,
        management_removal_or_new_sizing_tested=False,threshold_search=False,
        durable_economic_repair_proved=False,exchange_requests=0,financial_writes=0,runtime_authority='NONE')


def main():
    parser=argparse.ArgumentParser()
    for name in ('snapshot','baseline','output'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();raw={k:getattr(args,k).read_bytes() for k in ('snapshot','baseline')}
    pins={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    if pins!={'snapshot':SNAPSHOT_SHA,'baseline':BASELINE_SHA}:raise ValueError('frozen_population_pins')
    result=analyze(json.loads(raw['snapshot']),json.loads(raw['baseline']))
    result['input_sha256']=pins;result['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps(result['groups']))


if __name__=='__main__':main()
