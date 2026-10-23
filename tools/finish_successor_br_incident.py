"""Restore the unchanged Demo wrapper only after exact engineering proof."""
import json
from pathlib import Path
from execution_layer_v4.successor_demo_consumer_v2 import Consumer,atomic
from execution_layer_v4.successor_demo_gateway_v2 import data,milliseconds
from execution_layer_v4.src.successor_dispatch_v2 import validate_activation
from tools.repair_successor_velvet_incident import maintenance_lock

ROOT=Path('/srv/ai-server/trading')

def main():
    with maintenance_lock():
        consumer=Consumer(ROOT);policy=consumer.activation()
        if policy['orders_enabled'] is not False or consumer.ledger.active():raise ValueError('paused_clean_ledger_required')
        proof=json.loads((ROOT/'research_lab/reports/successor_br_controlled_protection_test.json').read_text())
        if proof.get('status')!='ACTUAL_DEMO_ENTRY_FILL_SL_TP_CLOSE_CLEANUP_VERIFIED' or proof.get('economic_validation') is not False:
            raise ValueError('actual_synthetic_proof_required')
        gateway=consumer.gateway;entry=proof['entry_order'];exit_order=proof['controlled_exit']['order']
        for expected in (entry,exit_order):
            lookup=gateway.lookup(dict(symbol='BRUSDT',newClientOrderId=expected['clientOrderId']))
            if lookup['status']!='FOUND' or lookup['order']['orderId']!=expected['orderId'] or lookup['order']['status']!='FILLED':
                raise ValueError('exact_test_order_reverification_failed')
        positions=gateway.account()['positions']
        from decimal import Decimal
        if any(Decimal(r['positionAmt'])!=0 for r in positions):raise ValueError('account_not_flat_no_enable')
        algos=data(gateway.client.open_algo_orders('BRUSDT'))
        if isinstance(algos,dict):algos=algos.get('orders',[])
        if algos:raise ValueError('remaining_br_orders_no_enable')
        policy['orders_enabled']=True
        validate_activation(policy,consumer.limits,consumer.membership,consumer.entry_policy)
        atomic(ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json',policy)
        outcome=dict(state='DEMO_RESTORED_AFTER_REPLAY_AND_ACTUAL_E2E',enabled_at_ms=milliseconds(),
            source_strategy_changed=False,account_flat=True,active_reservations=0,test_entry=entry['orderId'],test_exit=exit_order['orderId'])
        atomic(ROOT/'research_lab/reports/successor_br_incident_final.json',outcome)
        print(json.dumps(outcome))

if __name__=='__main__':main()
