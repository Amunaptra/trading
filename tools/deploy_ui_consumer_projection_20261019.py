"""One pinned UI file only; atomic backup/rollback and UI-worker HUP."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/v4_ui_consumer_projection_20261019')
REL='execution_layer_v4/ui/app.py'
OLD='a77f9fa23c1fedcb8fa73114d6ffe9b840e119f74e30d85aa185dc85b34badf8'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def replace(source,target):
    props=target.stat();fd,name=tempfile.mkstemp(prefix='.ui_projection_',dir=target.parent)
    with os.fdopen(fd,'wb') as f:f.write(source.read_bytes());f.flush();os.fsync(f.fileno())
    os.chmod(name,props.st_mode&0o777);os.chown(name,props.st_uid,props.st_gid);os.replace(name,target)
def main():
    p=argparse.ArgumentParser();p.add_argument('--rollback',type=Path);a=p.parse_args()
    if a.rollback:
        b=a.rollback.resolve()
        if b.parent!=ROOT/'backups' or not b.name.startswith('v4_ui_consumer_projection_'):raise ValueError('backup_scope')
        r=json.loads((b/'deployment.json').read_bytes())
        if sha(ROOT/REL)!=r['installed_sha256'] or sha(b/REL)!=OLD:raise ValueError('rollback_drift')
        replace(b/REL,ROOT/REL)
        subprocess.run(['docker','kill','--signal=HUP','ix-trading-v4-ui-1'],check=True)
        print('UI-only rollback complete');return
    if sha(ROOT/REL)!=OLD:raise ValueError('live_preimage_drift')
    tests=json.loads(subprocess.check_output(['docker','exec','ix-trading-v4-ui-1','cat',str(STAGE/'tests.json')]))
    if tests['tests_run']!=30 or tests['failures'] or tests['errors'] or tests['skipped']:raise ValueError('image_tests_required')
    staged=STAGE/'app.py'
    if sha(staged)!=tests['app_sha256']:raise ValueError('untested_source')
    compile(staged.read_bytes(),'staged_ui','exec')
    pinned=json.loads((ROOT/'backups/demo_evidence_capacity_20261019T051617Z/deployment.json').read_bytes())
    unchanged={**pinned['unchanged_pins'],**pinned['installed']}
    for extra in ['execution_layer_v4/successor_demo_consumer_v2.py',
                  'execution_layer_v4/src/successor_risk_allocator_v2.py']:
        if (ROOT/extra).exists():unchanged[extra]=sha(ROOT/extra)
    for rel,pin in unchanged.items():
        if sha(ROOT/rel)!=pin:raise ValueError('engine_drift:'+rel)
    status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_bytes())
    pid=status['demo_quotes']['price_evidence']['process_id']
    b=ROOT/'backups'/('v4_ui_consumer_projection_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    target=b/REL;target.parent.mkdir(parents=True);shutil.copy2(ROOT/REL,target)
    shutil.copy2(Path(__file__),b/'deploy_or_rollback.py')
    if sha(ROOT/REL)!=OLD or sha(target)!=OLD:raise ValueError('preimage_concurrent_change')
    replace(staged,ROOT/REL)
    try:
        for rel,pin in unchanged.items():
            if sha(ROOT/rel)!=pin:raise ValueError('engine_changed:'+rel)
    except BaseException:
        replace(target,ROOT/REL);raise
    receipt=dict(installed_at=datetime.now(timezone.utc).isoformat(),backup=str(b),
        previous_sha256=OLD,installed_sha256=sha(ROOT/REL),tests=tests,
        unchanged_engine_pins=unchanged,consumer_pid_before=pid,
        consumer_epoch_before=status['counters']['started_at_ms'],
        ui_only=True,engine_reloaded=False,exchange_requests=0)
    with (b/'deployment.json').open('x') as f:json.dump(receipt,f,indent=2)
    with (STAGE/'deployment.json').open('x') as f:json.dump(receipt,f,indent=2)
    subprocess.run(['docker','kill','--signal=HUP','ix-trading-v4-ui-1'],check=True)
    print(json.dumps(receipt))
if __name__=='__main__':main()
