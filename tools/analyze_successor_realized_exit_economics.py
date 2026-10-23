"""Separate realized payoff, recorded fees and exit price-vs-trigger differences.

Uses already joined actual exchange-order cash. Trigger prices are NOT promised
fills. No model fitting, portfolio simulation, trigger-tick/latency inference or
automatic management/side-policy change.
"""
import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path


def summarize(rows):
    wins=[r for r in rows if D(r['net'])>0];losses=[r for r in rows if D(r['net'])<0]
    average_win=sum((D(r['net_r_actual_stop']) for r in wins),D(0))/len(wins) if wins else None
    average_loss=-sum((D(r['net_r_actual_stop']) for r in losses),D(0))/len(losses) if losses else None
    count=D(len(rows));net=sum((D(r['net']) for r in rows),D(0))
    risk_mean=sum((D(r['actual_initial_stop_risk']) for r in rows),D(0))/count if rows else None
    net_r_sum=sum((D(r['net_r_actual_stop']) for r in rows),D(0))
    constant_mean_risk_term=risk_mean*net_r_sum if rows else D(0)
    return dict(count=len(rows),positive=len(wins),negative=len(losses),outcomes=dict(Counter(r['outcome'] for r in rows)),
        gross=str(sum((D(r['gross']) for r in rows),D(0))),recorded_commission=str(sum((D(r['commission']) for r in rows),D(0))),
        net=str(net),net_r_sum=str(net_r_sum),
        mean_initial_cash_risk=str(risk_mean) if risk_mean is not None else None,
        mean_risk_times_net_r_sum=str(constant_mean_risk_term),
        risk_return_weighting_identity_term=str(net-constant_mean_risk_term),
        weighting_is_identity_not_executable_resizing_counterfactual=True,
        mean_positive_r=str(average_win) if average_win is not None else None,
        mean_loss_magnitude_r=str(average_loss) if average_loss is not None else None,
        implied_breakeven_if_same_magnitudes_repeat=str(average_loss/(average_win+average_loss))
            if average_win is not None and average_loss is not None else None,
        adverse_exit_vs_trigger_usdt=str(sum((D(r['adverse_exit_vs_trigger_usdt']) for r in rows),D(0))))


def analyze(review,process_start_ms):
    if review['actual_new_count']!=len(review['rows']) or type(process_start_ms)is not int:
        raise ValueError('complete_cash_population_and_process_clock')
    rows=[]
    if len({r['candidate'] for r in review['rows']})!=len(review['rows']):raise ValueError('duplicate_actual_cash_candidate')
    for r in review['rows']:
        if not r['canonical_order_cash_exact'] or not r['initial_bracket_recorded_and_child_matched']:
            raise ValueError('owned_order_cash_required')
        entry=D(r['filled_entry']);risk=D(r['exchange_trigger_risk']);sign=D(1 if r['side']=='long' else -1)
        if risk<=0:raise ValueError('positive_actual_initial_stop_risk')
        children=r['protective_children']
        trigger_gross=sum((sign*(D(x['trigger_price'])-entry)*D(x['quantity']) for x in children),D(0))
        actual_gross=D(r['gross']);net=D(r['net']);fees=D(r['commission'])
        if actual_gross-fees!=net:raise ValueError('recorded_net_identity')
        opened=int(datetime.fromisoformat(r['opened_at']).timestamp()*1000)
        rows.append(dict(candidate=r['candidate'],symbol=r['symbol'],side=r['side'],outcome=r['outcome'],
            opened_at=r['opened_at'],closed_at=r['closed_at'],gross=str(actual_gross),commission=str(fees),net=str(net),
            net_r_actual_stop=str(net/risk),actual_initial_stop_risk=str(risk),
            conditional_trigger_price_cash=str(trigger_gross),adverse_exit_vs_trigger_usdt=str(trigger_gross-actual_gross),
            opened_after_recorded_process_start=opened>=process_start_ms,
            trigger_price_is_not_guaranteed_fill=True,exact_mark_or_book_at_trigger_available=False))
    groups={}
    for side in ('long','short'):
        groups[side]=summarize([r for r in rows if r['side']==side])
        for outcome in ('stop','profit_lock','tp1'):
            groups[side+':'+outcome]=summarize([r for r in rows if r['side']==side and r['outcome']==outcome])
    groups['ALL']=summarize(rows)
    for flag,label in ((True,'OPENED_AFTER_PROCESS_START'),(False,'OPENED_BEFORE_PROCESS_START')):
        groups[label]=summarize([r for r in rows if r['opened_after_recorded_process_start']==flag])
    return dict(rows=rows,groups=groups,process_start_ms=process_start_ms,counts_are_not_independent_trials=True,
        fees_as_recorded_not_independently_final_settlement_audited=True,
        management_removal_counterfactual_simulated=False,source_predictive_edge_proved=False,
        exit_gap_latency_or_basis_causality_proved=False,financial_writes=0,exchange_requests=0,runtime_authority='NONE')


def main():
    p=argparse.ArgumentParser()
    for name in ('review','snapshot','output'):p.add_argument('--'+name,type=Path,required=True)
    args=p.parse_args();raw=args.review.read_bytes();snapshot_raw=args.snapshot.read_bytes();snapshot=json.loads(snapshot_raw)
    review=json.loads(raw)
    if review['input_sha256']['current']!=hashlib.sha256(snapshot_raw).hexdigest():raise ValueError('snapshot_parent_hash')
    out=analyze(review,snapshot['consumer_fields']['counters']['started_at_ms'])
    out['review_sha256']=hashlib.sha256(raw).hexdigest();out['snapshot_sha256']=hashlib.sha256(snapshot_raw).hexdigest()
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps(out['groups']))


if __name__=='__main__':main()
