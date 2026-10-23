"""Exact Demo fault proof and clean account required before restoring entries."""
import hashlib
import json
from pathlib import Path
from decimal import Decimal
from execution_layer_v4.successor_demo_consumer_v2 import Consumer,atomic
from execution_layer_v4.successor_demo_gateway_v2 import data,milliseconds
from execution_layer_v4.src.successor_dispatch_v2 import validate_activation
from tools.repair_successor_velvet_incident import maintenance_lock

ROOT=Path('/srv/ai-server/trading')
FILES=('execution_layer_v4/src/successor_dispatch_v2.py',
       'execution_layer_v4/src/successor_reservations_v2.py',
       'execution_layer_v4/successor_demo_consumer_v2.py',
       'execution_layer_v4/successor_demo_gateway_v2.py')

def main():
    with maintenance_lock():
        consumer=Consumer(ROOT);policy=consumer.activation()
        if policy['orders_enabled'] is not False or consumer.ledger.active():raise ValueError('paused_clean_ledger_required')
        proof=json.loads((ROOT/'research_lab/reports/successor_protection_rejection_demo_test.json').read_text())
        if (proof.get('status')!='ACTUAL_DEMO_FILL_PROTECTION_REJECTION_OWNED_EXIT_FLAT_VERIFIED'
                or proof.get('economic_validation') is not False or not proof['plan']['synthetic_test']):
            raise ValueError('actual_owned_fault_recovery_proof_required')
        symbol=proof['plan']['symbol'];entry=proof['entry_order'];exit_order=proof['controlled_exit']['order']
        for expected in (entry,exit_order):
            lookup=consumer.gateway.lookup(dict(symbol=symbol,newClientOrderId=expected['clientOrderId']))
            if lookup['status']!='FOUND' or lookup['order']['orderId']!=expected['orderId'] or lookup['order']['status']!='FILLED':
                raise ValueError('exact_fault_test_order_reverification_failed')
        if any(Decimal(r['positionAmt'])!=0 for r in consumer.gateway.account()['positions']):
            raise ValueError('account_not_flat_no_enable')
        orders=data(consumer.gateway.client.open_algo_orders(symbol))
        if isinstance(orders,dict):orders=orders.get('orders',[])
        if orders:raise ValueError('remaining_fault_test_orders_no_enable')
        policy['orders_enabled']=True
        validate_activation(policy,consumer.limits,consumer.membership,consumer.entry_policy)
        atomic(ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json',policy)
        report=dict(state='DEMO_RESTORED_AFTER_VERIFIED_FAILURE_EXIT',enabled_at_ms=milliseconds(),
            source_strategy_changed=False,account_flat=True,active_reservations=0,
            test_entry=entry['orderId'],test_exit=exit_order['orderId'],symbol=symbol,
            code_sha256={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in FILES})
        atomic(ROOT/'research_lab/reports/successor_protection_safety_final.json',report)
        print(json.dumps(report))

if __name__=='__main__':main()
