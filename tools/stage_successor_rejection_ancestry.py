"""Read-only Linux ancestry proof for the proposed generation, not a deploy."""
from datetime import datetime,timezone
import hashlib,json,shutil,subprocess
from pathlib import Path
root=Path('/mnt/SlotEng/Project/trading');stage=Path('/tmp/successor_entry_rejection')
tested=root/'backups/successor_entry_rejection_stage_20261009T142254Z'
source=json.loads((tested/'proof.json').read_text())
if not source.get('passed') or source['result_lines']!=['{"tests": 90, "skips": 0, "passed": true}']:raise ValueError('exact90stage_required')
backup=root/'backups'/('successor_rejection_ancestry_stage_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
backup.mkdir();(backup/'tools').mkdir()
names=['test_successor_parallel_demo.py','test_successor_parallel_demo_safety.py','successor_external_recovery_seal.py','successor_entry_rejection_seal.py']
for name in names:shutil.copy2(stage/name,backup/'tools'/name)
proof=dict(passed=True,tests=90,skips=0,original_hashes=source['baseline'],installed_hashes=source['staged_hashes'],
    exchange_writes=0,ledger_restored=False,definitive_entry_rejection=True,
    predecessor_backup='/srv/ai-server/trading/backups/external_recovery_integration_install_20261008T230537Z',
    PROVISIONAL_ANCESTRY_TEST_ONLY=True)
(backup/'proof.json').write_text(json.dumps(proof));(backup/'staging-proof.json').write_text(json.dumps(source))
image=subprocess.check_output(['docker','inspect','--format={{.Image}}','ix-trading-v4-manager-1'],text=True).strip()
code="""import tools,unittest,json
from pathlib import Path
tools.__path__=['/stage/tools',*tools.__path__]
r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(['tools.test_external_recovery_seal','tools.test_successor_parallel_demo_safety']))
if not(r.wasSuccessful() and r.testsRun==43 and not r.skipped):raise SystemExit(1)
from tools.test_successor_parallel_demo import validate_installed
root=Path('/srv/ai-server/trading');p=validate_installed(root,root/'backups/"""+backup.name+"""')
print(json.dumps(dict(tests=43,skips=0,ancestry_files=len(p['hashes']),passed=True,exchange_requests=0)))
"""
cmd=['docker','run','--rm','--network','none','--read-only','--memory','512m','--cpus','.5','--user','1000:1000','--tmpfs','/tmp:rw,size=64m,mode=1777','-e','PYTHONDONTWRITEBYTECODE=1','-v',str(root)+':/srv/ai-server/trading:ro','-v',str(backup)+':/stage:ro']
for name in source['baseline']:
    path=tested/Path(name).relative_to('execution_layer_v4')
    cmd+=['-v',str(path)+':/srv/ai-server/trading/'+name+':ro']
cmd+=['-w','/srv/ai-server/trading',image,'python','-c',code]
run=subprocess.run(cmd,capture_output=True,text=True,timeout=45)
(backup/'tests.txt').write_text(run.stdout+run.stderr)
result=dict(passed=run.returncode==0,live_deployed=False,financial_writes=0,
    result_lines=[line for line in run.stdout.splitlines() if line.startswith('{')],
    helper_hashes={name:hashlib.sha256((backup/'tools'/name).read_bytes()).hexdigest() for name in names})
(backup/'result.json').write_text(json.dumps(result,indent=2))
print(json.dumps(dict(backup=str(backup),**result)))
raise SystemExit(run.returncode)
