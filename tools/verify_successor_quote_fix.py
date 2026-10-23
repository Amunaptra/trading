"""Current evidence only: reads Demo/account; no submit/config/cancel calls."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import time

from execution_layer_v4.successor_demo_consumer_v2 import atomic
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations

ROOT=Path('/srv/ai-server/trading')


def main():
    backup=ROOT/'backups/successor_quote_fix_20261005T125258Z'
    activation=json.loads((ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json').read_text())
    assert activation==json.loads((backup/'activation.json').read_text())
    status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
    assert int(time.time()*1000)-status['generated_at_ms']<5000
    assert status['orders_enabled'] and status['state']=='ACTIVE_DEMO'
    assert status['demo_quotes']['connected']
    assert (ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').stat().st_size<=32768
    fixed={
      'execution_layer_v4/src/successor_dispatch_v2.py':'88fe92dcac33348bf486a343979975feb5cdcf79bb130aa48a3e06643c869e9c',
      'execution_layer_v4/src/successor_reservations_v2.py':'3bcbbfb7291ef0bf7cb67f28a64c0f3263d21a837146128dc8b55d8531f29154'}
    for name,value in fixed.items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==value
    test=json.loads((ROOT/'research_lab/reports/successor_quote_fix_controlled_demo_20261005.json').read_text())
    assert test['status']=='ACTUAL_DEMO_ENTRY_FILL_SL_TP_CLOSE_CLEANUP_VERIFIED'
    assert test['plan']['synthetic_test'] is True and test['economic_validation'] is False
    assert len(test['verified_protection'])==2 and test['remaining_test_orders']==0
    assert test['entry_order']['time']<test['plan']['expires_at_ms']
    gateway=DemoGateway(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    account=gateway.account()
    occupied=[r['symbol'] for r in account['positions'] if float(r['positionAmt'])!=0]
    ledger=SuccessorReservations(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')
    proof=dict(verified_at=datetime.now(timezone.utc).isoformat(),backup=str(backup),
        policy_unchanged=True,protection_core_unchanged=fixed,
        demo_quotes=status['demo_quotes'],orders_enabled=status['orders_enabled'],
        current_exchange_positions=occupied,active_reservation_count=len(ledger.active()),
        original_signal_ttl_ms=15000,max_quote_age_ms=activation['max_quote_age_ms'],
        controlled_test=dict(symbol='ETHUSDT',side='short',entry_order_id=test['entry_order']['orderId'],
            entry_after_close_ms=test['entry_order']['time']-test['plan']['close_time'],
            protection_after_close_ms=max(r['updateTime'] for r in test['verified_protection'])-test['plan']['close_time'],
            flat=True,remaining_owned_orders=0,synthetic=True,economic_validation=False),
        natural_execution_validation='PENDING_NEW_NATURAL_PLAN',consumer_status=status)
    atomic(ROOT/'research_lab/reports/successor_quote_fix_verified_20261005.json',proof)
    print(json.dumps(proof))


if __name__=='__main__':main()
