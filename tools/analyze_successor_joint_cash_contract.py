"""Exact entry/exit cash decomposition; no hypothetical trade-path simulation.

The source-entry substitution holds actual exit and quantity fixed. It is an
accounting sensitivity, never an executable backtest or a feasible fill promise.
"""
import argparse
from collections import defaultdict
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path


def analyze(reviews):
    rows=[];seen=set()
    for review in reviews:
        if review['actual_new_count']!=len(review['rows']):raise ValueError('count_mismatch')
        for r in review['rows']:
            cid=r['candidate']
            if cid in seen:raise ValueError('duplicate_candidate')
            seen.add(cid)
            if not r['canonical_order_cash_exact'] or not r['initial_bracket_recorded_and_child_matched']:
                raise ValueError('owned_cash_evidence_required')
            sign=D(1 if r['side']=='long' else -1) if r['side'] in ('long','short') else None
            if sign is None:raise ValueError('side')
            qty=D(r['entry_cash_identity']['quantity']);entry=D(r['filled_entry'])
            source=D(r['signal_entry']);stop=D(r['original_exchange_stop']);target=D(r['original_exchange_target'])
            gross=D(r['gross']);fees=D(r['commission']);net=D(r['net'])
            risk=sign*(entry-stop)*qty;reward=sign*(target-entry)*qty
            source_risk=sign*(source-stop)*qty
            delta=sign*(entry-source)*qty
            if qty<=0 or risk<=0 or reward<=0 or source_risk<=0:raise ValueError('positive_geometry')
            if gross-fees!=net or delta!=D(r['adverse_entry_displacement_usdt']):raise ValueError('cash_identity')
            if risk!=D(r['exchange_trigger_risk']):raise ValueError('risk_identity')
            # Use the actual conditional child trigger, NOT a guaranteed exit.
            trigger_gross=sum((sign*(D(c['trigger_price'])-entry)*D(c['quantity'])
                               for c in r['protective_children']),D(0))
            if sum((D(c['quantity']) for c in r['protective_children']),D(0))!=qty:
                raise ValueError('full_exit_quantity')
            exit_gap=gross-trigger_gross
            if net!=trigger_gross+exit_gap-fees:raise ValueError('exit_decomposition')
            rows.append(dict(candidate=cid,symbol=r['symbol'],side=r['side'],outcome=r['outcome'],
                gross=str(gross),fees=str(fees),net=str(net),actual_initial_risk=str(risk),
                source_entry_displacement=str(delta),fees_over_initial_risk=str(fees/risk),
                target_trigger_reward=str(reward),target_trigger_rr=str(reward/risk),
                source_entry_target_trigger_rr=str(sign*(target-source)*qty/source_risk),
                closing_child_trigger_gross=str(trigger_gross),exit_fill_minus_child_trigger_cash=str(exit_gap),
                fixed_actual_exit_source_entry_net=str(net+delta),
                fixed_actual_exit_source_entry_gross=str(gross+delta),
                source_to_fill_delay_ms=r['close_delay_from_source_ms']))
    groups=defaultdict(list)
    for row in rows:
        for key in ('ALL',row['side'],row['outcome'],row['side']+':'+row['outcome']):groups[key].append(row)
    fields=('gross','fees','net','actual_initial_risk','source_entry_displacement',
            'closing_child_trigger_gross','exit_fill_minus_child_trigger_cash',
            'fixed_actual_exit_source_entry_net','fixed_actual_exit_source_entry_gross')
    summaries={}
    for key,members in sorted(groups.items()):
        summaries[key]=dict(count=len(members),**{k:str(sum((D(r[k]) for r in members),D(0))) for k in fields},
            negative_after_source_entry_substitution=sum(D(r['fixed_actual_exit_source_entry_net'])<0 for r in members),
            target_trigger_rr_min=str(min(D(r['target_trigger_rr']) for r in members)),
            target_trigger_rr_max=str(max(D(r['target_trigger_rr']) for r in members)))
    return dict(rows=rows,groups=summaries,exchange_requests=0,financial_writes=0,runtime_authority='NONE',
        economic_cure_proved=False,actual_manager_path_replayed=False,
        entry_substitution='ACCOUNTING_ONLY_SAME_EXIT_QUANTITY_RECORDED_FEES_NOT_EXECUTABLE',
        funding_included=False,trigger_prices_guaranteed_fills=False,
        fill_gap_cause_or_latency_inferred=False,independent_trade_sample=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--reviews',type=Path,nargs='+',required=True)
    p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    raw=[s.read_bytes() for s in args.reviews];out=analyze([json.loads(s) for s in raw])
    out['inputs']={s.name:hashlib.sha256(b).hexdigest() for s,b in zip(args.reviews,raw)}
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()
