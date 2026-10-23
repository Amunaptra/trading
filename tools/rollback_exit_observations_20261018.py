"""Prepared rollback only; deliberately never invoked by verification."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_exit_observations_20261018')


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    receipt = Path(__file__).resolve().parent/'deployment_v1.json'
    deployment = json.loads(receipt.read_bytes())
    backup = Path(deployment['backup'])
    if not backup.resolve().is_relative_to(ROOT/'backups'): raise ValueError('backup_scope')
    for name, pin in deployment['previous_sha256'].items():
        if sha(backup/name) != pin or sha(ROOT/name) != deployment['installed_sha256'][name]:
            raise ValueError('expected_versions_required')
    code = "import fcntl,sys;f=open('/tmp/execution-layer-v4-write.lock','a+');fcntl.flock(f,fcntl.LOCK_EX);print('LOCKED',flush=True);sys.stdin.readline()"
    lock = subprocess.Popen(['docker','exec','-i','ix-trading-v4-manager-1','python3','-c',code],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    try:
        if lock.stdout.readline().strip() != 'LOCKED': raise ValueError('lock_required')
        for name in deployment['previous_sha256']:
            saved=backup/name; target=ROOT/name
            fd, temporary=tempfile.mkstemp(prefix='.exit_observation_rollback_',dir=target.parent)
            os.close(fd); temp=Path(temporary); shutil.copy2(saved,temp)
            st=saved.stat();os.chown(temp,st.st_uid,st.st_gid);os.replace(temp,target)
        print(json.dumps(dict(restored=deployment['previous_sha256'], unused_helper_retained=True,
                              consumer_reload_required=True, exchange_requests=0)))
    finally:
        lock.stdin.close();lock.wait(timeout=10)


if __name__ == '__main__': main()
