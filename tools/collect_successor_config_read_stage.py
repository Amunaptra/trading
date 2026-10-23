"""Resume output collection from an already-running exact read-only test container."""
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import subprocess
import sys
from tools.deploy_successor_ui_status import command,sha,atomic,ROOT


def main():
    container=sys.argv[1];backup=Path(sys.argv[2])
    if not re.fullmatch('[a-f0-9]{12,64}',container) or backup.resolve().parent!=ROOT/'backups':
        raise ValueError('exact_live_stage_handle_required')
    info=json.loads(command('sudo','docker','inspect',container))[0]
    mounts={r['Destination']:r for r in info['Mounts']}
    base='/srv/ai-server/trading'
    if (info['State']['Running'] is not True or info['HostConfig']['NetworkMode']!='none'
            or mounts[base]['Source']!=str(ROOT) or mounts[base]['RW']
            or mounts[base+'/execution_layer_v4/tests']['Source']!=str(backup/'tests')
            or any(r['RW'] for r in info['Mounts']) or info['Config']['User']!='1000:1000'):
        raise ValueError('read_only_test_container_identity_required')
    files=('execution_layer_v4/successor_demo_gateway_v2.py','execution_layer_v4/successor_demo_consumer_v2.py',
        'execution_layer_v4/tests/test_successor_consumer_parallel_v2.py',
        'execution_layer_v4/tests/test_successor_config_read_isolation_v2.py')
    stage=Path('/tmp/successor_config_read_isolation_stage')
    baseline={rel:sha(ROOT/rel) for rel in files if (ROOT/rel).exists()}
    hashes={rel:sha(stage/Path(rel).name) for rel in files}
    # Follow the original container, not another test run. No restart/exec/order.
    r=subprocess.run(['sudo','docker','logs','--follow',container],capture_output=True,text=True,timeout=600)
    log=r.stdout+r.stderr;(backup/'tests.txt').write_text(log)
    match=re.search(r'Ran (\d+) tests',log);count=int(match[1]) if match else 0
    passed=r.returncode==0 and count==338 and bool(re.search(r'\nOK\s*$',log)) and 'skipped=' not in log
    if any(sha(ROOT/rel)!=h for rel,h in baseline.items()) or any(sha(stage/Path(rel).name)!=h for rel,h in hashes.items()):
        raise ValueError('stage_source_drift')
    proof=dict(passed=passed,tests=count,skips=0,baseline=baseline,hashes=hashes,
        parent_backup='successor_protection_lot_20261008T083955Z',network='none',
        exchange_writes=0,canonical_code_changed=False,collected_original_container=container,
        image=info['Image'],at_utc=datetime.now(timezone.utc).isoformat())
    atomic(backup/'proof.json',proof);print(json.dumps(dict(proof=str(backup/'proof.json'),**proof)),flush=True)
    if not passed:raise SystemExit(1)


if __name__=='__main__':main()
