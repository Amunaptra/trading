"""Approved evidence-only publish and protected consumer-only reload; no API."""
import argparse
import ast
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
STAGE=Path('/tmp/demo_price_evidence_20261019')
FILES=['execution_layer_v4/src/demo_price_evidence_v1.py',
       'execution_layer_v4/src/successor_demo_quotes_v2.py',
       'execution_layer_v4/successor_demo_gateway_v2.py',
       'execution_layer_v4/config/demo_price_evidence_v1.json']
OLD={FILES[1]:'71ccb321f49ef04fbac87a8f2a1938c685b00ecdf0555c60e581fc840d593cd9',
     FILES[2]:'fc89fee5ffd93b35b7a6c5a028a8cc84d6799fb3947da9d0a9fe87ad618b6fc2'}
PINS={'execution_layer_v4/config/settings.json':'8fe46552279e5a8f98c912794ae1ff67b546a565c7e7bb87b0c1f44e3f372c95',
      'execution_layer_v4/config/successor_demo_activation_v2.json':'450011f3625b405666493d70158386d1894ec70c13d4f92cb14b585f5052ed1a',
      'execution_layer_v4/config/successor_evaluation_v2.json':'59fcad046b9c532b18f7c7243acf45e96b0f8b87ae2bcc090e1389f5c987778d',
      'data_lake/research/successor_prospective_evidence_20261018_v1/seal_v1.json':'1d55a20dbb0e08c54faec51357beb6c327a8158603388898e63ea996347799f0'}

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def docker(*args):return subprocess.check_output(['docker','exec','ix-trading-v4-manager-1',*args],timeout=20)
def methods(path):
    return {node.name:ast.dump(node,include_attributes=False) for cls in ast.parse(path.read_text()).body
            if isinstance(cls,ast.ClassDef) for node in cls.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}

def replace(source,target):
    props=target.stat() if target.exists() else (ROOT/FILES[2]).stat()
    fd,name=tempfile.mkstemp(prefix='.demo_evidence_',dir=target.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,'wb') as f:f.write(source.read_bytes());f.flush();os.fsync(f.fileno())
        os.chmod(tmp,props.st_mode&0o777);os.chown(tmp,props.st_uid,props.st_gid)
        os.replace(tmp,target)
    finally:
        if tmp.exists():tmp.unlink()

def main():
    p=argparse.ArgumentParser();p.add_argument('--rollback',type=Path);a=p.parse_args()
    guard_path=(a.rollback/'reload_guard.py') if a.rollback else STAGE/'reload_guard.py'
    spec=importlib.util.spec_from_file_location('prior_reload_guard',guard_path)
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)
    if a.rollback:
        backup=a.rollback.resolve()
        if backup.parent!=ROOT/'backups' or not backup.name.startswith('demo_price_evidence_'):
            raise ValueError('exact_evidence_backup_required')
        receipt=json.loads((backup/'deployment.json').read_bytes())
        for name,pin in receipt['installed'].items():
            if sha(ROOT/name)!=pin:raise ValueError('installed_drift_before_rollback')
    else:
        if (STAGE/'deployment.json').exists():raise ValueError('one_shot')
        tests=json.loads(docker('cat',str(STAGE/'tests.json')))
        if tests['tests_run']<62 or tests['failures'] or tests['errors'] or tests['skipped']:
            raise ValueError('staged_actual_image_tests_required')
        for rel in FILES[:3]:
            if tests['modules'][rel]!=sha(STAGE/rel):raise ValueError('untested_staged_bytes')
        for rel,pin in OLD.items():
            if sha(ROOT/rel)!=pin:raise ValueError('live_preimage_drift')
        for rel in (FILES[0],FILES[3]):
            if (ROOT/rel).exists():raise ValueError('new_file_already_exists')
        # Financial gateway methods, quote selection and subscription contract untouched.
        before,after=methods(ROOT/FILES[2]),methods(STAGE/FILES[2])
        for name in before:
            if name!='start_quotes' and before[name]!=after.get(name):raise ValueError('financial_method_changed:'+name)
        before,after=methods(ROOT/FILES[1]),methods(STAGE/FILES[1])
        for name in ['get','subscription_messages','consume','consume_payload','disconnect']:
            if before[name]!=after[name]:raise ValueError('quote_decision_or_subscription_changed')
        config=json.loads((STAGE/FILES[3]).read_bytes())
        if config!={'schema':'DemoPriceEvidenceConfigV1','enabled':True,'queue_records':4096,
            'segment_bytes':16777216,'total_bytes':2147483648,'max_owners':256,'post_close_ms':86400000}:
            raise ValueError('recording_config_changed')
    for rel,pin in PINS.items():
        if sha(ROOT/rel)!=pin:raise ValueError('financial_or_seal_drift:'+rel)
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
        if not 0<=time.time()*1000-status['generated_at_ms']<10000:raise ValueError('stale_consumer')
        with closing(sqlite3.connect((runtime/'successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
            db.execute('PRAGMA query_only=ON')
            owners=[(c,s,json.loads(raw)) for c,s,raw in db.execute("SELECT candidate,state,payload FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED') LIMIT 11")]
        snap=json.loads((runtime/'exchange_ui_snapshot.json').read_bytes())
        if not 0<=time.time()-datetime.fromisoformat(snap['updated_at']).timestamp()<15:
            raise ValueError('stale_existing_private_snapshot')
        protected=guard.protected_reload_boundary(owners,snap)
        processes=docker('pgrep','-af','execution_layer_v4.successor_demo_consumer_v2').decode().strip().splitlines()
        if len(processes)!=1:raise ValueError('one_consumer_required')
        pid=int(processes[0].split()[0])
        if b'execution_layer_v4.successor_demo_consumer_v2' not in docker('cat',f'/proc/{pid}/cmdline'):
            raise ValueError('exact_consumer_process')
        if a.rollback:
            for rel in OLD:replace(backup/rel,ROOT/rel)
            # New helper/config/data remain recoverable and inert: old gateway ignores them.
            proof=dict(rollback=True,backup=str(backup),restored={r:sha(ROOT/r) for r in OLD},
                       old_consumer_pid=pid,protected_boundary=protected)
        else:
            for rel,pin in {**OLD,**PINS}.items():
                if sha(ROOT/rel)!=pin:raise ValueError('concurrent_change:'+rel)
            backup=ROOT/'backups'/('demo_price_evidence_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
            backup.mkdir()
            for rel in OLD:
                dest=backup/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,dest)
            shutil.copy2(Path(__file__),backup/'deploy_or_rollback.py')
            shutil.copy2(STAGE/'reload_guard.py',backup/'reload_guard.py')
            for rel in FILES:
                replace(STAGE/rel,ROOT/rel);installed.append(rel)
            proof=dict(installed_at=datetime.now(timezone.utc).isoformat(),backup=str(backup),
                       previous=OLD,installed={r:sha(ROOT/r) for r in FILES},unchanged_pins=PINS,
                       tests=tests,old_consumer_pid=pid,old_epoch=status['counters']['started_at_ms'],
                       protected_boundary=protected,existing_private_snapshot_at=snap['updated_at'],
                       extra_recorder_exchange_requests=0,evidence_only=True,container_restart=False,
                       financial_policy_changed=False,seal_rewritten=False)
            (backup/'deployment.json').write_text(json.dumps(proof,indent=2))
            (STAGE/'deployment.json').write_text(json.dumps(proof,indent=2))
        docker('python3','-c',f'import os,signal;os.kill({pid},signal.SIGTERM)')
        print(json.dumps(proof))
    except BaseException:
        if installed and not (STAGE/'deployment.json').exists():
            for rel in OLD:
                if rel in installed:replace(backup/rel,ROOT/rel)
        raise
    finally:
        if lock.stdin:lock.stdin.close()
        lock.wait(timeout=10)

if __name__=='__main__':main()
