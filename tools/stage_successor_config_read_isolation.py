"""Read-only Linux stage; never installs code, changes policy or sends orders."""
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
from tools.deploy_successor_ui_status import command,sha,atomic,ROOT

STAGE=Path('/tmp/successor_config_read_isolation_stage')
FILES=('execution_layer_v4/successor_demo_gateway_v2.py','execution_layer_v4/successor_demo_consumer_v2.py',
       'execution_layer_v4/tests/test_successor_consumer_parallel_v2.py',
       'execution_layer_v4/tests/test_successor_config_read_isolation_v2.py')
PARENT='successor_protection_lot_20261008T083955Z'


def main():
    parent=json.loads((ROOT/'backups'/PARENT/'proof.json').read_text())
    old=json.loads((ROOT/'backups'/PARENT/'staging-proof.json').read_text())
    if not parent.get('passed') or parent.get('tests')!=111 or old.get('tests')!=328:
        raise ValueError('exact_installed111_stage328_parent_required')
    for rel in FILES[:2]:
        if sha(ROOT/rel)!=parent['installed_hashes'].get(rel,old['baseline'].get(rel)):
            # Consumer is unchanged by lot patch; exact approved early parent.
            early=json.loads((ROOT/'backups/successor_early_preflight_20261008T082021Z/proof.json').read_text())
            if sha(ROOT/rel)!=early['installed_hashes'].get(rel):raise ValueError('parent_source_drift')
    image=command('sudo','docker','inspect','--format','{{.Image}}','ix-trading-v4-manager-1')
    modules=list(dict.fromkeys(old['modules']+['execution_layer_v4.tests.test_successor_config_read_isolation_v2']))
    b=ROOT/'backups'/('successor_config_read_isolation_staging_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir()
    # Retain this exact test container until logs/proof are archived. Losing a
    # CLI observation must not erase terminal test evidence or trigger a rerun.
    cmd=['sudo','docker','run','--name',b.name,'--cidfile',str(b/'container-id'),
        '--network','none','--user','1000:1000',
        '-v',str(ROOT)+':/srv/ai-server/trading:ro','-w','/srv/ai-server/trading']
    # New test cannot be mounted as a new file beneath the read-only root.
    # Overlay an isolated copy of the existing test directory instead.
    tests=b/'tests';shutil.copytree(ROOT/'execution_layer_v4/tests',tests,
        ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for rel in FILES[2:]:shutil.copy2(STAGE/Path(rel).name,tests/Path(rel).name)
    cmd+=['-v',str(tests)+':/srv/ai-server/trading/execution_layer_v4/tests:ro']
    for rel in FILES[:2]:cmd+=['-v',str(STAGE/Path(rel).name)+':/srv/ai-server/trading/'+rel+':ro']
    r=subprocess.run(cmd+[image,'python','-m','unittest',*modules],capture_output=True,text=True,timeout=600)
    log=r.stdout+r.stderr;(b/'tests.txt').write_text(log)
    match=re.search(r'Ran (\d+) tests',log);count=int(match[1]) if match else 0
    proof=dict(passed=r.returncode==0 and count==338 and 'skipped=' not in log,tests=count,skips=0,
        baseline={rel:sha(ROOT/rel) for rel in FILES if (ROOT/rel).exists()},
        hashes={rel:sha(STAGE/Path(rel).name) for rel in FILES},modules=modules,parent_backup=PARENT,
        network='none',exchange_writes=0,canonical_code_changed=False)
    atomic(b/'proof.json',proof);print(json.dumps(dict(proof=str(b/'proof.json'),**proof)),flush=True)
    if not proof['passed']:raise SystemExit(1)


if __name__=='__main__':main()
