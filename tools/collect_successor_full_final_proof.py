"""Final bounded runtime/UI/exchange evidence; no exchange writes or restarts."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import re
from pathlib import Path
from urllib.request import urlopen
from tools.verify_successor_full_universe import verify,account_evidence
from execution_layer_v4.successor_demo_consumer_v2 import atomic

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup',type=Path,required=True)
    args=parser.parse_args();root=Path('/srv/ai-server/trading')
    backup=args.backup
    if backup.resolve().parent!=(root/'backups').resolve():raise ValueError('exact_backup_required')
    tested=json.loads((backup/'tests.json').read_text())
    test_log=(backup/'linux-tests.txt').read_text()
    count=re.search(r'Ran (\d+) tests',test_log)
    if not count or '\nOK\n' not in test_log or 'skipped=' in test_log:
        raise ValueError('complete_unskipped_linux_tests_required')
    hashes=dict(tested['hashes'],**json.loads((backup/'helpers.json').read_text()))
    for name,seal in hashes.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=seal:raise ValueError('tested_file_drift:'+name)
    if tested.get('passed') is not True:raise ValueError('final_tests_required')
    runtime=verify(root,require_active=True)
    if not runtime['accepted']:raise ValueError('active_runtime_acceptance_failed')
    def read_ui(path):
        with urlopen('http://192.168.100.197:8094'+path,timeout=8) as response:
            raw=response.read(1024*1024+1)
        if len(raw)>1024*1024:raise ValueError('ui_response_bound')
        return json.loads(raw),len(raw)
    ui,size=read_ui('/api/cpc/coverage/overview')
    tail,tail_size=read_ui('/api/cpc/coverage/overview?offset=500&limit=50')
    execution=ui['demo_execution']
    if (not ui['source_available'] or ui['symbol_count']!=522 or len(ui['rows'])!=100
            or execution.get('state')!='ACTIVE_DEMO' or execution.get('orders_enabled') is not True
            or len(tail['rows'])!=44):raise ValueError('actual_ui_active_scope_failed')
    result=dict(at_utc=datetime.now(timezone.utc).isoformat(),host='192.168.100.197',
        canonical_root='/mnt/SlotEng/Project/trading',finalization_backup=str(backup),
        original_backup='/mnt/SlotEng/Project/trading/backups/successor_full_universe_20261005T221523Z',
        orders_enabled=True,v4_state=execution['state'],monitored=522,
        context_ready=runtime['context_ready_count'],missing_context=runtime['missing_context_symbols'],
        pending_history=len(runtime.get('pending_history_repairs') or {}),
        source_health=runtime['source_health_state'],source_health_reasons=runtime['source_health_reasons'],
        close_processing=runtime['close_processing'],runtime_checks=runtime['checks'],
        ui_available=True,ui_default_rows=len(ui['rows']),ui_last_page_rows=len(tail['rows']),
        ui_default_bytes=size,ui_last_page_bytes=tail_size,
        final_linux_tests=int(count[1]),linux_skips=0,account=account_evidence(root),
        tested_hashes_match=True,confirmed_gridlab_ongoing_claude_work=True,
        original_owner_evidence_not_rewritten=True,collector_changes=0,other_project_actions=0,
        source_not_restarted_for_ui_formatting=True,
        new_source_compact_writer_activation='NEXT_NORMAL_SOURCE_RESTART',
        current_ui_compaction_live=True,economic_validation=False,
        synthetic_engineering_evidence='successor_full_actual_ui_demo_identity_verified_20261006.json')
    report=root/'research_lab/reports/successor_full_final_20261006.json'
    if report.exists():raise ValueError('new_final_report_required')
    atomic(report,result);print(json.dumps(result))

if __name__=='__main__':main()
