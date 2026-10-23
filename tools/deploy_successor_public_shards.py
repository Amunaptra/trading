"""Source-only cutover. V4 management stays up; only the Public feed restarts.

Pause/restore use the existing V4 write lock. Never restore financial history.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
CROOT=Path('/srv/ai-server/trading')
STAGE=Path('/tmp/successor_public_shards_stage')
FEED='ix-trading-entry-v2-feed-1'
MANAGER='ix-trading-v4-manager-1'
POLICY='execution_layer_v4/config/successor_demo_activation_v2.json'
FILES=('research_lab/cpc_successor_v1/run_coverage_feed_v2.py',
       'research_lab/cpc_successor_v1/public_socket_shards_v2.py',
       'research_lab/cpc_successor_v1/tests/test_full_universe_core.py',
       'research_lab/cpc_successor_v1/tests/test_public_socket_shards_v2.py')
BOUNDARY=('execution_layer_v4/config/settings.json',
          'execution_layer_v4/successor_demo_consumer_v2.py',
          'execution_layer_v4/successor_demo_gateway_v2.py',
          'execution_layer_v4/src/successor_dispatch_v2.py',
          'research_lab/config/cpc_successor_entry_window_v2.json',
          'research_lab/config/cpc_successor_coverage_feed_v2.json',
          'research_lab/config/cpc_successor_coverage_resources_full_universe.json',
          'research_lab/config/cpc_successor_coverage_membership_full_universe.json')


def load(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic(path,value):
    pending=path.with_suffix('.source-pending')
    pending.write_text(json.dumps(value,indent=2))
    pending.chmod(0o600)
    pending.replace(path)


def replace(source,target):
    pending=target.with_suffix('.source-code-pending')
    shutil.copy2(source,pending)
    pending.chmod(target.stat().st_mode&0o777 if target.exists() else 0o644)
    pending.replace(target)


def command(*args):
    return subprocess.check_output(args,text=True).strip()


def container_action(mode,backup):
    from tools.repair_successor_velvet_incident import maintenance_lock
    from execution_layer_v4.successor_demo_consumer_v2 import atomic as policy_atomic
    original=load(backup/'activation.json')
    expected=dict(original,orders_enabled=False)
    with maintenance_lock():
        current=load(ROOT/POLICY)
        if current not in (original,expected):
            raise ValueError('activation_concurrent_change')
        if mode=='restore':
            source=load(ROOT/'research_lab/runtime/entry_v2_coverage/status.json')
            if (not source.get('connected') or not source.get('subscription_acknowledged')
                    or not 0<=int(time.time()*1000)-source['generated_at_ms']<=20000):
                raise ValueError('source_not_ready_keep_entries_paused')
            policy_atomic(ROOT/POLICY,original)
        elif mode=='pause':
            policy_atomic(ROOT/POLICY,expected)
        else:
            raise ValueError('unsupported_container_action')
    print(json.dumps(dict(mode=mode,orders_enabled=load(ROOT/POLICY)['orders_enabled'])))


def child(mode,backup):
    return command('sudo','docker','exec','-w',str(CROOT),MANAGER,'python',
        '-m','tools.deploy_successor_public_shards',mode,'--container',
        '--backup',str(CROOT/'backups'/backup.name))


def main():
    global ROOT
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=('install','refresh','rollback','pause','restore'))
    parser.add_argument('--proof',type=Path)
    parser.add_argument('--backup',type=Path)
    parser.add_argument('--container',action='store_true')
    args=parser.parse_args()
    if args.container:
        ROOT=CROOT
        if args.backup is None or args.backup.resolve().parent!=ROOT/'backups':
            raise ValueError('exact_backup_required')
        container_action(args.mode,args.backup)
        return
    if args.mode=='install':
        proof=load(args.proof)
        originals={FILES[0]:'77e94e2d250f6e2dbd22271fb264bc306a7ebb24fb336151b43035fc0aaf90db',
                   FILES[2]:'20ab32361860d55d474794fa99fc7f298484883c4330adbeceddc7995a4defa0'}
        if (proof.get('passed') is not True or proof.get('tests')!=363 or proof.get('skips')!=0
                or proof.get('baseline')!=originals or set(proof.get('hashes',{}))!=set(FILES)
                or any(sha(ROOT/name)!=value for name,value in originals.items())
                or any((ROOT/name).exists() for name in (FILES[1],FILES[3]))
                or any(sha(STAGE/Path(name).name)!=proof['hashes'][name] for name in FILES)):
            raise ValueError('exact_source_stage_and_preimages_required')
        backup=ROOT/'backups'/('successor_public_shards_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir(mode=0o700)
        atomic(backup/'activation.json',load(ROOT/POLICY))
        boundary={name:sha(ROOT/name) for name in BOUNDARY}
        for name in originals:
            saved=backup/name;saved.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(ROOT/name,saved)
        shutil.copy2(args.proof,backup/'staging-proof.json')
        print(child('pause',backup),flush=True)
        try:
            for name in FILES:replace(STAGE/Path(name).name,ROOT/name)
            modules=['research_lab.cpc_successor_v1.tests.test_full_universe_core',
                     'research_lab.cpc_successor_v1.tests.test_public_socket_shards_v2']
            result=subprocess.run(['sudo','docker','exec','-w',str(CROOT),MANAGER,
                'python','-m','unittest',*modules],capture_output=True,text=True,timeout=120)
            log=result.stdout+result.stderr;(backup/'tests.txt').write_text(log)
            count=re.search(r'Ran (\d+) tests',log)
            if result.returncode or not count or int(count[1])!=21 or 'skipped=' in log:
                raise ValueError('installed_exact_21_tests_required')
            if any(sha(ROOT/name)!=value for name,value in boundary.items()):
                raise ValueError('protected_financial_or_policy_boundary_drift')
            atomic(backup/'proof.json',dict(passed=True,tests=21,skips=0,
                original_hashes=originals,installed_hashes=proof['hashes'],boundary_hashes=boundary,
                exchange_writes=0,full_universe_retained=True,entry_ttl_unchanged_ms=15000,
                history_truth_unchanged=True,financial_sources_unchanged=True))
        except BaseException:
            for name in originals:replace(backup/name,ROOT/name)
            for name in (FILES[1],FILES[3]):
                if (ROOT/name).exists():
                    inactive=backup/'inactive-new'/name
                    inactive.parent.mkdir(parents=True,exist_ok=True)
                    (ROOT/name).rename(inactive)
            # The running old owner is not restarted; recoverable artifacts retained.
            print('Install failed; original source restored. Entries remain paused; restore requires source readiness.',flush=True)
            raise
        print(json.dumps(dict(backup=str(backup),installed_tests=21,source_refreshed=False)),flush=True)
        return
    backup=args.backup
    if backup is None or backup.resolve().parent!=ROOT/'backups':
        raise ValueError('exact_source_backup_required')
    if args.mode in ('pause','restore'):
        print(child(args.mode,backup));return
    proof=load(backup/'proof.json')
    if (proof.get('passed') is not True or proof.get('tests')!=21 or proof.get('skips')!=0
            or set(proof.get('installed_hashes',{}))!=set(FILES)
            or set(proof.get('original_hashes',{}))!={FILES[0],FILES[2]}
            or set(proof.get('boundary_hashes',{}))!=set(BOUNDARY)):
        raise ValueError('exact_installed_source_proof_required')
    if any(sha(ROOT/name)!=value for name,value in proof['installed_hashes'].items()):
        raise ValueError('source_installed_hash_drift')
    if any(sha(ROOT/name)!=value for name,value in proof['boundary_hashes'].items()):
        raise ValueError('financial_or_policy_boundary_drift')
    print(child('pause',backup),flush=True)
    if args.mode=='rollback':
        for name,value in proof['original_hashes'].items():
            if sha(backup/name)!=value:raise ValueError('rollback_preimage_corrupt')
        for name in proof['original_hashes']:replace(backup/name,ROOT/name)
        (backup/'proof.json').rename(backup/'rolled-back-proof.json')
    restart_started_ms=int(time.time()*1000)
    command('sudo','docker','restart','--time','30',FEED)
    deadline=time.monotonic()+65
    while time.monotonic()<deadline:
        source=load(ROOT/'research_lab/runtime/entry_v2_coverage/status.json')
        shards=source.get('public_socket_shards') or {}
        if (source.get('started_at_ms',0)>=restart_started_ms
                and 0<=int(time.time()*1000)-source['generated_at_ms']<=20000
                and source.get('connected') and source.get('subscription_acknowledged')
                and (args.mode=='rollback' or shards.get('acknowledged_count')==shards.get('connection_count',-1))):
            print(child('restore',backup),flush=True)
            atomic(backup/'refresh.json',dict(source_only_container=FEED,
                public_socket_shards=shards,original_policy_restored=load(ROOT/POLICY)==load(backup/'activation.json'),
                exchange_writes=0,other_services_not_restarted=True,history_warming_expected=True))
            print(json.dumps(dict(refreshed=FEED,connections=shards.get('connection_count'),
                backup=str(backup),original_policy_restored=True)),flush=True)
            return
        time.sleep(.5)
    raise ValueError('source_not_ready_entries_remain_paused_no_automatic_restart')


if __name__=='__main__':main()
