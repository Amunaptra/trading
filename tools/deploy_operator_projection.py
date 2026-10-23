"""Test/backup/install display-only operator annotations; no exchange/ledger writes."""
import argparse
import hashlib
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/operator_projection_stage')
IMAGE='sha256:6663a2bcd9cc7f0eab7cca7e994cf9d9515537b5e965f4c3a2efbf0c66b4bfff'
OLD={
 'execution_layer_v4/materialize_closed_trades_duckdb.py':'c41e85685b68a19eabfc06973d84d6db86dcaabfddcee798076fa9a9e0bb9bef',
 'execution_layer_v4/ui/app.py':'192dd329f3f749c3d9b52d735d51fc33e953f0c30f3f4664e3ae95b19125f824',
 'execution_layer_v4/ui/static/app.js':'3d2c759bf2fb668961c57853baa9a727388c7fc7066e904674f792bc35d60d7d'}
FILES=tuple(OLD)+('execution_layer_v4/src/operator_intervention_projection.py',
 'execution_layer_v4/config/operator_interventions_v1.json',
 'execution_layer_v4/tests/test_operator_intervention_projection.py',
 'execution_layer_v4/tests/test_materialize_closed_trades_duckdb.py',
 'execution_layer_v4/tests/test_ui_closed_source_scope.py')
RUNNER="""
import sys,unittest,json
sys.path.insert(0,'/srv/ai-server/trading')
import execution_layer_v4,execution_layer_v4.src,execution_layer_v4.tests
execution_layer_v4.__path__=['/probe/execution_layer_v4',*execution_layer_v4.__path__]
execution_layer_v4.src.__path__=['/probe/execution_layer_v4/src',*execution_layer_v4.src.__path__]
execution_layer_v4.tests.__path__=['/probe/execution_layer_v4/tests',*execution_layer_v4.tests.__path__]
names=['test_operator_intervention_projection','test_materialize_closed_trades_duckdb','test_closed_materialization_session','test_ui_closed_source_scope','test_ui_funding_basis']
r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(['execution_layer_v4.tests.'+n for n in names]))
print(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),skips=len(r.skipped))))
sys.exit(0 if r.wasSuccessful() and not r.skipped and r.testsRun==32 else 1)
"""

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None

def main():
    p=argparse.ArgumentParser();p.add_argument('--rollback',type=Path);a=p.parse_args()
    if a.rollback:
        backup=a.rollback.resolve()
        if backup.parent!=ROOT/'backups' or not backup.name.startswith('operator_projection_install_'):
            raise ValueError('exact_backup_required')
        proof=json.loads((backup/'proof.json').read_text())
        for name,value in proof['installed_hashes'].items():
            if sha(ROOT/name)!=value:raise ValueError('post_install_drift:'+name)
        for name,previous in proof['original_hashes'].items():
            target=ROOT/name
            if previous is None:target.unlink()
            else:shutil.copy2(backup/'preimage'/name,target)
        subprocess.run(['docker','kill','--signal=HUP','ix-trading-v4-ui-1'],check=True)
        print('rolled_back_display_only');return
    for name,value in OLD.items():
        if sha(ROOT/name)!=value:raise ValueError('canonical_drift:'+name)
    if any((ROOT/n).exists() for n in FILES[3:5]):raise ValueError('new_display_files_already_exist')
    b=ROOT/'backups'/('operator_projection_install_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    b.mkdir(); original={n:sha(ROOT/n) for n in FILES}
    for name in FILES:
        if not (STAGE/name).is_file():raise ValueError('stage_missing:'+name)
        for folder,base in (('staged',STAGE),('preimage',ROOT)):
            source=base/name
            if source.exists():
                dest=b/folder/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,dest)
    run=subprocess.run(['docker','run','--rm','-i','--network','none','--read-only','--tmpfs','/tmp:rw,size=128m',
        '-v',str(ROOT)+':/srv/ai-server/trading:ro','-v',str(STAGE)+':/probe:ro','-w','/srv/ai-server/trading',
        '--entrypoint','python',IMAGE,'-'],input=RUNNER,text=True,capture_output=True)
    (b/'tests.txt').write_text(run.stdout+run.stderr)
    if run.returncode:raise ValueError('linux_stage_tests_failed:'+str(b))
    for name,value in original.items():
        if sha(ROOT/name)!=value:raise ValueError('concurrent_edit:'+name)
    for name in FILES:
        target=ROOT/name;target.parent.mkdir(parents=True,exist_ok=True)
        pending=target.with_name(target.name+'.operator-pending');shutil.copy2(b/'staged'/name,pending);pending.replace(target)
    proof=dict(original_hashes=original,installed_hashes={n:sha(ROOT/n) for n in FILES},
               tests=32,skips=0,exchange_writes=0,financial_history_rewritten=False,
               rollback='sudo python3 /tmp/operator_projection_stage/deploy_operator_projection.py --rollback '+str(b))
    (b/'proof.json').write_text(json.dumps(proof,indent=2))
    # UI reload only; engine, manager, source, Collector and sync are untouched.
    subprocess.run(['docker','kill','--signal=HUP','ix-trading-v4-ui-1'],check=True,capture_output=True)
    print(str(b))

if __name__=='__main__':main()
