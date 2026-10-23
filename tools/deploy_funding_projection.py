"""Cold funding display/refresh deployment, exact preimages and isolated tests."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/funding_live_stage')
OLD={
 'execution_layer_v4/materialize_closed_trades_duckdb.py':'4af93ea366b853924767077b24d073da09c448497a5291c607bf061411edb16a',
 'execution_layer_v4/ui/app.py':'7d24d33a477fe2af59d85c342a3e5bae963208b61543129f18e5af89647b9d32',
 'execution_layer_v4/ui/static/app.js':'4799a7cf4ec2643c31e0bff39bc73935441d73b9a673e67643f7c797c25b5c9a',
 'execution_layer_v4/run_sync_telemetry_once.sh':'2f276f9f8824f2ebb32ed722f0e76152fc167ccf7e9f11b399dbed8b303e67bd'}
NEW=('execution_layer_v4/src/successor_funding_projection.py','tools/refresh_successor_funding.py',
     'tools/reconcile_successor_funding.py','execution_layer_v4/tests/test_successor_funding_projection.py',
     'tools/test_refresh_successor_funding.py','tools/test_successor_funding_reconciliation.py')
FILES=NEW+('execution_layer_v4/tests/test_ui_funding_basis.py',)+tuple(OLD)
BOUNDARY=('execution_layer_v4/config/settings.json','execution_layer_v4/config/successor_demo_activation_v2.json',
 'execution_layer_v4/src/successor_demo_transport_v2.py','execution_layer_v4/src/successor_demo_dns_v2.py',
 'execution_layer_v4/successor_demo_consumer_v2.py','execution_layer_v4/successor_demo_gateway_v2.py',
 'execution_layer_v4/src/successor_dispatch_v2.py','execution_layer_v4/run_sync_once.sh')
RUNNER="""
import sys,os,unittest,json
sys.path.insert(0,'/srv/ai-server/trading')
import tools,execution_layer_v4,execution_layer_v4.src,execution_layer_v4.tests
tools.__path__=['/probe/tools',*tools.__path__]
execution_layer_v4.__path__=['/probe/execution_layer_v4',*execution_layer_v4.__path__]
execution_layer_v4.src.__path__=['/probe/execution_layer_v4/src',*execution_layer_v4.src.__path__]
execution_layer_v4.tests.__path__=['/probe/execution_layer_v4/tests',*execution_layer_v4.tests.__path__]
os.environ['TEST_TELEMETRY_SYNC_SCRIPT']='/probe/execution_layer_v4/run_sync_telemetry_once.sh'
names=['execution_layer_v4.tests.'+n for n in ('test_operator_intervention_projection','test_materialize_closed_trades_duckdb','test_closed_materialization_session','test_ui_closed_source_scope','test_ui_funding_basis','test_successor_funding_projection','test_closed_telemetry_isolation')]
names+=['tools.test_refresh_successor_funding','tools.test_successor_funding_reconciliation']
r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(names))
print('EXACT_RESULT '+json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),skips=len(r.skipped))))
sys.exit(0 if r.wasSuccessful() and not r.skipped and r.testsRun==64 else 1)
"""

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None

def main():
    p=argparse.ArgumentParser();p.add_argument('--rollback',type=Path);a=p.parse_args()
    if a.rollback:
        b=a.rollback.resolve()
        if b.parent!=ROOT/'backups' or not b.name.startswith('funding_projection_install_'):raise ValueError('exact_backup_required')
        proof=json.loads((b/'proof.json').read_text())
        for n,h in proof['installed_hashes'].items():
            if sha(ROOT/n)!=h:raise ValueError('postinstall_drift:'+n)
        # Remove refresh scheduling first; cold cache can remain, expires visibly.
        for n in reversed(FILES):
            old=proof['original_hashes'][n]
            if old is None:(ROOT/n).unlink()
            else:shutil.copy2(b/'preimage'/n,ROOT/n)
        subprocess.run(['docker','kill','--signal=HUP','ix-trading-v4-ui-1'],check=True)
        print('rolled_back_cold_code_only');return
    for n,h in OLD.items():
        if sha(ROOT/n)!=h:raise ValueError('canonical_preimage_drift:'+n)
    for n in NEW:
        if (ROOT/n).exists():raise ValueError('unexpected_existing_new_file:'+n)
    b=ROOT/'backups'/('funding_projection_install_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir()
    original={n:sha(ROOT/n) for n in FILES};boundary={n:sha(ROOT/n) for n in BOUNDARY}
    overlay=b/'staged'
    for n in FILES:
        src=STAGE/n;dest=overlay/n;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dest)
        if n.endswith('.py'):compile(dest.read_text(),n,'exec')
        if (ROOT/n).exists():
            saved=b/'preimage'/n;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/n,saved)
    for n in ('test_operator_intervention_projection.py','test_materialize_closed_trades_duckdb.py',
              'test_ui_closed_source_scope.py'):
        shutil.copy2(ROOT/'execution_layer_v4/tests'/n,overlay/'execution_layer_v4/tests'/n)
    shutil.copytree(ROOT/'execution_layer_v4/ui/templates',overlay/'execution_layer_v4/ui/templates')
    subprocess.run(['bash','-n',str(overlay/'execution_layer_v4/run_sync_telemetry_once.sh')],check=True)
    image=subprocess.check_output(['docker','inspect','--format={{.Image}}','ix-trading-v4-sync-1'],text=True).strip()
    run=subprocess.run(['docker','run','--rm','-i','--network','none','--read-only','--memory','512m',
        '--tmpfs','/tmp:rw,exec,size=128m','-e','PYTHONDONTWRITEBYTECODE=1',
        '-v',str(ROOT)+':/srv/ai-server/trading:ro','-v',str(overlay)+':/probe:ro',
        '-w','/srv/ai-server/trading','--entrypoint','python',image,'-'],input=RUNNER,text=True,capture_output=True,timeout=60)
    (b/'tests.txt').write_text(run.stdout+run.stderr)
    if run.returncode:raise ValueError('linux_stage_failed:'+str(b))
    if any(sha(ROOT/n)!=h for n,h in original.items()) or any(sha(ROOT/n)!=h for n,h in boundary.items()):
        raise ValueError('preinstall_concurrent_change')
    for n in FILES:
        dest=ROOT/n;dest.parent.mkdir(parents=True,exist_ok=True)
        pending=dest.with_name(dest.name+'.funding-pending');shutil.copy2(overlay/n,pending);pending.replace(dest)
    proof=dict(original_hashes=original,installed_hashes={n:sha(ROOT/n) for n in FILES},
        boundary_hashes=boundary,boundary_unchanged=all(sha(ROOT/n)==h for n,h in boundary.items()),
        image=image,tests=64,skips=0,network='none',exchange_writes=0,financial_history_rewritten=False,
        rollback='sudo python3 /tmp/funding_live_stage/deploy_funding_projection.py --rollback '+str(b))
    (b/'proof.json').write_text(json.dumps(proof,indent=2))
    subprocess.run(['docker','kill','--signal=HUP','ix-trading-v4-ui-1'],capture_output=True,check=True)
    print(json.dumps(dict(backup=str(b),tests=64,boundary_unchanged=proof['boundary_unchanged'])))

if __name__=='__main__':main()
