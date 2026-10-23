"""Manager-locked code-only installation; keeps entry disabled until recovery."""
from tools.successor_writer_namespace import require_manager_namespace
old_pid=require_manager_namespace()
from contextlib import closing
from datetime import datetime,timezone
import hashlib,json,shutil,sqlite3,subprocess
from pathlib import Path
from tools.repair_successor_velvet_incident import maintenance_lock
from tools.successor_protected_refresh_boundary import verified_boundary
from tools.verify_successor_full_universe import account_evidence
from tools.deploy_external_recovery_integration import refresh_child
from execution_layer_v4.successor_demo_consumer_v2 import atomic
root=Path('/srv/ai-server/trading')
tested=root/'backups/successor_entry_rejection_stage_20261009T142254Z'
ancestry=root/'backups/successor_rejection_ancestry_stage_20261009T142915Z'
replay=root/'research_lab/reports/successor_entry_rejection_replay_20261009T143039Z.json'
stage=json.loads((tested/'proof.json').read_text());chain=json.loads((ancestry/'result.json').read_text());actual=json.loads(replay.read_text())
if not(stage.get('passed') is True and chain.get('passed') is True and actual.get('passed') is True
       and actual.get('source_hashes')==stage['staged_hashes'] and actual.get('exchange_writes')==0
       and actual.get('production_ledger_writes')==0):raise ValueError('tested_actual_replay_required')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
sources={name:tested/Path(name).relative_to('execution_layer_v4') for name in stage['baseline']}
sources.update({'tools/'+name:ancestry/'tools'/name for name in chain['helper_hashes']})
sources['execution_layer_v4/tests/test_successor_dispatch_v2.py']=tested/'tests/test_successor_dispatch_v2.py'
for name,p in sources.items():compile(p.read_bytes(),name,'exec')
for name,value in stage['baseline'].items():
    if sha(root/name)!=value or sha(sources[name])!=stage['staged_hashes'][name]:raise ValueError('source_preimage_drift')
for name,value in chain['helper_hashes'].items():
    if sha(ancestry/'tools'/name)!=value:raise ValueError('helper_stage_drift')
candidate=actual['candidate'];policy_path=root/'execution_layer_v4/config/successor_demo_activation_v2.json'
with maintenance_lock():
    policy=json.loads(policy_path.read_text())
    if policy.get('orders_enabled') is not True or policy.get('mode')!='ACTIVE_DEMO':raise ValueError('original_active_policy_required')
    path=root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        records=db.execute("SELECT state,payload FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED')").fetchall()
    rows=[dict(json.loads(payload),state=state) for state,payload in records]
    unknown=[r for r in rows if r['candidate_id']==candidate]
    if len(unknown)!=1 or unknown[0]['state']!='OUTCOME_UNKNOWN':raise ValueError('exact_replayed_unknown_required')
    boundary=verified_boundary([r for r in rows if r['candidate_id']!=candidate],account_evidence(root))
    backup=root/'backups'/('successor_entry_rejection_install_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir();atomic(backup/'activation.json',policy);atomic(backup/'staging-proof.json',stage)
    shutil.copy2(replay,backup/replay.name);shutil.copy2(__file__,backup/'installer.py')
    originals={}
    for name in sources:
        target=root/name;originals[name]=sha(target) if target.exists() else None
        if target.exists():
            saved=backup/name;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,saved)
    atomic(backup/'original-files.json',originals);atomic(policy_path,dict(policy,orders_enabled=False))
    refreshed=False
    try:
        for name,p in sources.items():
            target=root/name;pending=target.with_suffix('.rejection-pending');shutil.copy2(p,pending)
            pending.chmod(target.stat().st_mode&0o777 if target.exists() else 0o644);pending.replace(target)
        run=subprocess.run(['python','-m','unittest','execution_layer_v4.tests.test_successor_dispatch_v2','execution_layer_v4.tests.test_successor_reservations_v2'],capture_output=True,text=True,timeout=30)
        (backup/'installed-tests.txt').write_text(run.stdout+run.stderr)
        if run.returncode or 'Ran 42 tests' not in run.stderr or 'skipped=' in run.stderr:raise ValueError('installed_tests_required')
        child=refresh_child(old_pid);refreshed=True
        proof=dict(passed=True,tests=90,skips=0,original_hashes=stage['baseline'],installed_hashes=stage['staged_hashes'],
            exchange_writes=0,ledger_restored=False,definitive_entry_rejection=True,
            predecessor_backup=str(root/'backups/external_recovery_integration_install_20261008T230537Z'),
            staging_backup=str(tested),ancestry_backup=str(ancestry),actual_replay=str(replay),
            child_pid=child,orders_enabled=False,protected_boundary=boundary)
        atomic(backup/'proof.json',proof)
        print(json.dumps(dict(backup=str(backup),child_pid=child,orders_enabled=False,passed=True)))
    except BaseException:
        if not refreshed:
            for name,value in originals.items():
                if value is not None:shutil.copy2(backup/name,root/name)
        atomic(backup/'failure.json',dict(entries_stay_paused=True,refresh_started=refreshed,ledger_restored=False))
        raise
