"""Archive and test external-closure contract without installing financial code."""
from datetime import datetime,timezone
import hashlib,json,shutil,subprocess
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/external_close_stage')
FILES=['successor_external_close_v2.py','test_successor_external_close_v2.py','replay_successor_external_close_contract.py']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    b=ROOT/'backups'/('external_close_contract_stage_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    b.mkdir()
    for n in FILES:shutil.copy2(STAGE/n,b/n)
    shutil.copy2(__file__,b/Path(__file__).name)
    image=subprocess.check_output(['docker','inspect','--format={{.Image}}','ix-trading-v4-manager-1'],text=True).strip()
    code="""import importlib.util,sys,unittest
s=importlib.util.spec_from_file_location('execution_layer_v4.src.successor_external_close_v2','/tmp/probe/successor_external_close_v2.py')
m=importlib.util.module_from_spec(s);sys.modules[s.name]=m;s.loader.exec_module(m)
s=importlib.util.spec_from_file_location('external_tests','/tmp/probe/test_successor_external_close_v2.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(m))
raise SystemExit(not(r.wasSuccessful() and r.testsRun==9 and not r.skipped))
"""
    run=subprocess.run(['docker','run','--rm','--network','none','--read-only','--memory','256m',
        '--cpus','.5','--user','1000:1000','-v',str(ROOT)+':/srv/ai-server/trading:ro',
        '-v',str(b)+':/tmp/probe:ro','-w','/srv/ai-server/trading',image,'python','-c',code],
        capture_output=True,text=True,timeout=30)
    (b/'linux-tests.txt').write_text(run.stdout+run.stderr)
    if run.returncode:raise ValueError('stage_tests_failed:'+run.stderr)
    replay=ROOT/'research_lab/reports/successor_external_contract_replay_20261008T225221Z.json'
    actual=json.loads(replay.read_text())
    if actual['contract_sha256']!=sha(b/FILES[0]):raise ValueError('actual_replay_code_drift')
    shutil.copy2(replay,b/replay.name)
    proof=dict(backup=str(b),tests=9,skips=0,image=image,network='none',
        hashes={n:sha(b/n) for n in FILES},passed=True,canonical_code_changed=False,
        actual_replay=str(replay),actual_signed_demo_gets=actual['exchange_gets'],
        exchange_writes=0,ledger_writes=0,automatic_recovery_enabled=False)
    (b/'proof.json').write_text(json.dumps(proof,indent=2)+'\n')
    (ROOT/'research_lab/reports'/(b.name+'.json')).write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps(proof),flush=True)

if __name__=='__main__':main()
