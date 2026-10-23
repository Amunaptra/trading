"""Isolated Linux verification of definitive-rejection handling; no live install."""
from datetime import datetime,timezone
import hashlib,json,shutil,subprocess
from pathlib import Path

root=Path('/mnt/SlotEng/Project/trading');stage=Path('/tmp/successor_entry_rejection')
baseline={'execution_layer_v4/src/successor_dispatch_v2.py':'999cb1b91db394e32e47dec633646cefef0a8ee1779c748e18a58b07424024d9',
          'execution_layer_v4/src/successor_reservations_v2.py':'9ae685d81c87b0018d923799240e6d394ebc446f204421eceaf239f39affaa60'}
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
for name,value in baseline.items():
    if sha(root/name)!=value:raise ValueError('financial_preimage_drift')
backup=root/'backups'/('successor_entry_rejection_stage_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
backup.mkdir()
for folder in ('src','tests'):
    shutil.copytree(root/'execution_layer_v4'/folder,backup/folder,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
for name in baseline:
    shutil.copy2(stage/Path(name).name,backup/Path(name).relative_to('execution_layer_v4'))
shutil.copy2(stage/'test_successor_dispatch_v2.py',backup/'tests/test_successor_dispatch_v2.py')
image=subprocess.check_output(['docker','inspect','--format={{.Image}}','ix-trading-v4-manager-1'],text=True).strip()
code="""import unittest,json
names=['dispatch','reservations','consumer_parallel','consumer_batch','protection','partial_exit','external_recovery','exit_race','exit_execution','allocation']
r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(['execution_layer_v4.tests.test_successor_'+n+'_v2' for n in names]))
print(json.dumps(dict(tests=r.testsRun,skips=len(r.skipped),passed=r.wasSuccessful())))
raise SystemExit(not(r.wasSuccessful() and r.testsRun==90 and not r.skipped))
"""
command=['docker','run','--rm','--network','none','--read-only','--memory','512m','--cpus','.5','--user','1000:1000','--tmpfs','/tmp:rw,size=64m,mode=1777','-e','PYTHONDONTWRITEBYTECODE=1',
 '-v',str(root)+':/srv/ai-server/trading:ro','-v',str(backup/'src')+':/srv/ai-server/trading/execution_layer_v4/src:ro',
 '-v',str(backup/'tests')+':/srv/ai-server/trading/execution_layer_v4/tests:ro','-w','/srv/ai-server/trading',image,'python','-c',code]
run=subprocess.run(command,capture_output=True,text=True,timeout=60)
(backup/'tests.txt').write_text(run.stdout+run.stderr)
unchanged=all(sha(root/name)==value for name,value in baseline.items())
proof=dict(passed=run.returncode==0 and unchanged,canonical_unchanged=unchanged,baseline=baseline,
    result_lines=[line for line in run.stdout.splitlines() if line.startswith('{')],
    staged_hashes={name:sha(backup/Path(name).relative_to('execution_layer_v4')) for name in baseline},
    exchange_requests=0,financial_writes=0,network='none',live_deployed=False)
(backup/'proof.json').write_text(json.dumps(proof,indent=2))
print(json.dumps(dict(backup=str(backup),**proof)))
raise SystemExit(0 if proof['passed'] else 1)
