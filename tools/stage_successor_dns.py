"""Actual-image, network-disabled transport stage; canonical runtime untouched."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
from tools.deploy_successor_ui_status import command, sha, atomic, ROOT

STAGE=Path('/tmp/successor_dns_stage')
FILES=('execution_layer_v4/src/successor_demo_transport_v2.py',
       'execution_layer_v4/src/successor_demo_dns_v2.py',
       'execution_layer_v4/tests/test_successor_demo_dns_v2.py')
PREIMAGE='178c83f352292093761937f2ca72ca19fdb5daf365a0b6a0fbf84f207f96b9d9'
PARENT='successor_session_idle_20261007T231209Z'
SUITE_PARENT='successor_config_read_isolation_20261008T101021Z'


def main():
    parent=json.loads((ROOT/'backups'/PARENT/'proof.json').read_text())
    suite=json.loads((ROOT/'backups'/SUITE_PARENT/'staging-proof.json').read_text())
    if (parent.get('passed') is not True or parent.get('tests')!=88
            or parent.get('installed_hashes',{}).get(FILES[0])!=PREIMAGE
            or sha(ROOT/FILES[0])!=PREIMAGE or suite.get('passed') is not True
            or suite.get('tests')!=338 or suite.get('skips')!=0):
        raise ValueError('exact_transport_and_full_suite_parents_required')
    if any((ROOT/rel).exists() for rel in FILES[1:]):
        raise ValueError('new_dns_source_or_test_already_exists')
    baseline={FILES[0]:sha(ROOT/FILES[0])}
    backup=ROOT/'backups'/('successor_dns_staging_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    for folder in ('src','tests'):
        shutil.copytree(ROOT/'execution_layer_v4'/folder,backup/folder,
            ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for rel in FILES:
        shutil.copy2(STAGE/Path(rel).name,backup/Path(rel).parent.name/Path(rel).name)
    modules=list(dict.fromkeys(suite['modules']+['execution_layer_v4.tests.test_successor_demo_dns_v2']))
    image=command('sudo','docker','inspect','--format','{{.Image}}','ix-trading-v4-manager-1')
    cmd=['sudo','docker','run','--name',backup.name,'--cidfile',str(backup/'container-id'),
         '--network','none','--user','1000:1000','-v',str(ROOT)+':/srv/ai-server/trading:ro',
         '-v',str(backup/'src')+':/srv/ai-server/trading/execution_layer_v4/src:ro',
         '-v',str(backup/'tests')+':/srv/ai-server/trading/execution_layer_v4/tests:ro',
         '-w','/srv/ai-server/trading',image,'python','-m','unittest',*modules]
    result=subprocess.run(cmd,capture_output=True,text=True,timeout=600)
    log=result.stdout+result.stderr;(backup/'tests.txt').write_text(log)
    match=re.search(r'Ran (\d+) tests',log);count=int(match[1]) if match else 0
    passed=result.returncode==0 and count==354 and 'skipped=' not in log
    proof=dict(passed=passed,tests=count,skips=0,baseline=baseline,
        hashes={rel:sha(STAGE/Path(rel).name) for rel in FILES},modules=modules,
        parent_backup=PARENT,suite_parent_backup=SUITE_PARENT,network='none',
        exchange_writes=0,canonical_code_changed=False)
    atomic(backup/'proof.json',proof)
    print(json.dumps(dict(proof=str(backup/'proof.json'),**proof)),flush=True)
    if not passed:raise SystemExit(1)


if __name__=='__main__':main()
