"""Exact tested volume metadata cutover. Only Public feed may restart.

No ledger/position/history restoration and no financial rule changes.
Use observe after a refresh timeout: a timeout never permits a second restart.
"""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
import subprocess
import time

from tools.deploy_successor_public_shards import (
    ROOT,CROOT,FEED,MANAGER,POLICY,BOUNDARY,load,sha,atomic,replace,command,child)

STAGE=Path('/tmp/successor_semantic_contract_stage')
SOURCE=('research_lab/cpc_successor_v1/public_5m_feed_v2.py',
    'research_lab/cpc_successor_v1/entry_admission_v2.py',
    'research_lab/cpc_successor_v1/bar_volume_v3.py')
COLLECTOR='tools/collect_successor_exit_integration_proof.py'
BASELINE={SOURCE[0]:'cd07c186b2171c7823fb6c4434dee7f3a8a1e31457ebb814a1477876fa96be4c',
    SOURCE[1]:'dc9c2aed721e8632c8c43c9b819ac9a011698a61d5d68fff832b0ae8e0c3ef62',
    COLLECTOR:'c2be6dc26bc5ed85b47de98fd65a95cbd2b035cfa94de387d54739cb08bfcfbc'}
EXPECTED={SOURCE[0]:'05e80004e7b9f074f939a65d7486bd4bd0a771828b18357259b44e213284f63a',
    SOURCE[1]:'7436fa0ede9797145c870e6b72c22a244e3812ef06fd38cf4d26e0cacc80e4e0',
    SOURCE[2]:'8a05179f3d3780e1a693eeb42bf0d9fb9ac07a48a4ef3085355b513d184126d8'}
EXTRA_BOUNDARY=('execution_layer_v4/profit_lock_mirror_once.py',
    'execution_layer_v4/protect_position_once.py','execution_layer_v4/submit_entry_once.py',
    'execution_layer_v4/src/successor_v4_intent_v2.py',
    'research_lab/cpc_successor_v1/entry_window_v2.py',
    'research_lab/cpc_successor_v1/signal_plan_v2.py',
    'research_lab/cpc_successor_v1/five_minute_source_v2.py',
    'research_lab/cpc_successor_v1/run_coverage_feed_v2.py')
MODULES=['research_lab.cpc_successor_v1.tests.test_public_5m_feed_v2',
    'research_lab.cpc_successor_v1.tests.test_five_minute_source_v2',
    'research_lab.cpc_successor_v1.tests.test_entry_admission_v2',
    'research_lab.cpc_successor_v1.tests.test_history_checkpoint_v2',
    'research_lab.cpc_successor_v1.tests.test_history_checkpoint_worker_v2',
    'research_lab.cpc_successor_v1.tests.test_full_universe_core',
    'research_lab.cpc_successor_v1.tests.test_public_socket_shards_v2',
    'research_lab.cpc_successor_v1.tests.test_coverage_worker_v2']


def test_command(args,count,log):
    result=subprocess.run(args,capture_output=True,text=True,timeout=150)
    text=result.stdout+result.stderr
    log.write_text(text)
    matched=re.search(r'Ran (\d+) tests',text)
    if result.returncode or not matched or int(matched[1])!=count or 'skipped=' in text:
        raise ValueError('exact_test_count_failed:'+str(count))


def install():
    stage=load(ROOT/'research_lab/reports/successor_volume_retention_stage_20261010_v1.json')
    if not (stage.get('passed') is True and stage.get('tests')==125 and stage.get('skips')==0
        and stage.get('candidate_hashes')==EXPECTED
        and stage.get('native_preimages')=={name:BASELINE[name] for name in SOURCE[:2]}
        and stage.get('financial_rules_changed') is False
        and stage.get('deployment_state')=='STAGING_ONLY'):
        raise ValueError('exact_volume_stage_proof_required')
    if (any(sha(ROOT/name)!=value for name,value in BASELINE.items())
        or (ROOT/SOURCE[2]).exists()
        or any(sha(STAGE/name)!=value for name,value in EXPECTED.items())):
        raise ValueError('volume_source_or_stage_drift')
    backup=ROOT/'backups'/('successor_volume_retention_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(mode=0o700)
    # Stage collector regression tests run before pausing entries or installing anything.
    test_command(['sudo','docker','exec','-w',str(STAGE),'ix-trading-v4-sync-1',
        'python','-m','unittest','tools.test_successor_volume_seal'],52,backup/'seal-stage-tests.txt')
    atomic(backup/'activation.json',load(ROOT/POLICY))
    boundary={name:sha(ROOT/name) for name in (*BOUNDARY,*EXTRA_BOUNDARY)}
    originals=dict(BASELINE)
    installed={**EXPECTED,COLLECTOR:sha(STAGE/'tmp/successor_volume_contract'/Path(COLLECTOR).name)}
    for name in originals:
        saved=backup/name;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,saved)
    atomic(backup/'staging-proof.json',stage)
    atomic(backup/'install-intent.json',dict(original_hashes=originals,installed_hashes=installed,
        boundary_hashes=boundary,new_files=[SOURCE[2]]))
    print(child('pause',backup),flush=True)
    try:
        # Recheck immediately after locked pause; unrelated concurrent edits are never overwritten.
        if any(sha(ROOT/name)!=value for name,value in originals.items()):
            raise ValueError('volume_concurrent_source_drift')
        for name in SOURCE:replace(STAGE/name,ROOT/name)
        replace(STAGE/'tmp/successor_volume_contract'/Path(COLLECTOR).name,ROOT/COLLECTOR)
        test_command(['sudo','docker','exec','-w',str(CROOT),MANAGER,
            'python','-m','unittest',*MODULES],81,backup/'installed-tests.txt')
        if any(sha(ROOT/name)!=value for name,value in boundary.items()):
            raise ValueError('volume_financial_or_policy_boundary_drift')
        atomic(backup/'proof.json',dict(passed=True,tests=81,skips=0,
            original_hashes={name:BASELINE[name] for name in SOURCE[:2]},installed_hashes=EXPECTED,
            boundary_hashes=boundary,collector_hash=installed[COLLECTOR],seal_tests=52,
            price_evidence_unchanged=True,financial_sources_unchanged=True,
            no_cached_close_admission=True,entry_ttl_unchanged_ms=15000,exchange_writes_by_tool=0))
    except BaseException:
        rollback_files(backup)
        print('Original source restored without feed restart. Entries paused until restore readiness check.',flush=True)
        raise
    print(str(backup),flush=True)


def rollback_files(backup):
    intent=load(backup/'install-intent.json')
    for name,value in intent['original_hashes'].items():
        if sha(backup/name)!=value:raise ValueError('volume_rollback_backup_corrupt')
    for name,value in intent['original_hashes'].items():
        current=sha(ROOT/name)
        if current not in (value,intent['installed_hashes'][name]):
            raise ValueError('volume_rollback_concurrent_edit')
    for name in intent['new_files']:
        if (ROOT/name).exists() and sha(ROOT/name)!=intent['installed_hashes'][name]:
            raise ValueError('volume_new_file_drift')
    for name in intent['original_hashes']:replace(backup/name,ROOT/name)
    for name in intent['new_files']:
        if (ROOT/name).exists():
            saved=backup/'inactive-new'/name;saved.parent.mkdir(parents=True,exist_ok=True)
            (ROOT/name).rename(saved)
    if (backup/'proof.json').exists():
        (backup/'proof.json').rename(backup/'rolled-back-proof.json')


def observe(backup):
    started=load(backup/'restart-intent.json')['started_at_ms']
    deadline=time.monotonic()+55
    while time.monotonic()<deadline:
        source=load(ROOT/'research_lab/runtime/entry_v2_coverage/status.json')
        shards=source.get('public_socket_shards') or {}
        if (source.get('started_at_ms',0)>=started
            and 0<=int(time.time()*1000)-source.get('generated_at_ms',0)<=20000
            and source.get('connected') and source.get('subscription_acknowledged')
            and shards.get('connection_count',0)>0
            and shards.get('acknowledged_count')==shards['connection_count']):
            print(child('restore',backup),flush=True)
            atomic(backup/'refresh.json',dict(source_only_container=FEED,
                source_started_at_ms=source['started_at_ms'],
                original_policy_restored=load(ROOT/POLICY)==load(backup/'activation.json'),
                history_checkpoint=source.get('history_checkpoint'),
                public_socket_shards=shards,other_services_not_restarted=True,
                exchange_writes_by_tool=0,volume_receipt_observation_pending=True))
            print('Source refreshed; first closed volume receipt still requires observation.',flush=True)
            return
        time.sleep(.5)
    raise ValueError('volume_source_not_ready_entries_paused_use_observe_not_refresh')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=('install','refresh','observe','rollback'))
    parser.add_argument('--backup',type=Path)
    args=parser.parse_args()
    if args.mode=='install':install();return
    backup=args.backup
    if backup is None or backup.resolve().parent!=ROOT/'backups':raise ValueError('exact_volume_backup_required')
    if args.mode=='observe':observe(backup);return
    intent=load(backup/'install-intent.json')
    if any(sha(ROOT/name)!=value for name,value in intent['boundary_hashes'].items()):
        raise ValueError('volume_protected_boundary_drift')
    # Pausing is idempotent under the existing financial writer lock.
    print(child('pause',backup),flush=True)
    if args.mode=='rollback':
        if (backup/'rollback-restart-intent.json').exists():raise ValueError('rollback_restart_already_requested_use_observe')
        rollback_files(backup)
    else:
        if (backup/'restart-intent.json').exists():raise ValueError('volume_restart_already_requested_use_observe')
        if any(sha(ROOT/name)!=value for name,value in intent['installed_hashes'].items()):
            raise ValueError('volume_installed_source_drift')
    atomic(backup/'restart-intent.json',dict(started_at_ms=int(time.time()*1000),container=FEED))
    if args.mode=='rollback':
        atomic(backup/'rollback-restart-intent.json',load(backup/'restart-intent.json'))
    command('sudo','docker','restart','--time','30',FEED)
    observe(backup)


if __name__=='__main__':main()
