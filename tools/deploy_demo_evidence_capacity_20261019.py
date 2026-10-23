"""Approved recorder-only repair and guarded rollback. No exchange probe/API."""
import argparse
from contextlib import closing
from datetime import datetime,timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/demo_price_evidence_capacity_20261019')
FILES=['execution_layer_v4/src/demo_price_evidence_v1.py',
       'execution_layer_v4/config/demo_price_evidence_v1.json']
OLD={FILES[0]:'d0b2119c392e853d01d12dcde62ac36ffe739e6763ab3b7794af35c4c5d58e51',
     FILES[1]:'d62790bf9600b8863905a198a395b39986eb6a904887e5f85c66ce5c2eab1944'}
GUARD=ROOT/'backups/demo_price_evidence_20261018T214610Z/reload_guard.py'
BASE=Path('/tmp/successor_post_clock_epoch_20261017/recorder_repair_before_20261019_v1.json')

def sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024**2),b''):digest.update(block)
    return digest.hexdigest()

def docker(*args):
    return subprocess.check_output(['docker','exec','ix-trading-v4-manager-1',*args],timeout=20)

def replace(source,target):
    props=target.stat()
    fd,name=tempfile.mkstemp(prefix='.evidence_capacity_',dir=target.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,'wb') as f:f.write(source.read_bytes());f.flush();os.fsync(f.fileno())
        os.chmod(tmp,props.st_mode&0o777);os.chown(tmp,props.st_uid,props.st_gid)
        os.replace(tmp,target)
    finally:
        if tmp.exists():tmp.unlink()

def main():
    p=argparse.ArgumentParser();p.add_argument('--rollback',type=Path);a=p.parse_args()
    if a.rollback:
        backup=a.rollback.resolve()
        if backup.parent!=ROOT/'backups' or not backup.name.startswith('demo_evidence_capacity_'):
            raise ValueError('exact_backup_required')
        receipt=json.loads((backup/'deployment.json').read_bytes())
        pins=receipt['unchanged_pins'];expected=receipt['installed']
    else:
        if (STAGE/'deployment.json').exists():raise ValueError('one_shot')
        baseline=json.loads(BASE.read_bytes())
        pins={k:v for k,v in baseline['source_financial_pins'].items() if k not in FILES}
        expected=OLD
        tests=json.loads(docker('cat',str(STAGE/'tests.json')))
        if tests['tests_run']<67 or tests['failures'] or tests['errors'] or tests['skipped']:
            raise ValueError('actual_image_tests_required')
        if tests['helper_sha256']!=sha(STAGE/'demo_price_evidence_v1.py'):
            raise ValueError('untested_helper')
        config=json.loads((STAGE/'demo_price_evidence_v1.json').read_bytes())
        original=json.loads((ROOT/FILES[1]).read_bytes())
        if config!=dict(original,total_bytes=256*1024**3):raise ValueError('capacity_only_config_change')
        compile((STAGE/'demo_price_evidence_v1.py').read_bytes(),'staged_recorder','exec')
    for rel,pin in {**pins,**expected}.items():
        if sha(ROOT/rel)!=pin:raise ValueError('preimage_or_financial_drift:'+rel)
    spec=importlib.util.spec_from_file_location('reload_guard',GUARD)
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)
    directory=ROOT/'data_lake/research/demo_price_evidence_v1'
    # Old journal is quota-stopped; hash audit bytes before taking writer lock.
    journal={f.name:dict(bytes=f.stat().st_size,sha256=sha(f)) for f in directory.glob('*.jsonl')}
    code="""import fcntl,sys,time
f=open('/tmp/execution-layer-v4-write.lock','a+');end=time.monotonic()+20
while True:
 try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);break
 except BlockingIOError:
  if time.monotonic()>end:raise RuntimeError('lock_timeout')
  time.sleep(.1)
print('LOCKED',flush=True);sys.stdin.readline()
"""
    lock=subprocess.Popen(['docker','exec','-i','ix-trading-v4-manager-1','python3','-c',code],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    installed=[]
    try:
        if lock.stdout.readline().strip()!='LOCKED':raise ValueError('writer_lock_required')
        runtime=ROOT/'execution_layer_v4/runtime'
        status=json.loads((runtime/'successor_demo_consumer_v2.json').read_bytes())
        if not 0<=time.time()*1000-status['generated_at_ms']<10000:raise ValueError('fresh_consumer_required')
        if not a.rollback and status['demo_quotes']['price_evidence']['error']!='ValueError:evidence_quota_exhausted_no_deletion':
            raise ValueError('observed_quota_failure_required')
        with closing(sqlite3.connect((runtime/'successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
            db.execute('PRAGMA query_only=ON')
            owners=[(c,s,json.loads(raw)) for c,s,raw in db.execute(
                "SELECT candidate,state,payload FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED') LIMIT 11")]
        snap=json.loads((runtime/'exchange_ui_snapshot.json').read_bytes())
        if not 0<=time.time()-datetime.fromisoformat(snap['updated_at']).timestamp()<15:
            raise ValueError('fresh_existing_private_snapshot_required')
        protected=guard.protected_reload_boundary(owners,snap)
        processes=docker('pgrep','-af','execution_layer_v4.successor_demo_consumer_v2').decode().strip().splitlines()
        if len(processes)!=1:raise ValueError('one_consumer_required')
        pid=int(processes[0].split()[0])
        if b'execution_layer_v4.successor_demo_consumer_v2' not in docker('cat',f'/proc/{pid}/cmdline'):
            raise ValueError('exact_consumer_process')
        for rel,pin in {**pins,**expected}.items():
            if sha(ROOT/rel)!=pin:raise ValueError('concurrent_change:'+rel)
        if a.rollback:
            for rel in FILES:replace(backup/rel,ROOT/rel)
            proof=dict(rollback=True,backup=str(backup),protected_boundary=protected,old_consumer_pid=pid)
        else:
            backup=ROOT/'backups'/('demo_evidence_capacity_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
            backup.mkdir()
            for rel in FILES:
                saved=backup/rel;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,saved)
            shutil.copy2(Path(__file__),backup/'deploy_or_rollback.py')
            (backup/'journal_manifest_before.json').write_text(json.dumps(journal,indent=2))
            (backup/'consumer_before.json').write_text(json.dumps(status,indent=2))
            (backup/'snapshot_before.json').write_text(json.dumps(snap,indent=2))
            for rel in FILES:
                replace(STAGE/Path(rel).name,ROOT/rel);installed.append(rel)
            proof=dict(installed_at=datetime.now(timezone.utc).isoformat(),backup=str(backup),
                previous=OLD,installed={rel:sha(ROOT/rel) for rel in FILES},unchanged_pins=pins,
                old_consumer_pid=pid,old_epoch=status['counters']['started_at_ms'],
                protected_boundary=protected,existing_private_snapshot_at=snap['updated_at'],
                tests=tests,prior_delta_capture_sha256=sha(BASE),evidence_only=True,
                financial_policy_changed=False,seal_rewritten=False,container_restart=False,
                extra_recorder_exchange_requests=0,journal_files_preserved=len(journal))
            (backup/'deployment.json').write_text(json.dumps(proof,indent=2))
            (STAGE/'deployment.json').write_text(json.dumps(proof,indent=2))
        docker('python3','-c',f'import os,signal;os.kill({pid},signal.SIGTERM)')
        print(json.dumps(proof))
    except BaseException:
        if installed and not (STAGE/'deployment.json').exists():
            for rel in installed:replace(backup/rel,ROOT/rel)
        raise
    finally:
        if lock.stdin:lock.stdin.close()
        lock.wait(timeout=10)

if __name__=='__main__':main()
