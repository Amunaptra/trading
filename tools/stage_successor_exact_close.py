"""Isolated Linux close-projection tests, canonical code remains unchanged."""
from datetime import datetime, timezone
import hashlib,json,shutil,subprocess
from pathlib import Path
root=Path('/mnt/SlotEng/Project/trading')
stage=Path('/tmp/successor_exact_close')
backup=root/'backups'/('successor_exact_close_stage_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
backup.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
name='execution_layer_v4/sync_closed_trades_once.py'
baseline={name:sha(root/name)}
shutil.copytree(root/'execution_layer_v4/tests',backup/'tests',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
for file in ('test_closed_exact_missing_fills.py','test_closed_direct_exit_v2.py','test_closed_hot_first.py','test_closed_progress_publication.py'):
    shutil.copy2(stage/file,backup/'tests'/file)
shutil.copy2(stage/'sync_closed_trades_once.py',backup/'sync_closed_trades_once.py')
image=subprocess.check_output(['docker','inspect','--format={{.Image}}','ix-trading-v4-sync-1'],text=True).strip()
code="""import unittest,json,hashlib
from pathlib import Path
names=['exact_missing_fills','direct_exit_v2','parallel_reads','zero_pnl_fills','progress_publication','hot_first','sync_wake']
suite=unittest.defaultTestLoader.loadTestsFromNames(['execution_layer_v4.tests.test_closed_'+n for n in names])
r=unittest.TextTestRunner(verbosity=2).run(suite)
print(json.dumps(dict(tests=r.testsRun,skips=len(r.skipped),passed=r.wasSuccessful())))
from tools.test_successor_parallel_demo import validate_installed
root=Path('/srv/ai-server/trading');name='execution_layer_v4/sync_closed_trades_once.py'
successor=dict(original_hashes={name:'c17961a8b7b7c5795c9ade0f6698ce145bf13b39c9f8471a6f58db2fe6c4c7f7'},
    installed_hashes={name:hashlib.sha256((root/name).read_bytes()).hexdigest()})
chain=validate_installed(root,root/'backups/successor_entry_rejection_install_20261009T143155Z',(successor,))
print(json.dumps(dict(ancestry_passed=True,files=len(chain['hashes']))))
raise SystemExit(not(r.wasSuccessful() and r.testsRun>=33 and not r.skipped))
"""
cmd=['docker','run','--rm','--network','none','--read-only','--memory','512m','--cpus','.5','--user','1000:1000',
 '--tmpfs','/tmp:rw,exec,size=64m,mode=1777','-e','PYTHONDONTWRITEBYTECODE=1',
 '-v',str(root)+':/srv/ai-server/trading:ro',
 '-v',str(backup/'sync_closed_trades_once.py')+':/srv/ai-server/trading/'+name+':ro',
 '-v',str(backup/'tests')+':/srv/ai-server/trading/execution_layer_v4/tests:ro',
 '-w','/srv/ai-server/trading',image,'python','-c',code]
run=subprocess.run(cmd,capture_output=True,text=True,timeout=60)
(backup/'tests.txt').write_text(run.stdout+run.stderr)
result=[json.loads(line) for line in run.stdout.splitlines() if line.startswith('{')]
proof=dict(passed=run.returncode==0 and all(sha(root/n)==h for n,h in baseline.items()),baseline=baseline,
    staged_hashes={name:sha(backup/'sync_closed_trades_once.py')},results=result,network='none',exchange_requests=0,
    financial_writes=0,live_deployed=False)
(backup/'proof.json').write_text(json.dumps(proof,indent=2))
print(json.dumps(dict(backup=str(backup),**proof)))
raise SystemExit(not proof['passed'])
