"""Current owned-bookkeeping attribution, not an exchange API audit."""
import argparse
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_current_loss_delta import analyze
from tools.successor_exit_cash_identity import verify as exit_cash_identity


def attribute(snapshot,baseline,previous):
    totals=analyze(snapshot,baseline)
    known={r['successor_candidate_id'] for r in previous['new_rows']}
    current={r['successor_candidate_id']:r for r in snapshot['new_rows']}
    old={r['successor_candidate_id']:r for r in previous['new_rows']}
    if not known<=set(current):raise ValueError('previous_member_disappeared')
    for cid,r in old.items():
        for key in ('symbol','side','opened_at','closed_at','plan_hash','realized_pnl_usdt','commission_usdt','net_pnl_usdt'):
            if r[key]!=current[cid][key]:raise ValueError('previous_delta_changed')
    rows=[]
    for cid,r in current.items():
        if cid in known:continue
        o=snapshot['new_owners'][cid];p=o['intent']['successor_signal_plan'];entry=D(str(r['entry_price']))
        reference=D(p['entry_reference']);qty=D(str(r['qty']));stop=D(str(o['original_stop_price']))
        sign=D(1 if r['side']=='long' else -1);risk=sign*(entry-stop)*qty
        gross,fees,net=(D(str(r[k])) for k in ('realized_pnl_usdt','commission_usdt','net_pnl_usdt'))
        if risk<=0:raise ValueError('invalid_risk')
        # Equivalent exit price follows cash conservation, NOT a new exchange fill assertion.
        equivalent=entry+sign*gross/qty
        exits=o['exit_progress']['exit_orders']
        if sum((D(e['executedQty']) for e in exits),D(0))!=qty:raise ValueError('exit_quantity_conservation')
        cash_proof=exit_cash_identity(r,o['entry_order'],exits)
        saved_exit=D(cash_proof['exit_cash_vwap'])
        emitted=[]
        for e in exits:
            matches=[p for p in o.get('protection_history',[]) if p.get('clientAlgoId')==e.get('clientOrderId')]
            emitted.extend(dict(order_type=p['orderType'],trigger=str(p['triggerPrice']),client_id=p['clientAlgoId']) for p in matches)
        rows.append(dict(candidate=cid,symbol=r['symbol'],side=r['side'],outcome=r['outcome'],
            opened_at=r['opened_at'],closed_at=r['closed_at'],qty=str(qty),entry=str(entry),stop=str(stop),
            bound_reference=str(reference),initial_stop_risk_usdt=str(risk),gross=str(gross),commission=str(fees),net=str(net),
            gross_r=str(gross/risk),commission_r=str(fees/risk),net_r=str(net/risk),
            entry_adverse_vs_bound_reference_r=str(sign*(entry-reference)*qty/risk),
            cash_implied_equivalent_exit=str(equivalent),
            saved_exit_average=str(saved_exit),emitted_exit_protections=emitted,
            exit_executed_cash_proof=cash_proof,
            stop_cash_deviation_usdt=str(gross+risk) if r['outcome']=='stop' else None,
            policy_sha256=p['entry_policy_sha256'],source_evidence_id=p['source_evidence_id'],
            verified_protection=o.get('verified_protection'),protection_history=o.get('protection_history')))
    fresh_net=sum((D(r['net']) for r in rows),D(0))
    return dict(captured_at=snapshot['captured_at'],canonical_updated_at=snapshot['canonical_updated_at'],
        total_count=totals['total_count'],total_net=totals['total_net'],fresh_count=len(rows),fresh_net=str(fresh_net),rows=rows,
        native_sha256=totals['native_sha256'],canonical_parity=snapshot['canonical_parity'],
        consumer_fields=snapshot['consumer_fields'],exchange_audited=False,
        cash_implied_price_is_not_exchange_fill_evidence=True,economic_cure='OPEN',runtime_authority='NONE',
        exchange_requests=0,financial_writes=0)


def main():
    p=argparse.ArgumentParser()
    for k in ('snapshot','baseline','previous','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();raw={k:getattr(a,k).read_bytes() for k in ('snapshot','baseline','previous')}
    result=attribute(*(json.loads(raw[k]) for k in ('snapshot','baseline','previous')))
    result['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','consumer_fields')}))


if __name__=='__main__':main()
