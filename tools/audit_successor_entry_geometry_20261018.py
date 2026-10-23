"""Cold full post-clock capture geometry; no outcome-selected sample or IO imports."""
import hashlib
import json
from decimal import Decimal as D, localcontext
from pathlib import Path
from collections import Counter
from research_lab.cpc_successor_v1.signal_plan_v2 import validate_signal_plan
from tools.successor_prospective_accounting_20261018 import closed_cash, number

CAPTURE=Path('data_lake/research/successor_wallet_reset_20261018_v1/goal_followup_20261018T1806_v1.json')
PIN='3850f7bb7867355490b3655fae9aa7e8033f3db42362e74c949e336d98c78c81'


def analyze(capture):
    if capture['canonical_parity']['ok'] is not True:raise ValueError('canonical_parity')
    selected=[r for r in capture['owners'] if number(r['owner'].get('entry_order',{}).get('executedQty','0'))>0]
    if len({r['candidate'] for r in selected})!=len(selected):raise ValueError('duplicate_owner')
    rows=[]
    with localcontext() as ctx:
        ctx.prec=50
        for item in selected:
            o=item['owner'];p=o['signal_plan'];e=o['entry_order'];b=o['binding'];cid=item['candidate']
            if validate_signal_plan(p,now_ms=p['prepared_at_ms']):raise ValueError('plan_hash_or_contract')
            if not capture['epoch_started_at_ms']<=b['prepared_at_ms']<=capture['observed_at_ms']:
                raise ValueError('owner_outside_capture_epoch')
            if (p['candidate_id']!=cid or o['candidate_id']!=cid or b['candidate_id']!=cid
                or b['signal_plan_hash']!=p['plan_hash'] or o['side']!=p['side'] or o['symbol']!=p['symbol']
                or e['symbol']!=p['symbol'] or e['side']!=('BUY' if p['side']=='long' else 'SELL')
                or e['status'] not in ('FILLED','EXPIRED') or e['clientOrderId']!=b['entry_request']['newClientOrderId']):
                raise ValueError('owner_entry_identity')
            spec=b['protection_spec']
            if spec['stop_price']!=p['stop_price'] or spec['target_price']!=p['target_price']:
                raise ValueError('bound_plan_geometry_mutation')
            q=number(e['executedQty']);vwap=number(e['cumQuote'])/q
            sign=D(1) if p['side']=='long' else D(-1)
            ref,stop,target=(number(p[k]) for k in ('entry_reference','stop_price','target_price'))
            risk=sign*(ref-stop);reward=sign*(target-ref)
            if risk<=0 or reward<=0:raise ValueError('source_geometry')
            req=b['entry_request'];limit=number(req['price']);bound=number(o['entry_bound'])
            if q>number(req['quantity']) or sign*(vwap-limit)>0 or sign*(limit-bound)>0:
                raise ValueError('entry_quantity_or_ioc_bound')
            legs=o.get('protection_history',[])+o.get('verified_protection',[])
            def initial(prefix):
                ls=[a for a in legs if a['clientAlgoId'].startswith(prefix)]
                if not ls:raise ValueError('initial_leg_missing')
                prices={number(a['triggerPrice']) for a in ls}
                if len(prices)!=1:raise ValueError('initial_leg_conflict')
                for a in ls:
                    if (a['symbol']!=p['symbol'] or a['side']!=('SELL' if sign>0 else 'BUY')
                        or a['reduceOnly'] not in (True,'true') or number(a['quantity'])!=q):
                        raise ValueError('initial_leg_identity_or_quantity')
                return prices.pop()
            actual_stop,actual_target=initial('v4stop_'),initial('v4tp1_')
            realized_risk=sign*(vwap-actual_stop);realized_reward=sign*(actual_target-vwap)
            if realized_risk<=0 or realized_reward<=0:raise ValueError('filled_initial_geometry')
            source_ratio=reward/risk
            fill_only_ratio=sign*(target-vwap)/(sign*(vwap-stop))
            actual_ratio=realized_reward/realized_risk
            # Existing canonical VWAP representation contract uses Decimal(28).
            # Do not compare that serialized quotient to a new 50-digit quotient.
            with localcontext() as accounting_context:
                accounting_context.prec=28
                cash=closed_cash(item) if item['state']=='CLOSED' else None
            # Exact algebraic distances, not attainable payoff/expected-return estimates.
            rows.append(dict(candidate=cid,symbol=p['symbol'],side=p['side'],state=item['state'],
                outcome=cash['outcome'] if cash else 'UNKNOWN',net=cash['net_excluding_funding'] if cash else None,
                evaluation_eligible=cash['evaluation_eligible'] if cash else None,
                execution_incident=o.get('execution_incident'),
                source_reference=str(ref),cash_vwap=str(vwap),initial_stop=str(actual_stop),initial_target=str(actual_target),
                source_stop=str(stop),source_target=str(target),quantity=str(q),
                entry_adverse_source_r=str(sign*(vwap-ref)/risk),
                source_reward_risk=str(source_ratio),fill_only_reward_risk=str(fill_only_ratio),
                initial_exchange_reward_risk=str(actual_ratio),
                ratio_change_from_entry=str(fill_only_ratio-source_ratio),
                ratio_change_from_leg_prices=str(actual_ratio-fill_only_ratio),
                initial_stop_risk_cash=str(q*realized_risk),reserved_max_loss=str(number(o['max_loss_usdt'])),
                initial_risk_above_reservation=q*realized_risk>number(o['max_loss_usdt']),
                initial_stop_algo_ids=sorted({a['algoId'] for a in legs if a['clientAlgoId'].startswith('v4stop_')}),
                initial_target_algo_ids=sorted({a['algoId'] for a in legs if a['clientAlgoId'].startswith('v4tp1_')})))
    def group(rs):
        return dict(count=len(rs),adverse_entry_count=sum(D(r['entry_adverse_source_r'])>0 for r in rs),
            favorable_entry_count=sum(D(r['entry_adverse_source_r'])<0 for r in rs),
            initial_ratio_below_one=sum(D(r['initial_exchange_reward_risk'])<1 for r in rs),
            initial_ratio_below_two=sum(D(r['initial_exchange_reward_risk'])<2 for r in rs),
            risk_above_reservation=sum(r['initial_risk_above_reservation'] for r in rs),
            minimum_initial_ratio=str(min(D(r['initial_exchange_reward_risk']) for r in rs)) if rs else None,
            net_subtotal=str(sum((D(r['net']) for r in rs if r['net'] is not None),D(0))),
            unknown_cash_count=sum(r['net'] is None for r in rs))
    return dict(rows=rows,actual_entries=len(rows),states=dict(Counter(r['state'] for r in rows)),
        all_entries=group(rows),stops=group([r for r in rows if r['outcome']=='stop']),
        other_closes=group([r for r in rows if r['state']=='CLOSED' and r['outcome']!='stop']),
        whole_cohort_net=None if any(r['net'] is None for r in rows) else group(rows)['net_subtotal'],
        entry_cutoff_ms=capture['epoch_started_at_ms'],no_outcome_selection=True,
        complete_source_opportunity_denominator=False,
        source_to_demo_difference_is_not_pure_latency=True,ratios_are_not_expectancy=True,
        source_archive_reads=0,exchange_requests=0,runtime_changes=0,economic_cure_established=False)


def main():
    raw=CAPTURE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PIN:raise ValueError('frozen_input_pin')
    result=analyze(json.loads(raw));result['input_sha256']=PIN
    out=Path('data_lake/research/successor_entry_geometry_20261018_v1')
    out.mkdir(exist_ok=False)
    with (out/'analysis_v1.json').open('x') as stream:json.dump(result,stream,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))


if __name__=='__main__':main()
