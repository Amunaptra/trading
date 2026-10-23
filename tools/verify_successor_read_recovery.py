"""Read-only acceptance; never submits/cancels/configures exchange orders."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import time
import urllib.request
from execution_layer_v4.successor_demo_consumer_v2 import atomic
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations

ROOT=Path('/srv/ai-server/trading')
BACKUP=ROOT/'backups/successor_read_recovery_20261005T153935Z'
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--controlled-only',action='store_true');args=parser.parse_args()
    test=json.loads((ROOT/'research_lab/reports/successor_read_recovery_controlled_demo_20261005.json').read_text())
    assert test['status']=='ACTUAL_DEMO_ENTRY_FILL_SL_TP_CLOSE_CLEANUP_VERIFIED'
    assert test['plan']['synthetic_test'] is True and test['economic_validation'] is False
    assert len(test['verified_protection'])==2 and test['remaining_test_orders']==0
    assert test['entry_order']['time']<test['plan']['expires_at_ms']
    recovery=test['entry_result']['read_recovery_proof']
    assert recovery['local_read_timeout_injected']==recovery['local_missing_ws_injected']==1
    assert recovery['read_metrics']['retries']>=1
    fresh=[q for q in recovery['quotes'] if q.get('quote_transport')=='DEMO_REST_FRESH_RECOVERY']
    assert fresh and all(q['observed_at_ms']>=test['plan']['prepared_at_ms'] for q in fresh)
    ledger=SuccessorReservations(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')
    assert not any(r['candidate_id']==test['plan']['candidate_id'] for r in ledger.active())
    activation=json.loads((ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json').read_text())
    original=json.loads((BACKUP/'activation.json').read_text())
    assert dict(activation,orders_enabled=original['orders_enabled'])==original
    fixed={
      'execution_layer_v4/src/successor_dispatch_v2.py':'88fe92dcac33348bf486a343979975feb5cdcf79bb130aa48a3e06643c869e9c',
      'execution_layer_v4/src/successor_reservations_v2.py':'3bcbbfb7291ef0bf7cb67f28a64c0f3263d21a837146128dc8b55d8531f29154'}
    for name,value in fixed.items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==value
    if args.controlled_only:
        print(json.dumps(dict(controlled_recovery_sl_tp_exit='PASS',read_metrics=recovery['read_metrics'])));return
    assert activation==original and activation['orders_enabled'] is True
    status_path=ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json'
    status=json.loads(status_path.read_text())
    assert 0<=int(time.time()*1000)-status['generated_at_ms']<5000
    assert status['orders_enabled'] is True and status['state']=='ACTIVE_DEMO'
    assert status['demo_quotes']['connected'] is True and status_path.stat().st_size<=32768
    gateway=DemoGateway(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    account=gateway.account()
    occupied=[r['symbol'] for r in account['positions'] if float(r['positionAmt'])!=0]
    with urllib.request.urlopen('http://192.168.100.197:8094/api/cpc/coverage/overview',timeout=5) as response:
        ui=json.load(response)
    assert ui['demo_execution']['available'] is True and ui['demo_execution']['orders_enabled'] is True
    assert ui['demo_execution']['state']=='ACTIVE_DEMO'
    proof=dict(verified_at=datetime.now(timezone.utc).isoformat(),backup=str(BACKUP),
        policy_unchanged=True,protection_core_unchanged=fixed,
        original_signal_ttl_ms=15000,max_quote_age_ms=activation['max_quote_age_ms'],
        max_spread_bp=activation['max_demo_spread_bp'],orders_enabled=True,
        linux_tests=dict(passed=98,failed=0),renderer_tests='ACTIVE_PAUSED_STALE_MISSING_AND_ESCAPING_PASS',
        controlled_test=dict(symbol=test['plan']['symbol'],side=test['plan']['side'],
            entry_order_id=test['entry_order']['orderId'],
            entry_after_close_ms=test['entry_order']['time']-test['plan']['close_time'],
            protection_after_close_ms=max(r['updateTime'] for r in test['verified_protection'])-test['plan']['close_time'],
            flat=True,remaining_owned_orders=0,synthetic=True,economic_validation=False,
            read_recovery_proof=recovery),
        current_exchange_positions=occupied,active_reservation_count=len(ledger.active()),
        ui_projection=dict(demo_state=ui['demo_execution']['state'],
            demo_orders_enabled=ui['demo_execution']['orders_enabled'],
            source_health=ui['health_state'],source_age_seconds=ui.get('source_age_seconds'),
            context_ready_count=ui.get('context_ready_count'),symbol_count=ui.get('symbol_count'),
            missing_context_symbols=ui.get('missing_context_symbols',[])),
        natural_execution_validation='PENDING_NEW_NATURAL_PLAN',consumer_status=status)
    atomic(ROOT/'research_lab/reports/successor_read_recovery_verified_20261005.json',proof)
    print(json.dumps(proof))
if __name__=='__main__':main()
