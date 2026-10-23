"""Scoped capacity64 cutover: only entry App, UI, and consumer child.

No strategy/risk/global settings/protection changes; preserve live positions,
ledger and canonical history. Entry permission is paused during source warm-up.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

ROOT=Path('/mnt/SlotEng/Project/trading')
CONTAINER='/srv/ai-server/trading'
APP='trading-entry-v2'
FEED='ix-trading-entry-v2-feed-1'
UI='ix-trading-v4-ui-1'
POLICY='execution_layer_v4/config/successor_demo_activation_v2.json'
MANIFEST='research_lab/config/cpc_successor_coverage_membership_capacity64.json'
RESOURCES='research_lab/config/cpc_successor_coverage_resources_capacity64.json'
MARKET='research_lab/config/cpc_successor_market_scheduler_capacity64.json'
FILES=[MANIFEST,RESOURCES,MARKET,
    'research_lab/cpc_successor_v1/coverage_resources_v2.py',
    'research_lab/cpc_successor_v1/run_coverage_feed_v2.py',
    'research_lab/cpc_successor_v1/entry_market_scheduler_v2.py',
    'research_lab/cpc_successor_v1/entry_market_capture_v2.py',
    'research_lab/cpc_successor_v1/entry_market_capture_capacity64.py',
    'research_lab/cpc_successor_v1/signal_plan_v2.py',
    'research_lab/cpc_successor_v1/segmented_audit_v2.py',
    'research_lab/cpc_successor_v1/tests/test_coverage_capacity64.py',
    'execution_layer_v4/successor_demo_consumer_v2.py',
    'execution_layer_v4/ui/app.py','execution_layer_v4/ui/templates/index.html',
    'execution_layer_v4/tests/test_ui_coverage_overview.py',
    'tools/prepare_successor_coverage64.py','tools/probe_successor_market_capacity64.py',
    'tools/deploy_successor_coverage64.py']
SEALED=['research_lab/config/cpc_successor_entry_window_v2.json',
    'research_lab/config/cpc_successor_coverage_membership_v2_1.json',
    'research_lab/config/cpc_successor_coverage_resources_v2.json',
    'research_lab/config/cpc_successor_market_scheduler_v2.json',
    'research_lab/config/cpc_successor_coverage_feed_v2.json',
    'research_lab/config/cpc_successor_operator_limits_v2.json',
    'research_lab/cpc_successor_v1/entry_window_v2.py',
    'research_lab/cpc_successor_v1/entry_market_join_v2.py',
    'research_lab/cpc_successor_v1/causal_structure.py',
    'research_lab/cpc_successor_v1/entry_context_v2.py',
    'research_lab/cpc_successor_v1/entry_admission_v2.py',
    'research_lab/cpc_successor_v1/signal_outbox_v2.py',
    'execution_layer_v4/config/settings.json','execution_layer_v4/run_manage_once.sh',
    'execution_layer_v4/protect_position_once.py','execution_layer_v4/profit_lock_mirror_once.py',
    'execution_layer_v4/lifecycle_reconcile_once.py','execution_layer_v4/sync_closed_trades_once.py',
    'execution_layer_v4/materialize_closed_trades_duckdb.py',
    'execution_layer_v4/src/successor_dispatch_v2.py',
    'execution_layer_v4/src/successor_allocation_v2.py',
    'execution_layer_v4/src/successor_reservations_v2.py']
TESTS=['research_lab.cpc_successor_v1.tests.test_coverage_capacity64',
    'research_lab.cpc_successor_v1.tests.test_coverage_worker_v2',
    'research_lab.cpc_successor_v1.tests.test_coverage_primitives_v2',
    'research_lab.cpc_successor_v1.tests.test_signal_outbox_v2',
    'research_lab.cpc_successor_v1.tests.test_entry_market_scheduler_v2',
    'execution_layer_v4.tests.test_ui_coverage_overview',
    'execution_layer_v4.tests.test_successor_dispatch_v2',
    'execution_layer_v4.tests.test_successor_demo_binding_v2',
    'execution_layer_v4.tests.test_successor_allocation_v2',
    'execution_layer_v4.tests.test_successor_reservations_v2']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def owners():
    ids=subprocess.check_output(['docker','ps','-q'],text=True).split()
    rows=json.loads(subprocess.check_output(['docker','inspect',*ids],text=True))
    return {r['Name'].lstrip('/'):dict(started=r['State']['StartedAt'],
        restart=r['RestartCount'],oom=r['State']['OOMKilled']) for r in rows}


def call(method,*args):
    # Pass compose objects through the host's installed middleware client rather
    # than large JSON argv. Never surface compose/env or signed transport errors.
    from truenas_api_client import Client
    decoded=[json.loads(a) if isinstance(a,str) and a[:1] in ('{','[') else a for a in args]
    try:
        with Client() as client:
            return client.call(method,*decoded)
    except Exception as exc:
        raise RuntimeError('middleware_call_failed:'+method+':'+type(exc).__name__) from None


def atomic(target,value):
    pending=target.with_name(target.name+'.capacity64-pending')
    with pending.open('w') as stream:
        json.dump(value,stream,indent=2);stream.flush();os.fsync(stream.fileno())
    if target.exists():
        os.chmod(pending,target.stat().st_mode&0o777)
    pending.replace(target)


def compose64(old):
    new=deepcopy(old)
    if set(new.get('services',{}))!={'feed'}:
        raise ValueError('entry_app_service_scope_invalid')
    f=new['services']['feed']
    expected=['python3','-m','research_lab.cpc_successor_v1.run_coverage_feed_v2',
        '--root',CONTAINER,'--membership',CONTAINER+'/research_lab/config/cpc_successor_coverage_membership_v2_1.json','--run-coverage']
    if f['command']!=expected or (f.get('mem_limit'),f.get('cpus'),f.get('pids_limit'),f.get('read_only'))!=('512m',1,64,True):
        raise ValueError('entry_original_owner_or_resource_drift')
    for relative in (MANIFEST,RESOURCES,MARKET):
        f['volumes'].append(str(ROOT/relative)+':'+CONTAINER+'/'+relative+':ro')
    f['command']=['python3','-m','research_lab.cpc_successor_v1.run_coverage_feed_v2',
        '--root',CONTAINER,'--membership',CONTAINER+'/'+MANIFEST,
        '--resources',CONTAINER+'/'+RESOURCES,'--market-policy',CONTAINER+'/'+MARKET,'--run-coverage']
    f['mem_limit']='1g';f['cpus']=2
    if len({v.split(':')[1] for v in f['volumes']})!=len(f['volumes']):
        raise ValueError('entry_duplicate_mount')
    return new


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['backup','install','patch','test','activate','pause','enable','verify','rollback'])
    parser.add_argument('--backup',type=Path);parser.add_argument('--stage',type=Path)
    parser.add_argument('--files',nargs='+')
    args=parser.parse_args()
    if args.mode=='backup':
        cfg=call('app.config',APP);compose64(cfg)
        backup=ROOT/'backups'/('successor_coverage64_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir(exist_ok=False)
        atomic(backup/'app-config-before.json',cfg);os.chmod(backup/'app-config-before.json',0o600)
        before=dict(targets={n:sha(ROOT/n) for n in FILES+[POLICY]},
            sealed={n:sha(ROOT/n) for n in SEALED},owners=owners(),app_hash=sha(backup/'app-config-before.json'))
        atomic(backup/'before.json',before)
        with tarfile.open(backup/'before.tar','w') as archive:
            for n in FILES+[POLICY]:
                if (ROOT/n).is_file():archive.add(ROOT/n,arcname=n)
        shutil.copyfile(ROOT/'research_lab/runtime/entry_v2_coverage/status.json',backup/'source-before.json')
        print(json.dumps(dict(backup=str(backup))));return
    b=args.backup
    if not b or b.resolve().parent!=(ROOT/'backups').resolve():
        raise ValueError('exact_capacity64_backup_required')
    before=json.loads((b/'before.json').read_text())
    old=json.loads((b/'app-config-before.json').read_text())
    if sha(b/'app-config-before.json')!=before['app_hash'] or any(sha(ROOT/n)!=h for n,h in before['sealed'].items()):
        raise ValueError('capacity64_strategy_risk_lifecycle_or_backup_drift')
    current=owners()
    drift=[n for n in before['owners'] if current.get(n)!=before['owners'][n]]
    if any(n not in (FEED,UI) for n in drift):
        raise ValueError('capacity64_other_project_or_owner_drift:'+','.join(drift))
    installed_path=b/'installed.json'
    installed=json.loads(installed_path.read_text()) if installed_path.exists() else {}
    if args.mode=='install':
        if drift or not args.stage or not args.stage.is_dir():
            raise ValueError('capacity64_initial_owner_or_stage_drift')
        for n in FILES+[POLICY]:
            if sha(ROOT/n)!=before['targets'][n] or (n!=POLICY and not (args.stage/n).is_file()):
                raise ValueError('capacity64_concurrent_file_edit:'+n)
        # Entries pause; no position/ledger/history/protection is removed.
        policy=json.loads((ROOT/POLICY).read_text());policy.update(orders_enabled=False,mode='ENTRY_DISABLED')
        atomic(ROOT/POLICY,policy);installed[POLICY]=sha(ROOT/POLICY)
        for n in FILES:
            target=ROOT/n;target.parent.mkdir(parents=True,exist_ok=True)
            pending=target.with_name(target.name+'.capacity64-stage');shutil.copyfile(args.stage/n,pending)
            os.chmod(pending,target.stat().st_mode&0o777 if target.exists() else 0o644)
            pending.replace(target);installed[n]=sha(target)
        atomic(installed_path,installed)
        print(json.dumps(dict(installed_files=len(FILES),entries_paused=True)));return
    if any(sha(ROOT/n)!=h for n,h in installed.items()):
        raise ValueError('capacity64_installed_hash_drift')
    if args.mode=='pause':
        policy=json.loads((ROOT/POLICY).read_text());policy.update(orders_enabled=False,mode='ENTRY_DISABLED')
        atomic(ROOT/POLICY,policy);installed[POLICY]=sha(ROOT/POLICY);atomic(installed_path,installed)
        print(json.dumps(dict(entries_paused=True,protection_unchanged=True)));return
    if args.mode=='patch':
        if not args.stage or not args.files or any(n not in FILES for n in args.files):
            raise ValueError('exact_capacity64_patch_targets_required')
        for n in args.files:
            if not (args.stage/n).is_file():raise ValueError('capacity64_patch_stage_missing')
        for n in args.files:
            target=ROOT/n;pending=target.with_name(target.name+'.capacity64-stage')
            shutil.copyfile(args.stage/n,pending);os.chmod(pending,target.stat().st_mode&0o777)
            pending.replace(target);installed[n]=sha(target)
        atomic(installed_path,installed)
        print(json.dumps(dict(patched=args.files)));return
    if args.mode=='test':
        if (b/'tests.json').exists():(b/'tests.json').unlink()
        subprocess.run(['docker','exec','-w',CONTAINER,'ix-trading-v4-manager-1','python3','-m','unittest',*TESTS],check=True)
        atomic(b/'tests.json',dict(linux_passed=True,modules=TESTS,code_hashes={n:sha(ROOT/n) for n in FILES if n!='tools/deploy_successor_coverage64.py'}))
        print(json.dumps(dict(linux_tests_passed=True)));return
    if args.mode=='activate':
        if not (b/'tests.json').exists() or call('app.config',APP)!=old:
            raise ValueError('capacity64_tests_or_app_preflight_missing')
        parent=json.loads((ROOT/'research_lab/config/cpc_successor_coverage_membership_v2_1.json').read_text())
        member=json.loads((ROOT/MANIFEST).read_text())
        if (member['parent_membership_sha256']!=parent['membership_sha256']
                or member['retained_symbols']!=parent['symbols'] or len(member['symbols'])!=64
                or len(set(member['symbols']))!=64
                or member['membership_sha256']!=hashlib.sha256(json.dumps({k:v for k,v in member.items() if k!='membership_sha256'},sort_keys=True).encode()).hexdigest()):
            raise ValueError('capacity64_parent_or_member_drift')
        policy=json.loads((ROOT/POLICY).read_text())
        policy.update(membership_path=MANIFEST,membership_sha256=member['membership_sha256'])
        atomic(ROOT/POLICY,policy);installed[POLICY]=sha(ROOT/POLICY);atomic(installed_path,installed)
        # Preserve old outbox as rollback evidence; new generation starts empty.
        outbox=ROOT/'research_lab/runtime/entry_v2_coverage/signal_plans.json'
        if outbox.exists():
            archived=b/('signal_plans.before.json' if not (b/'signal_plans.before.json').exists()
                        else 'signal_plans.pre_retry_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
            outbox.replace(archived)
        job=call('app.update',APP,json.dumps({'custom_compose_config':compose64(old)}))
        atomic(b/'activate-job.json',dict(job=job))
        print(json.dumps(dict(app=APP,job=job,entries_paused=True,membership=member['membership_sha256'])));return
    if args.mode=='enable':
        tested=json.loads((b/'tests.json').read_text())
        expected={n:sha(ROOT/n) for n in FILES if n!='tools/deploy_successor_coverage64.py'}
        if tested.get('linux_passed') is not True or tested.get('code_hashes')!=expected:
            raise ValueError('capacity64_current_code_test_evidence_required')
        if call('app.config',APP)!=compose64(old):raise ValueError('capacity64_app_drift')
        source=json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_text())
        member=json.loads((ROOT/MANIFEST).read_text());now=int(datetime.now(timezone.utc).timestamp()*1000)
        if (source['membership_sha256']!=member['membership_sha256'] or len(source['symbols'])!=64
                or source['health_state']!='HEALTHY_SOURCE' or source['health_reasons']
                or source['market_scheduler']['inflight'] or source['market_scheduler']['pending']
                or not 0<=now-source['generated_at_ms']<=20000):
            raise ValueError('capacity64_source_not_fully_ready')
        consumer=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
        if (consumer.get('membership_sha256')!=member['membership_sha256'] or consumer.get('symbol_count')!=64
                or consumer.get('orders_enabled') is not False
                or consumer.get('state')!='ENTRY_DISABLED_RECOVERY_ONLY'
                or consumer.get('source_handoff_state') not in ('WAITING_FIRST_PUBLISHED_PLAN','CURRENT_OUTBOX_VALIDATED','PUBLISHED_OUTBOX_NOT_YET_READ')
                or not 0<=now-consumer.get('generated_at_ms',0)<=10000):
            raise ValueError('capacity64_consumer_not_refreshed_or_unhealthy')
        policy=json.loads((ROOT/POLICY).read_text());policy.update(orders_enabled=True,mode='ACTIVE_DEMO')
        atomic(ROOT/POLICY,policy);installed[POLICY]=sha(ROOT/POLICY);atomic(installed_path,installed)
        print(json.dumps(dict(state='ACTIVE_DEMO',symbol_count=64)));return
    if args.mode=='rollback':
        cfg=call('app.config',APP)
        if cfg not in (old,compose64(old)):
            raise ValueError('capacity64_rollback_app_drift')
        policy=json.loads((ROOT/POLICY).read_text());policy.update(orders_enabled=False,mode='ENTRY_DISABLED')
        atomic(ROOT/POLICY,policy)
        # Restore code only. Never roll back the current account or reservations.
        with tarfile.open(b/'before.tar') as archive:
            for n in FILES:
                if before['targets'][n] is not None:
                    pending=ROOT/n;pending.write_bytes(archive.extractfile(n).read())
        original=json.loads(tarfile.open(b/'before.tar').extractfile(POLICY).read())
        original.update(orders_enabled=False,mode='ENTRY_DISABLED');atomic(ROOT/POLICY,original)
        current_outbox=ROOT/'research_lab/runtime/entry_v2_coverage/signal_plans.json'
        if current_outbox.exists():current_outbox.replace(b/'signal_plans.capacity64.rollback.json')
        print(json.dumps(dict(rollback_job=call('app.update',APP,json.dumps({'custom_compose_config':old})) if cfg!=old else None,
                             entries_disabled=True,ledger_preserved=True)));return
    print(json.dumps(dict(sealed_unchanged=True,other_owners_unchanged=True,
                         changed_owners=drift,installed_hashes=installed)))


if __name__=='__main__':main()
