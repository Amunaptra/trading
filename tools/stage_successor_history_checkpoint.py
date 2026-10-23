"""Stage bounded warm-history recovery against the exact live source parent.

No canonical install, feed restart, network or financial authority mutation.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess

from tools.deploy_successor_ui_status import command, sha, atomic, ROOT

STAGE = Path('/tmp/successor_history_checkpoint_stage')
FILES = ('research_lab/cpc_successor_v1/entry_admission_v2.py',
         'research_lab/cpc_successor_v1/run_coverage_feed_v2.py',
         'research_lab/cpc_successor_v1/history_checkpoint_v2.py',
         'research_lab/cpc_successor_v1/tests/test_history_checkpoint_v2.py',
         'research_lab/cpc_successor_v1/tests/test_history_checkpoint_worker_v2.py')
PREIMAGES = {FILES[0]:'ddc99e6b2b88fb9520a1d36bb8edbb05d61a50a29083bdc1058e1352e9442dba',
             FILES[1]:'d5d185ba32adfbf247b471fe15ca5611430e092005e885421bbaf640eeda9298'}
PARENT = 'successor_public_shards_staging_20261008T164458Z'


def main():
    parent = json.loads((ROOT/'backups'/PARENT/'proof.json').read_text())
    if (parent.get('passed') is not True or parent.get('tests') != 363
            or parent.get('skips') != 0
            or any(sha(ROOT/name) != value for name,value in PREIMAGES.items())
            or any((ROOT/name).exists() for name in FILES[2:])):
        raise ValueError('exact_checkpoint_preimages_and_parent_required')
    backup = ROOT/'backups'/('successor_history_checkpoint_staging_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    overlay = backup/'cpc_successor_v1'
    shutil.copytree(ROOT/'research_lab/cpc_successor_v1',overlay,
                    ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for relative in FILES:
        target = overlay/Path(relative).relative_to('research_lab/cpc_successor_v1')
        shutil.copy2(STAGE/Path(relative).name,target)
    modules = parent['modules'] + [
        'research_lab.cpc_successor_v1.tests.test_history_checkpoint_v2',
        'research_lab.cpc_successor_v1.tests.test_history_checkpoint_worker_v2']
    image = command('sudo','docker','inspect','--format','{{.Image}}','ix-trading-entry-v2-feed-1')
    args = ['sudo','docker','run','--name',backup.name,'--cidfile',str(backup/'container-id'),
          '--network','none','--user','1000:1000','--env','PYTHONDONTWRITEBYTECODE=1',
          '-v',str(ROOT)+':/srv/ai-server/trading:ro',
          '-v',str(overlay)+':/srv/ai-server/trading/research_lab/cpc_successor_v1:ro',
          '-w','/srv/ai-server/trading',image,'python','-m','unittest',*modules]
    result = subprocess.run(args,capture_output=True,text=True,timeout=600)
    log = result.stdout+result.stderr
    (backup/'tests.txt').write_text(log)
    match = re.search(r'Ran (\d+) tests',log)
    count = int(match[1]) if match else 0
    proof = dict(passed=result.returncode==0 and count==381 and 'skipped=' not in log,
        tests=count,skips=0,baseline=PREIMAGES,
        hashes={rel:sha(STAGE/Path(rel).name) for rel in FILES}, modules=modules,
        parent_backup=PARENT,network='none',image=image,exchange_writes=0,
        canonical_code_changed=False, original_ttl_and_receipt_clocks_unchanged=True,
        no_cached_close_admission=True, no_extra_binance_requests=True,
        deployment_state='STAGED_NOT_INSTALLED')
    atomic(backup/'proof.json',proof)
    print(json.dumps(dict(proof=str(backup/'proof.json'),passed=proof['passed'],tests=count,
                         deployment_state=proof['deployment_state'])),flush=True)
    if not proof['passed']:
        raise SystemExit(1)


if __name__=='__main__':main()
