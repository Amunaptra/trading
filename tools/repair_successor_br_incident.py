"""Exact BR Demo emergency close: authenticated multi-fill ownership evidence."""
import json
from decimal import Decimal
from pathlib import Path
from execution_layer_v4.successor_demo_consumer_v2 import Consumer,atomic
from execution_layer_v4.successor_demo_gateway_v2 import data
from execution_layer_v4.src.successor_v4_intent_v2 import same_exchange_entry_price
from tools.repair_successor_velvet_incident import maintenance_lock

ROOT=Path('/srv/ai-server/trading')
CANDIDATE='f0943976f69ab37c55c95bd8ae20ca47aaf258c09ecd7f58d9b63a8d26a5e360'

def main():
    with maintenance_lock():
        consumer=Consumer(ROOT)
        if consumer.activation()['orders_enabled'] is not False:raise ValueError('entries_must_remain_disabled')
        row=next(r for r in consumer.ledger.active() if r['candidate_id']==CANDIDATE)
        request=row['binding']['entry_request'];gateway=consumer.gateway
        lookup=gateway.lookup(request)
        if lookup['status']!='FOUND':raise ValueError('exact_entry_not_found')
        order=lookup['order'];position=gateway.position('BRUSDT')
        if order['symbol']!='BRUSDT' or order['clientOrderId']!=request['newClientOrderId'] or order['status']!='FILLED':
            raise ValueError('entry_identity_not_verified')
        trades=data(gateway.client.demo_get('/fapi/v1/userTrades',dict(symbol='BRUSDT',orderId=order['orderId'],limit=1000)))
        if not trades or len(trades)>=1000:raise ValueError('complete_trade_evidence_required')
        if len({r['id'] for r in trades})!=len(trades) or any(r['orderId']!=order['orderId'] or
            r['symbol']!='BRUSDT' or r['side']!=order['side'] or r['positionSide']!='BOTH' for r in trades):
            raise ValueError('trade_identity_mismatch')
        quantity=sum((Decimal(r['qty']) for r in trades),Decimal(0))
        quote=sum((Decimal(r['quoteQty']) for r in trades),Decimal(0))
        if quantity!=Decimal(order['executedQty']) or quote!=Decimal(order['cumQuote']):
            raise ValueError('trade_totals_not_reconciled')
        if not same_exchange_entry_price(position['entryPrice'],order['avgPrice'],entry_order=order):
            raise ValueError('trade_position_not_reconciled')
        saved=consumer.ledger.save_fill(candidate_id=CANDIDATE,order=order,position=position)
        from execution_layer_v4.src.successor_dispatch_v2 import register_intent_once
        register_intent_once(consumer.runtime/'order_intents.jsonl',saved['intent'])
        breached=Decimal(position['markPrice'])<=Decimal(row['signal_plan']['stop_price'])
        if not breached:raise ValueError('original_stop_not_breached_no_forced_close')
        close=gateway.emergency_close(order,position,claim_submit=lambda:consumer.ledger.claim_emergency_exit(CANDIDATE))
        if not close['verified']:raise ValueError('emergency_close_not_verified')
        terminal=consumer.ledger.save_closure(candidate_id=CANDIDATE,position=close['position'],exit_order=close['order'])
        proof=dict(status=terminal['status'],entry_order=order,trades=trades,original_stop=row['signal_plan']['stop_price'],
            position_before=position,close=close,entry_resubmitted=False,orders_enabled=False)
        atomic(ROOT/'research_lab/reports/successor_br_incident_recovery.json',proof)
        print(json.dumps(proof,indent=2))

if __name__=='__main__':main()
