"""Isolated tests and immutable actual-income replay, without live installation."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/funding_projection_stage')
FILES=('successor_funding_projection.py','test_successor_funding_projection.py',
       'reconcile_successor_funding.py','test_successor_funding_reconciliation.py')

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    b=ROOT/'backups'/('funding_projection_stage_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    b.mkdir()
    for name in FILES:shutil.copy2(STAGE/name,b/name)
    reports=sorted((ROOT/'research_lab/reports').glob('successor_funding_reconciliation_*.json'))
    if not reports:raise ValueError('actual_income_receipt_required')
    receipt=reports[-1];shutil.copy2(receipt,b/'income_receipt.json')
    shutil.copy2(ROOT/'research_lab/reports/v4_closed_trades_db_read_model.json',b/'closed_read_model.json')
    image=subprocess.check_output(['docker','inspect','--format={{.Image}}','ix-trading-v4-sync-1'],text=True).strip()
    code="""
import sys,json,time,importlib.util,unittest
from pathlib import Path
import tools,execution_layer_v4.src,execution_layer_v4.tests
tools.__path__=['/probe',*tools.__path__]
execution_layer_v4.src.__path__=['/probe',*execution_layer_v4.src.__path__]
execution_layer_v4.tests.__path__=['/probe',*execution_layer_v4.tests.__path__]
names=['execution_layer_v4.tests.test_successor_funding_projection','tools.test_successor_funding_reconciliation']
r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(names))
if not r.wasSuccessful() or r.skipped or r.testsRun!=21:sys.exit(1)
from execution_layer_v4.src.successor_funding_projection import index_receipt,project
receipt=json.loads(Path('/probe/income_receipt.json').read_text())
rows=json.loads(Path('/probe/closed_read_model.json').read_text())['closed_trades']
index,asof=index_receipt(receipt,int(time.time()*1000))
matches=[]
for row in rows:
 out=project(row,index,asof)
 if any(out[k]!=v for k,v in row.items()):raise ValueError('financial_row_mutated')
 if 'funding_reconciliation' in out:
  matches.append(dict(id=row['id'],candidate_id=row['successor_candidate_id'],canonical_net_pnl=row.get('net_pnl_usdt'),**out['funding_reconciliation']))
if not matches:raise ValueError('no_actual_exact_joins')
print('REPLAY_RESULT '+json.dumps(dict(tests=r.testsRun,skips=0,matched_closed_count=len(matches),matches=matches)))
"""
    run=subprocess.run(['docker','run','--rm','-i','--network','none','--read-only','--memory','512m',
        '--tmpfs','/tmp:rw,size=128m','-e','PYTHONDONTWRITEBYTECODE=1',
        '-v',str(ROOT)+':/srv/ai-server/trading:ro','-v',str(b)+':/probe:ro',
        '-w','/srv/ai-server/trading','--entrypoint','python',image,'-'],
        input=code,text=True,capture_output=True,timeout=60)
    (b/'tests-replay.txt').write_text(run.stdout+run.stderr)
    if run.returncode:raise ValueError('isolated_replay_failed:'+str(b))
    replay=json.loads(next(line[len('REPLAY_RESULT '):] for line in run.stdout.splitlines() if line.startswith('REPLAY_RESULT ')))
    proof=dict(image=image,network='none',canonical_root_read_only=True,source_hashes={n:sha(b/n) for n in FILES},
               income_receipt=str(receipt),income_receipt_sha256=sha(b/'income_receipt.json'),
               read_model_sha256=sha(b/'closed_read_model.json'),exchange_writes=0,financial_writes=0,
               installed=False,recurring_refresh_installed=False,**replay)
    (b/'proof.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(dict(backup=str(b),tests=21,skips=0,matched_closed_count=replay['matched_closed_count'],installed=False)))

if __name__=='__main__':main()
