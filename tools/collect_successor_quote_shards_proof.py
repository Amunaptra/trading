"""Seal quote repair proof; no orders or execution policy changes."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re
from urllib.request import urlopen


def main():
    root=Path('/srv/ai-server/trading')
    backup=root/'backups/successor_quote_shards_20261006T110527Z'
    tests=json.loads((backup/'tests.json').read_text())
    if not tests['passed']:raise ValueError('tests_not_passed')
    for name,expected in tests['hashes'].items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=expected:raise ValueError('tested_code_drift:'+name)
    runtime=json.loads((root/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
    original=json.loads((backup/'activation.json').read_text())
    activation=json.loads((root/'execution_layer_v4/config/successor_demo_activation_v2.json').read_text())
    if activation!=original:raise ValueError('activation_policy_drift')
    with urlopen('http://192.168.100.197:8094/api/cpc/coverage/overview',timeout=8) as r:ui=json.loads(r.read(1048577))
    q=runtime['demo_quotes']
    if (runtime['state']!='ACTIVE_DEMO' or not runtime['orders_enabled']
            or q.get('connection_count')!=16 or q.get('connected_connection_count')!=16
            or q['symbol_count']!=456 or q['fresh_symbol_count']==0
            or ui['demo_execution']['state']!='ACTIVE_DEMO'):raise ValueError('live_runtime_ui_proof_failed')
    from tools.verify_successor_full_universe import account_evidence
    account=account_evidence(root)
    result=dict(at_utc=datetime.now(timezone.utc).isoformat(),host='192.168.100.197',
        root='/mnt/SlotEng/Project/trading',backup=str(backup),
        test_count=int(re.search(r'Ran (\d+) tests',(backup/'linux-tests.txt').read_text())[1]),
        tested_hashes_match=True,activation_restored_exact=True,source_available=ui['source_available'],
        public_scope=runtime['symbol_count'],demo_quotes=q,consumer_state=runtime['state'],account=account,
        stop_tp_policy_changed=False,overall_goal_complete=False,
        remaining=['extended quote stability observation','protected post-change natural/E2E execution',
                   'TP limit-price capability/partial-fill/stop-race acceptance before policy change'])
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    report=root/'research_lab/reports'/('successor_quote_shards_proof_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    atomic(report,result);print(json.dumps(dict(report=str(report),public_scope=result['public_scope'],
        connections=q['connection_count'],fresh=q['fresh_symbol_count'],reconnects=q['reconnects'],
        tests=result['test_count'],state=runtime['state'],account_position_count=account['account_positions_count'])))


if __name__=='__main__':main()
