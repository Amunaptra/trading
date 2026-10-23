"""Prepared rollback only. Do not run without an actual rollback decision."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_closed_projection_deploy_20261018')


def main():
    proof=json.loads((STAGE/'deployment_v1.json').read_bytes())
    target=ROOT/'execution_layer_v4/lifecycle_reconcile_once.py'
    backup=Path(proof['backup_file'])
    if not backup.resolve().is_relative_to(ROOT/'backups') or backup.is_symlink() or target.is_symlink():
        raise ValueError('explicit_backup_target_required')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    if sha(target)!=proof['installed_sha256'] or sha(backup)!=proof['previous_sha256']:
        raise ValueError('rollback_version_drift')
    compile(backup.read_bytes(),str(target),'exec')
    descriptor,name=tempfile.mkstemp(prefix='.rollback_closed_projection_',suffix='.py',dir=target.parent)
    os.close(descriptor);temporary=Path(name)
    try:
        shutil.copy2(backup,temporary)
        original=target.stat();os.chown(temporary,original.st_uid,original.st_gid)
        if sha(target)!=proof['installed_sha256']:raise ValueError('rollback_publication_drift')
        os.replace(temporary,target)
        fd=os.open(target.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    finally:
        if temporary.exists():temporary.unlink()
    print(json.dumps(dict(restored_file=str(target),sha256=sha(target),restart_performed=False)))


if __name__=='__main__':main()
