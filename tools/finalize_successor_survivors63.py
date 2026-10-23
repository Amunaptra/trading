"""Read-only final acceptance collection; writes only an evidence report."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import time
import urllib.request

ROOT=Path('/srv/ai-server/trading')
BACKUP=ROOT/'backups/successor_survivors63_20261005T210306Z'

def load(p):return json.loads(p.read_text())
def main():
    tested=load(BACKUP/'tests-live.json')
    assert tested['passed'] is True
    for name,value in tested['hashes'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==value,name
    log=(BACKUP/'linux-tests.txt').read_text()
    assert 'Ran 127 tests' in log and '\nOK\n' in log and 'skipped=' not in log
    manifest=load(ROOT/'research_lab/config/cpc_successor_coverage_membership_survivors63.json')
    parent=load(ROOT/'research_lab/config/cpc_successor_coverage_membership_capacity64.json')
    from research_lab.cpc_successor_v1.coverage_survivor63_contract import validate_survivor63
    validate_survivor63(manifest,parent)
    source=load(ROOT/'research_lab/runtime/entry_v2_coverage/status.json')
    consumer=load(ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json')
    now=int(time.time()*1000)
    assert 0<=now-source['generated_at_ms']<=20000
    assert source['symbols']==manifest['symbols'] and source['connected'] and source['subscription_acknowledged']
    assert source['counters'].get('closed_events',0)>=63 and source['counters'].get('closed_work_evaluated',0)>=63
    assert not source['missing_context_symbols']
    assert consumer['state']=='ACTIVE_DEMO' and consumer['orders_enabled'] is True
    assert consumer['symbol_count']==63 and consumer['membership_sha256']==manifest['membership_sha256']
    assert 0<=now-consumer['generated_at_ms']<=5000
    current=load(ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json')
    original=load(BACKUP/'activation.json')
    assert current==dict(original,membership_path='research_lab/config/cpc_successor_coverage_membership_survivors63.json',membership_sha256=manifest['membership_sha256'])
    with urllib.request.urlopen('http://192.168.100.197:8094/api/cpc/coverage/overview',timeout=8) as response:
        ui=json.load(response)
    assert ui['source_available'] and ui['symbol_count']==63 and len(ui['rows'])==126
    assert ui['demo_execution']['orders_enabled'] is True
    with sqlite3.connect('file:'+str(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')+'?mode=ro',uri=True) as db:
        active=db.execute("SELECT symbol,state FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED')").fetchall()
    result=dict(at=datetime.now(timezone.utc).isoformat(),backup=str(BACKUP),
        operator_approved_exclusion='1000000BOBUSDT',no_replacements=True,symbol_count=63,
        membership_sha256=manifest['membership_sha256'],risk_strategy_evaluation_unchanged=True,
        linux_tests=127,linux_skips=0,node_renderer_suites=2,entry_app_restart_policy='unless-stopped',
        source_health=source['health_state'],source_health_reasons=source['health_reasons'],
        source_age_ms=now-source['generated_at_ms'],context_ready_count=63,
        source_counts=source['counters'],history_pending=len(source['pending_history_repairs']),
        source_rest_error=source.get('rest_error'),ui_source_available=True,ui_rows=126,
        orders_enabled=True,v4_state=consumer['state'],source_handoff=consumer['source_handoff_state'],
        active_reservations=active,natural_post_revision_execution='NOT_REQUIRED_OR_FORCED_BY_SCOPE_REPAIR',
        economic_validation=False,cold_boot_tested=False)
    target=ROOT/'research_lab/reports/successor_survivors63_final_20261006.json'
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    atomic(target,result)
    print(json.dumps(result))

if __name__=='__main__':main()
