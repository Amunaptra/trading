"""Source-only tested warm-cache cutover, with existing locked V4 activation.

Never restores ledger/positions/audit/DB. The optional history cache is not
financial authority; rollback leaves it inert for the preceding source owner.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
import time

from tools.deploy_successor_public_shards import (
    ROOT, CROOT, FEED, MANAGER, POLICY, BOUNDARY, load, sha, atomic, replace, command,
    child as activation)

STAGE=Path('/tmp/successor_history_checkpoint_stage')
FILES=('research_lab/cpc_successor_v1/entry_admission_v2.py',
       'research_lab/cpc_successor_v1/run_coverage_feed_v2.py',
       'research_lab/cpc_successor_v1/history_checkpoint_v2.py',
       'research_lab/cpc_successor_v1/tests/test_history_checkpoint_v2.py',
       'research_lab/cpc_successor_v1/tests/test_history_checkpoint_worker_v2.py')
ORIGINALS={FILES[0]:'ddc99e6b2b88fb9520a1d36bb8edbb05d61a50a29083bdc1058e1352e9442dba',
           FILES[1]:'d5d185ba32adfbf247b471fe15ca5611430e092005e885421bbaf640eeda9298'}
MODULES=['research_lab.cpc_successor_v1.tests.test_history_checkpoint_v2',
         'research_lab.cpc_successor_v1.tests.test_history_checkpoint_worker_v2',
         'research_lab.cpc_successor_v1.tests.test_entry_admission_v2',
         'research_lab.cpc_successor_v1.tests.test_full_universe_core',
         'research_lab.cpc_successor_v1.tests.test_public_socket_shards_v2']


def validate_stage(proof):
    if (proof.get('passed') is not True or proof.get('tests')!=381 or proof.get('skips')!=0
            or proof.get('baseline')!=ORIGINALS or set(proof.get('hashes',{}))!=set(FILES)
            or proof.get('parent_backup')!='successor_public_shards_staging_20261008T164458Z'
            or proof.get('network')!='none' or proof.get('canonical_code_changed') is not False
            or proof.get('exchange_writes')!=0
            or any(proof.get(k) is not True for k in ('original_ttl_and_receipt_clocks_unchanged',
                'no_cached_close_admission','no_extra_binance_requests'))):
        raise ValueError('exact_checkpoint_stage_required')


def validate_installed(backup):
    proof=load(backup/'proof.json')
    if (proof.get('passed') is not True or proof.get('tests')!=54 or proof.get('skips')!=0
            or proof.get('original_hashes')!=ORIGINALS
            or set(proof.get('installed_hashes',{}))!=set(FILES)
            or set(proof.get('boundary_hashes',{}))!=set(BOUNDARY)):
        raise ValueError('exact_checkpoint_installed_proof_required')
    if any(sha(ROOT/name)!=value for name,value in proof['installed_hashes'].items()):
        raise ValueError('checkpoint_installed_hash_drift')
    if any(sha(ROOT/name)!=value for name,value in proof['boundary_hashes'].items()):
        raise ValueError('checkpoint_financial_boundary_drift')
    return proof


def recover_new_files(backup):
    for name in FILES[2:]:
        if (ROOT/name).exists():
            inactive=backup/'inactive-new'/name
            inactive.parent.mkdir(parents=True,exist_ok=True)
            (ROOT/name).rename(inactive)


def refresh(backup, *, rollback=False, observe_only=False):
    proof=validate_installed(backup)
    if observe_only and rollback:
        raise ValueError('rollback_observe_only_unsupported')
    if not observe_only:
        if (backup/'restart-intent.json').exists() and not rollback:
            raise ValueError('restart_already_requested_use_observe')
        if rollback:
            for name,value in proof['original_hashes'].items():
                if sha(backup/name)!=value:raise ValueError('checkpoint_rollback_preimage_corrupt')
        print(activation('pause',backup),flush=True)
        if rollback:
            for name in proof['original_hashes']:replace(backup/name,ROOT/name)
            recover_new_files(backup)
            (backup/'proof.json').rename(backup/'rolled-back-proof.json')
        started=int(time.time()*1000)
        # Persist the one restart intent BEFORE issuing it. A timeout is not
        # authorization to issue another restart; recover with observe mode.
        atomic(backup/('rollback-restart-intent.json' if rollback else 'restart-intent.json'),
               dict(started_at_ms=started,container=FEED))
        command('sudo','docker','restart','--time','30',FEED)
    else:
        started=load(backup/'restart-intent.json')['started_at_ms']
    deadline=time.monotonic()+65
    while time.monotonic()<deadline:
        try:
            source=load(ROOT/'research_lab/runtime/entry_v2_coverage/status.json')
            shards=source.get('public_socket_shards') or {}
            checkpoint=source.get('history_checkpoint') or {}
            ready=(source.get('started_at_ms',0)>=started
                and 0<=int(time.time()*1000)-source['generated_at_ms']<=20000
                and source.get('connected') and source.get('subscription_acknowledged')
                and shards.get('acknowledged_count')==shards.get('connection_count',-1)
                and (rollback or checkpoint.get('state') in ('RESTORED','CACHE_MISS','CACHE_REJECTED')))
        except (OSError,ValueError,KeyError):
            ready=False
        if ready:
            print(activation('restore',backup),flush=True)
            original_restored=load(ROOT/POLICY)==load(backup/'activation.json')
            if not original_restored:raise ValueError('checkpoint_activation_not_restored')
            atomic(backup/('rollback-refresh.json' if rollback else 'refresh.json'),
                dict(source_only_container=FEED,source_started_at_ms=source['started_at_ms'],
                    history_checkpoint=checkpoint,public_socket_shards=shards,
                    original_policy_restored=True,exchange_writes=0,other_services_not_restarted=True))
            print(json.dumps(dict(refreshed=FEED,backup=str(backup),
                history_checkpoint=checkpoint,original_policy_restored=True)),flush=True)
            return
        time.sleep(.5)
    raise ValueError('checkpoint_source_not_ready_keep_entries_paused_use_observe_no_restart')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=('install','refresh','observe','rollback','pause','restore'))
    parser.add_argument('--proof',type=Path)
    parser.add_argument('--backup',type=Path)
    options=parser.parse_args()
    if options.mode=='install':
        if options.proof is None or options.proof.resolve().parent.parent!=ROOT/'backups':
            raise ValueError('exact_checkpoint_staging_proof_required')
        proof=load(options.proof);validate_stage(proof)
        if (any(sha(ROOT/name)!=value for name,value in ORIGINALS.items())
                or any((ROOT/name).exists() for name in FILES[2:])
                or any(sha(STAGE/Path(name).name)!=proof['hashes'][name] for name in FILES)):
            raise ValueError('checkpoint_stage_or_source_drift')
        backup=ROOT/'backups'/('successor_history_checkpoint_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir(mode=0o700)
        atomic(backup/'activation.json',load(ROOT/POLICY))
        boundary={name:sha(ROOT/name) for name in BOUNDARY}
        for name in ORIGINALS:
            saved=backup/name;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,saved)
        shutil.copy2(options.proof,backup/'staging-proof.json')
        print(activation('pause',backup),flush=True)
        try:
            for name in FILES:replace(STAGE/Path(name).name,ROOT/name)
            result=subprocess.run(['sudo','docker','exec','-w',str(CROOT),MANAGER,
                'python','-m','unittest',*MODULES],capture_output=True,text=True,timeout=180)
            log=result.stdout+result.stderr;(backup/'tests.txt').write_text(log)
            count=re.search(r'Ran (\d+) tests',log)
            if result.returncode or not count or int(count[1])!=54 or 'skipped=' in log:
                raise ValueError('installed_exact_54_checkpoint_tests_required')
            if any(sha(ROOT/name)!=value for name,value in boundary.items()):
                raise ValueError('checkpoint_protected_boundary_drift')
            atomic(backup/'proof.json',dict(passed=True,tests=54,skips=0,
                original_hashes=ORIGINALS,installed_hashes=proof['hashes'],boundary_hashes=boundary,
                exchange_writes=0,full_universe_retained=True,entry_ttl_unchanged_ms=15000,
                history_truth_unchanged=True,financial_sources_unchanged=True,
                no_cached_close_admission=True,no_extra_binance_requests=True))
        except BaseException:
            for name in ORIGINALS:replace(backup/name,ROOT/name)
            recover_new_files(backup)
            print('Install failed: original source restored, no feed restart. Restore activation only after inspection.',flush=True)
            raise
        print(json.dumps(dict(backup=str(backup),installed_tests=54,source_refreshed=False)),flush=True)
        return
    backup=options.backup
    if backup is None or backup.resolve().parent!=ROOT/'backups':
        raise ValueError('exact_checkpoint_backup_required')
    if options.mode in ('pause','restore'):
        print(activation(options.mode,backup));return
    refresh(backup,rollback=options.mode=='rollback',observe_only=options.mode=='observe')


if __name__=='__main__':main()
