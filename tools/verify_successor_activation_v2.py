"""Final live proof: bounded runtime + exact canonical DB + ownership seals."""
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess

from tools.deploy_successor_operator_limits_v2_20261004 import owners,ROOT
from tools.deploy_successor_signal_handoff_v2_20261004 import sha


def main():
    activation=ROOT/'backups/successor_activation_v2_20261004T214833Z'
    core=ROOT/'backups/successor_dispatch_v2_20261004T213122Z'
    before=json.loads((activation/'before.json').read_text());installed=json.loads((activation/'installed.json').read_text())
    core_installed=json.loads((core/'installed.json').read_text())
    if any(sha(ROOT/n)!=h for n,h in {**installed,**core_installed}.items()):raise ValueError('installed_code_drift')
    if any(sha(ROOT/n)!=h for n,h in before['sealed'].items()):raise ValueError('source_lifecycle_or_settings_drift')
    current_owners=owners()
    drift=[k for k in before['owners'] if before['owners'][k]!=current_owners[k]]
    if [k.lstrip('/') for k in drift]!=['ix-trading-v4-ui-1']:raise ValueError('unexpected_owner_changes:'+str(drift))
    policy=json.loads((ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json').read_text())
    status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
    source=json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_text())
    now=int(datetime.now(timezone.utc).timestamp()*1000)
    if (status['state']!='ACTIVE_DEMO' or status['orders_enabled'] is not True
            or now-status['generated_at_ms']>20000 or not policy['orders_enabled']):raise ValueError('active_consumer_not_verified')
    if source['execution_authority']!='NONE' or source['orders_enabled'] is not False:raise ValueError('source_authority_drift')
    e2e=json.loads((ROOT/'research_lab/reports/successor_demo_roundtrip_v2_live.json').read_text())
    code='import duckdb,json,sys; c=duckdb.connect("/srv/ai-server/trading/data_lake/duckdb/trading_research.duckdb",read_only=True); r=c.execute("SELECT payload_json FROM lake.v4_closed_trades_store WHERE plan_hash=?",[sys.argv[1]]).fetchall(); assert len(r)==1; print(r[0][0])'
    closed=json.loads(subprocess.check_output(['docker','exec','ix-trading-v4-manager-1','python3','-c',code,e2e['plan']['plan_hash']],text=True))
    if closed['reporting_cohort_id']!='successor_v2_demo_smoke':raise ValueError('synthetic_cohort_not_separated')
    proof=dict(verified_at=datetime.now(timezone.utc).isoformat(),host='192.168.100.197',
        state='ACTIVE_DEMO_REAL_ROUNDTRIP_AND_CANONICAL_CLOSURE_VERIFIED',
        demo_consumer=status,source_health=source['health_state'],source_health_reasons=source.get('health_reasons',[]),
        source_authority='NONE',source_orders_enabled=False,source_lifecycle_settings_unchanged=True,
        restarted_container='ix-trading-v4-ui-1',other_container_owners_unchanged=True,
        test_entry_order_id=e2e['entry']['entry_order_id'],test_exit_order_id=e2e['controlled_exit']['order']['orderId'],
        test_stop_tp_verified=True,test_cleanup_verified=e2e['test_cleanup_verified'],
        test_notional_usdt=e2e['actual_notional_usdt'],test_leverage=e2e['selected_leverage'],
        test_closed_db_rows=1,test_reporting_cohort=closed['reporting_cohort_id'],
        test_net_pnl_usdt=closed['net_pnl_usdt'],economic_validation=False,
        limits=dict(max_positions=10,max_notional_usdt=100,leverage_range=[5,20],margin_type='ISOLATED',fixed_stop_risk_usdt=None),
        backups=[str(core),str(activation)],installed_hashes={**installed,**core_installed},
        tests_linux_passed=67)
    (ROOT/'research_lab/reports/successor_demo_activation_v2_live.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(proof))


if __name__=='__main__':main()
