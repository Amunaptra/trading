"""Exact cash identity, not a no-slippage backtest or parameter experiment."""
from decimal import Decimal as D,localcontext
import hashlib,json
from pathlib import Path
from tools.successor_prospective_accounting_20261018 import closed_cash

START=1792322168390  # First terminal-retention consumer epoch, fixed before outcomes.

def analyze(capture):
    owners=[r for r in capture['owners'] if r['owner'].get('entry_order',{}).get('time',0)>=START]
    if len({r['candidate'] for r in owners})!=len(owners):raise ValueError('duplicate_owner')
    rows=[];unknown=[]
    with localcontext() as ctx:
        ctx.prec=50
        for item in owners:
            owner=item['owner'];entry=owner['entry_order'];cid=item['candidate']
            if item['state']!='CLOSED':
                unknown.append(dict(candidate=cid,symbol=owner['symbol'],state=item['state'],cash=None,
                                    entry_order_id=entry['orderId'],included_in_entry_denominator=True))
                continue
            cash=closed_cash(item)
            exits=owner.get('exit_orders') or [owner['exit_order']]
            children={int(x['orderId']):x for x in exits}
            registry={x['algoId']:x for x in owner.get('protection_history',[])+owner.get('verified_protection',[])}
            observations=owner['exit_algo_observations'];terminal={}
            if observations['candidate_id']!=cid or observations['entry_order_id']!=entry['orderId']:
                raise ValueError('terminal_owner_identity')
            if owner.get('exit_algo_observation_error'):raise ValueError('audit_error_not_silently_omitted')
            for observation in observations['observations']:
                algo=observation['response'];actual=int(algo.get('actualOrderId') or 0)
                if not actual:continue
                if actual not in children or actual in terminal:raise ValueError('unique_owned_terminal_child')
                child=children[actual];original=registry[algo['algoId']]
                if (algo['algoStatus']!='FINISHED' or algo['symbol']!=owner['symbol']
                        or algo['clientAlgoId']!=child['clientOrderId'] or algo['clientAlgoId']!=original['clientAlgoId']
                        or D(algo['triggerPrice'])!=D(original['triggerPrice'])
                        or D(algo['actualQty'])!=D(child['executedQty']) or algo['workingType']!='MARK_PRICE'
                        or not 0<algo['triggerTime']<=child['time']<=observation['received_at_ms']):
                    raise ValueError('terminal_child_identity_or_clock')
                if 'actualPrice' in algo and D(algo['actualPrice'])!=D(child['avgPrice']):raise ValueError('saved_actual_price')
                terminal[actual]=dict(trigger_price=algo['triggerPrice'],algo_id=algo['algoId'],child_order_id=actual,
                    trigger_to_child_ms=child['time']-algo['triggerTime'],
                    full_actual_price_saved='actualPrice' in algo,actual_price=child['avgPrice'])
            if set(terminal)!=set(children):raise ValueError('all_exits_need_retained_terminal_evidence')
            sign=D(1) if owner['side']=='long' else D(-1)
            trigger_cash=sum((D(terminal[k]['trigger_price'])*D(child['executedQty']) for k,child in children.items()),D(0))
            actual_cash=sum((D(child['cumQuote']) for child in exits),D(0))
            reference=sign*(trigger_cash-D(entry['cumQuote']))
            fill=sign*(actual_cash-trigger_cash)
            if reference+fill!=D(cash['gross']) or reference+fill-D(cash['fees'])!=D(cash['net_excluding_funding']):
                raise ValueError('exact_cash_decomposition')
            rows.append(dict(candidate=cid,symbol=owner['symbol'],side=owner['side'],outcome=cash['outcome'],
                trigger_reference_contribution=str(reference),fill_difference_contribution=str(fill),
                fees=cash['fees'],gross=cash['gross'],net_excluding_funding=cash['net_excluding_funding'],
                evaluation_eligible=cash['evaluation_eligible'],execution_incident=cash['execution_incident'],
                terminal=list(terminal.values())))
        def subtotal(selected):
            fields=['trigger_reference_contribution','fill_difference_contribution','fees','gross','net_excluding_funding']
            return dict(closed_count=len(selected),**{key:str(sum((D(r[key]) for r in selected),D(0))) for key in fields})
        return dict(entry_cutoff_ms=START,actual_entries=len(owners),closed=rows,unknown=unknown,
            all_closed=subtotal(rows),stops=subtotal([r for r in rows if r['outcome']=='stop']),
            other_closes=subtotal([r for r in rows if r['outcome']!='stop']),
            whole_entry_cohort_net=None if unknown else subtotal(rows)['net_excluding_funding'],
            unknown_cash_not_zero=True,reference_is_algebra_not_executable_counterfactual=True,
            outcome_selected=False,complete_source_opportunity_denominator=False,
            unique_economic_cause_established=False,economic_cure_established=False,
            source_archive_replay=False,exchange_requests=0,runtime_changes=0,threshold_search=False)

def main():
    path=Path('data_lake/research/successor_wallet_reset_20261018_v1/goal_followup_20261018T1800_v1.json')
    raw=path.read_bytes()
    # Capture pin is fixed when this diagnostic is prepared, never overwritten.
    pin=json.loads(Path('tools/retained_terminal_cash_input_20261018.json').read_text())['sha256']
    if hashlib.sha256(raw).hexdigest()!=pin:raise ValueError('frozen_input_pin')
    result=analyze(json.loads(raw));result['input_sha256']=pin
    out=Path('data_lake/research/successor_retained_terminal_cash_20261018_v1')
    out.mkdir(exist_ok=False)
    with (out/'analysis_v1.json').open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
