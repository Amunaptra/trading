"""Atomic paused scope revision; never restores ledgers or alters trading gates."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
CROOT='/srv/ai-server/trading'
APP='trading-entry-v2'
OLD='research_lab/config/cpc_successor_coverage_membership_capacity64.json'
NEW='research_lab/config/cpc_successor_coverage_membership_survivors63.json'
OLDRES='research_lab/config/cpc_successor_coverage_resources_capacity64.json'
NEWRES='research_lab/config/cpc_successor_coverage_resources_survivors63.json'
POLICY='execution_layer_v4/config/successor_demo_activation_v2.json'
FILES=[NEW,NEWRES,'research_lab/cpc_successor_v1/coverage_survivor63_contract.py',
 'research_lab/cpc_successor_v1/coverage_resources_v2.py',
 'research_lab/cpc_successor_v1/run_coverage_feed_v2.py',
 'research_lab/cpc_successor_v1/signal_plan_v2.py',
 'execution_layer_v4/successor_demo_consumer_v2.py','execution_layer_v4/ui/app.py',
 'research_lab/cpc_successor_v1/tests/test_coverage_survivors63.py',
 'research_lab/cpc_successor_v1/tests/test_coverage_capacity64.py',
 'execution_layer_v4/tests/test_ui_coverage_overview.py',
 'tools/prepare_successor_survivors63.py','tools/deploy_successor_survivors63.py']
TESTS=['research_lab.cpc_successor_v1.tests.test_coverage_survivors63',
 'research_lab.cpc_successor_v1.tests.test_coverage_capacity64',
 'research_lab.cpc_successor_v1.tests.test_coverage_worker_v2',
 'research_lab.cpc_successor_v1.tests.test_coverage_primitives_v2',
 'research_lab.cpc_successor_v1.tests.test_signal_outbox_v2',
 'execution_layer_v4.tests.test_ui_coverage_overview',
 'execution_layer_v4.tests.test_successor_read_recovery_v2',
 'execution_layer_v4.tests.test_successor_dispatch_v2',
 'execution_layer_v4.tests.test_successor_allocation_v2',
 'execution_layer_v4.tests.test_successor_reservations_v2']

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
def load(p): return json.loads(p.read_text())
def atomic(p,v):
    pending=p.with_name(p.name+'.survivors63-stage')
    p.parent.mkdir(parents=True,exist_ok=True)
    with pending.open('w') as f:
        json.dump(v,f,indent=2);f.flush();os.fsync(f.fileno())
    os.chmod(pending,p.stat().st_mode&0o777 if p.exists() else 0o600);pending.replace(p)

def call(method,*args):
    from truenas_api_client import Client
    try:
        with Client() as c:return c.call(method,*args)
    except Exception as exc:raise RuntimeError(method+':'+type(exc).__name__) from None

def owners():
    ids=subprocess.check_output(['docker','ps','-aq'],text=True).split()
    rows=json.loads(subprocess.check_output(['docker','inspect',*ids],text=True))
    return {r['Name'].lstrip('/'):dict(start=r['State']['StartedAt'],restart=r['RestartCount'],
        status=r['State']['Status'],oom=r['State']['OOMKilled']) for r in rows if not r['Name'].startswith('/ix-trading-entry-v2-')}

def compose(old):
    new=deepcopy(old);f=new['services']['feed']
    if set(new['services'])!={'feed'} or (f['restart'],f['mem_limit'],f['cpus'])!=('unless-stopped','1g',2):
        raise ValueError('unexpected_app_or_capacity')
    for previous,replacement in ((OLD,NEW),(OLDRES,NEWRES)):
        argument=CROOT+'/'+previous
        if f['command'].count(argument)!=1:raise ValueError('command_path_not_unique')
        f['command'][f['command'].index(argument)]=CROOT+'/'+replacement
        mount=str(ROOT/previous)+':'+argument+':ro'
        if f['volumes'].count(mount)!=1:raise ValueError('mount_path_not_unique')
        f['volumes'][f['volumes'].index(mount)]=str(ROOT/replacement)+':'+CROOT+'/'+replacement+':ro'
    return new

def child(mode,backup):
    return subprocess.check_output(['docker','exec','-w',CROOT,'ix-trading-v4-manager-1',
        'env','PYTHONPATH='+CROOT,'python3','/tmp/deploy_successor_survivors63.py',mode,
        '--container','--backup',str(backup).replace(str(ROOT),CROOT)],text=True)

def container_action(mode,b):
    from tools.repair_successor_velvet_incident import maintenance_lock
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.src.successor_dispatch_v2 import validate_activation
    with maintenance_lock():
        policy=load(ROOT/POLICY)
        if SuccessorReservations(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').active():
            raise ValueError('flat_ledger_required_no_change')
        if mode=='pause':
            if policy!=load(b/'activation.json'):raise ValueError('concurrent_activation_change')
            atomic(ROOT/POLICY,dict(policy,orders_enabled=False))
        elif mode=='refresh':
            if policy['orders_enabled']:raise ValueError('pause_required')
            import signal
            expected=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
            found=[]
            for proc in Path('/proc').iterdir():
                if not proc.name.isdigit():continue
                try:parts=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
                except (OSError,UnicodeError):continue
                if parts==expected:found.append(int(proc.name))
            if not 1<=len(found)<=3:raise ValueError('bounded_exact_consumer_required')
            for pid in found:os.kill(pid,signal.SIGTERM)
            print(json.dumps({'refreshed_exact_child':found}));return
        elif mode=='enable':
            member=load(ROOT/NEW);original=load(b/'activation.json')
            expected=dict(original,membership_path=NEW,membership_sha256=member['membership_sha256'],orders_enabled=False)
            if policy!=expected:raise ValueError('unexpected_policy_drift')
            s=load(ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json')
            if (not 0<=int(time.time()*1000)-s['generated_at_ms']<5000 or s['symbol_count']!=63
                or s['membership_sha256']!=member['membership_sha256']
                or not s.get('demo_quotes',{}).get('connected')):raise ValueError('consumer_not_ready')
            limits=load(ROOT/'research_lab/config/cpc_successor_operator_limits_v2.json')
            expected.update(orders_enabled=original['orders_enabled'])
            entry=load(ROOT/'research_lab/config/cpc_successor_entry_window_v2.json')
            entry_hash=hashlib.sha256(json.dumps(entry,sort_keys=True).encode()).hexdigest()
            validate_activation(expected,limits,member['membership_sha256'],entry_hash)
            atomic(ROOT/POLICY,expected)
        print(json.dumps({'mode':mode,'orders_enabled':load(ROOT/POLICY)['orders_enabled']}))

def main():
    global ROOT
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('backup','install','patch-tool','test','test-live','activate','start','status','enable','verify','rollback','pause','refresh'))
    p.add_argument('--backup',type=Path);p.add_argument('--stage',type=Path);p.add_argument('--container',action='store_true');a=p.parse_args()
    if a.container:
        ROOT=Path(CROOT);container_action(a.mode,a.backup);return
    sys.path.insert(0,str(ROOT))
    from tools.repair_successor_feed_startup import sealed
    if a.mode=='backup':
        cfg=call('app.config',APP);compose(cfg)
        if call('app.get_instance',APP)['state']!='STOPPED':raise ValueError('source_must_be_stopped')
        b=ROOT/'backups'/('successor_survivors63_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        b.mkdir(mode=0o700)
        atomic(b/'compose.json',cfg);os.chmod(b/'compose.json',0o600)
        atomic(b/'activation.json',load(ROOT/POLICY))
        before=dict(targets={n:sha(ROOT/n) for n in FILES},owners=owners(),
            sealed={n:h for n,h in sealed().items() if n not in FILES+[POLICY]},compose_hash=sha(b/'compose.json'))
        for n,h in before['targets'].items():
            if h:
                t=b/n;t.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/n,t)
        atomic(b/'before.json',before)
        print(child('pause',b));print(json.dumps({'backup':str(b)}));return
    b=a.backup
    if not b or b.resolve().parent!=(ROOT/'backups').resolve():raise ValueError('exact_backup_required')
    before=load(b/'before.json');old=load(b/'compose.json')
    if sha(b/'compose.json')!=before['compose_hash'] or any(sha(ROOT/n)!=h for n,h in before['sealed'].items()):raise ValueError('sealed_strategy_risk_or_backup_drift')
    if owners()!=before['owners']:raise ValueError('other_owner_drift')
    if a.mode=='install':
        if load(ROOT/POLICY)!=dict(load(b/'activation.json'),orders_enabled=False):raise ValueError('paused_original_policy_required')
        import importlib.util
        spec=importlib.util.spec_from_file_location('staged_survivor_contract',a.stage/'research_lab/cpc_successor_v1/coverage_survivor63_contract.py')
        contract=importlib.util.module_from_spec(spec);spec.loader.exec_module(contract)
        member=load(a.stage/NEW);contract.validate_survivor63(member,load(ROOT/OLD))
        for n in FILES:
            if sha(ROOT/n)!=before['targets'][n] or not (a.stage/n).is_file():raise ValueError('target_or_stage_drift:'+n)
        for n in FILES:
            t=ROOT/n;t.parent.mkdir(parents=True,exist_ok=True);pending=t.with_name(t.name+'.survivors63-code')
            shutil.copyfile(a.stage/n,pending);os.chmod(pending,t.stat().st_mode&0o777 if t.exists() else 0o644);pending.replace(t)
        policy=dict(load(b/'activation.json'),orders_enabled=False,membership_path=NEW,membership_sha256=member['membership_sha256'])
        atomic(ROOT/POLICY,policy)
        outbox=ROOT/'research_lab/runtime/entry_v2_coverage/signal_plans.json'
        if outbox.exists():shutil.copy2(outbox,b/'signal_plans.before.json')
        # Empty new-generation current snapshot, not historical replay or TTL extension.
        from research_lab.cpc_successor_v1.signal_plan_v2 import digest
        entry_hash=hashlib.sha256(json.dumps(load(ROOT/'research_lab/config/cpc_successor_entry_window_v2.json'),sort_keys=True).encode()).hexdigest()
        empty=dict(schema_version='CPCSuccessorSignalOutboxV2',published_at_ms=int(time.time()*1000),
            runtime_authority='NONE',execution_authority='NONE',orders_enabled=False,eligible_for_execution=False,
            membership_sha256=member['membership_sha256'],entry_policy_sha256=entry_hash,plans=[],
            consumer_state='V4_DISPATCH_NOT_ACTIVE',deadline_mode='ORIGINAL_CLOSE_PLUS_15S')
        empty['snapshot_hash']=digest(empty);atomic(outbox,empty)
        atomic(b/'installed.json',{n:sha(ROOT/n) for n in FILES})
        print(child('refresh',b));return
    if a.mode=='rollback':
        if call('app.get_instance',APP)['state']!='STOPPED':raise ValueError('stop_only_entry_app_before_rollback')
        # Leave entries paused and preserve current reservations/history/outbox.
        for n,h in before['targets'].items():
            if h:shutil.copy2(b/n,ROOT/n)
        atomic(ROOT/POLICY,dict(load(b/'activation.json'),orders_enabled=False))
        print(json.dumps({'rollback_job':call('app.update',APP,{'custom_compose_config':old}), 'entries_paused':True,'ledger_not_restored':True}));return
    installed=load(b/'installed.json')
    if any(sha(ROOT/n)!=h for n,h in installed.items()):raise ValueError('installed_code_drift')
    if a.mode=='patch-tool':
        if load(ROOT/POLICY)['orders_enabled']:raise ValueError('pause_required')
        names=['tools/deploy_successor_survivors63.py','execution_layer_v4/tests/test_ui_coverage_overview.py']
        for name in names:
            pending=ROOT/(name+'.pending');shutil.copyfile(a.stage/name,pending)
            os.chmod(pending,0o644);pending.replace(ROOT/name);installed[name]=sha(ROOT/name)
        atomic(b/'installed.json',installed)
        print(json.dumps({'patched_helper_and_test_only':names}));return
    if a.mode in ('test','test-live'):
        # Live acceptance is run after startup. During a paused scope transition
        # the retained old source necessarily has a different membership seal.
        runner="""import sys,unittest,json
modules=json.loads(sys.argv[1])
def flat(suite):
 for row in suite:
  if isinstance(row,unittest.TestSuite):yield from flat(row)
  else:yield row
rows=list(flat(unittest.defaultTestLoader.loadTestsFromNames(modules)))
if sys.argv[2]=='test':
 rows=[r for r in rows if not r.id().endswith('.test_actual_deployed_snapshot_when_present')]
 print('Live deployed snapshot acceptance deferred until startup, not waived.',flush=True)
result=unittest.TextTestRunner().run(unittest.TestSuite(rows))
sys.exit(not result.wasSuccessful())
"""
        run=subprocess.run(['docker','exec','-w',CROOT,'ix-trading-v4-manager-1','python3','-c',runner,json.dumps(TESTS),a.mode],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        (b/'linux-tests.txt').write_text(run.stdout);print(run.stdout)
        if run.returncode:raise ValueError('linux_regression_failed')
        atomic(b/('tests.json' if a.mode=='test' else 'tests-live.json'),{'passed':True,'hashes':installed});return
    if a.mode in ('activate','start'):
        if load(b/'tests.json')!={'passed':True,'hashes':installed}:raise ValueError('tested_exact_code_required')
        if a.mode=='activate':
            if call('app.config',APP)!=old:raise ValueError('concurrent_app_edit')
            job=call('app.update',APP,{'custom_compose_config':compose(old)})
        else:
            if call('app.config',APP)!=compose(old):raise ValueError('new_compose_required')
            job=call('app.start',APP)
        atomic(b/(a.mode+'-job.json'),{'job':job});print(json.dumps({'mode':a.mode,'job':job}));return
    source=load(ROOT/'research_lab/runtime/entry_v2_coverage/status.json')
    consumer=load(ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json')
    now=int(time.time()*1000);member=load(ROOT/NEW)
    if a.mode in ('enable','verify'):
        if (call('app.config',APP)!=compose(old) or call('app.get_instance',APP)['state']!='RUNNING'
            or not 0<=now-source['generated_at_ms']<=20000 or source['symbols']!=member['symbols']
            or not source['connected'] or not source['subscription_acknowledged']
            or source['missing_current_closed_symbols']):raise ValueError('fresh_source_not_ready')
        if a.mode=='enable':print(child('enable',b));return
    result=dict(at=datetime.now(timezone.utc).isoformat(),backup=str(b),app_state=call('app.get_instance',APP)['state'],
        owners_unchanged=True,sealed_unchanged=True,member=member['membership_sha256'],
        source={k:source.get(k) for k in ('started_at_ms','generated_at_ms','health_state','health_reasons','connected','subscription_acknowledged','counters','missing_context_symbols','missing_current_closed_symbols')},
        source_age_ms=now-source['generated_at_ms'],symbol_count=len(source['symbols']),
        consumer={k:consumer.get(k) for k in ('generated_at_ms','state','orders_enabled','symbol_count','membership_sha256','source_handoff_state','demo_quotes')})
    if a.mode=='verify':
        if (consumer['state']!='ACTIVE_DEMO' or consumer['symbol_count']!=63 or consumer['membership_sha256']!=member['membership_sha256']
            or not 0<=now-consumer['generated_at_ms']<=5000):raise ValueError('active_consumer_not_verified')
        original=load(b/'activation.json');current=load(ROOT/POLICY)
        if current!=dict(original,membership_path=NEW,membership_sha256=member['membership_sha256']):raise ValueError('policy_other_than_scope_drift')
        atomic(ROOT/'research_lab/reports/successor_survivors63_verified_20261006.json',result)
    print(json.dumps(result))

if __name__=='__main__':main()
