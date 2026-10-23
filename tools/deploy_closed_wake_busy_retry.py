"""Install scheduling-only busy retry after isolated Linux tests; no restarts."""
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_writer_namespace_stage')
EXPECTED={
 'execution_layer_v4/wake_closed_sync_once.py':'a0eac9bbd2b0d8bc02aa29c71bfecf87da9dab7f45d94260929ee4e354998899',
 'execution_layer_v4/run_sync_once.sh':'bb7dbf256d47539bc4d65564b7545761bce8f972132809fe1194ea82a308d045',
}
FILES=[*EXPECTED,'execution_layer_v4/tests/test_closed_sync_wake.py']
def seal(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    for name,expected in EXPECTED.items():
        if seal(ROOT/name)!=expected:raise ValueError('canonical_source_drift:'+name)
    subprocess.run(['bash','-n',str(STAGE/'run_sync_once.sh')],check=True)
    image=subprocess.check_output(['docker','inspect','--format={{.Image}}','ix-trading-v4-manager-1'],text=True).strip()
    code="""import importlib.util,sys,unittest,os
os.environ['TEST_SYNC_SCRIPT']='/tmp/probe/run_sync_once.sh'
os.environ['TEST_CLOSED_WAKE_SCRIPT']='/tmp/probe/wake_closed_sync_once.py'
s=importlib.util.spec_from_file_location('execution_layer_v4.wake_closed_sync_once','/tmp/probe/wake_closed_sync_once.py')
m=importlib.util.module_from_spec(s);sys.modules[s.name]=m;s.loader.exec_module(m)
s=importlib.util.spec_from_file_location('wake_tests','/tmp/probe/test_closed_sync_wake.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(m))
sys.exit(not r.wasSuccessful())
"""
    command=['docker','run','--rm','--network','none','--read-only','--tmpfs','/tmp/testtmp:rw,mode=1777',
        '-e','TMPDIR=/tmp/testtmp','--memory','256m','--cpus','.5','--user','1000:1000',
        '-v',str(ROOT)+':/srv/ai-server/trading:ro','-v',str(STAGE)+':/tmp/probe:ro',
        '-w','/srv/ai-server/trading',image,'python','-c',code]
    tests=subprocess.run(command,capture_output=True,text=True,timeout=60)
    if tests.returncode or 'Ran 12 tests' not in tests.stderr or '\nOK\n' not in tests.stderr:
        raise ValueError('isolated_linux_regression_failed:'+tests.stderr)
    backup=ROOT/'backups'/('closed_wake_busy_retry_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    (backup/'linux-tests.txt').write_text(tests.stdout+tests.stderr)
    shutil.copy2(__file__,backup/Path(__file__).name)
    proof=dict(at_utc=datetime.now(timezone.utc).isoformat(),backup=str(backup),image=image,
        linux_tests=12,exchange_calls=0,exchange_writes=0,restarts=0,originals={},installed={})
    for name in FILES:
        target=ROOT/name;source=STAGE/target.name
        original=backup/'originals'/name;original.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(target,original);proof['originals'][name]=seal(target)
        saved=backup/'source'/name;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,saved)
    # Revalidate after tests and before the first replacement.
    for name,expected in EXPECTED.items():
        if seal(ROOT/name)!=expected:raise ValueError('canonical_source_drift_before_install:'+name)
    for name in FILES:
        target=ROOT/name;source=STAGE/target.name;temporary=target.with_name(target.name+'.wake-stage')
        shutil.copyfile(source,temporary);shutil.copystat(target,temporary)
        os.chown(temporary,target.stat().st_uid,target.stat().st_gid)
        os.replace(temporary,target);proof['installed'][name]=seal(target)
    subprocess.run(['bash','-n',str(ROOT/'execution_layer_v4/run_sync_once.sh')],check=True)
    for name in FILES:
        if name.endswith('.py'):compile((ROOT/name).read_text(),name,'exec')
    (backup/'proof.json').write_text(json.dumps(proof,indent=2)+'\n')
    (ROOT/'research_lab/reports'/ (backup.name+'.json')).write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps(proof),flush=True)

if __name__=='__main__':main()
