"""Install the image-tested execution repair; retain recovery pause and all claims."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import time
from datetime import datetime, timezone

ROOT=Path('/srv/ai-server/trading')
STAGE=Path('/tmp/successor_emergency_repair_20261019')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def main():
    assert os.readlink('/proc/self/ns/mnt')=='mnt:[4026532620]'
    from tools.repair_successor_velvet_incident import maintenance_lock
    expected=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
    proof=json.loads((STAGE/'tests.json').read_text())
    assert proof['passed'] and proof['tests']==170 and proof['skips']==0
    assert proof['production_unchanged'] and proof['network_denied'] and proof['production_writes_denied']
    files=proof['staged_hashes']
    for relative,digest in files.items():
        source=STAGE/Path(relative).name
        assert sha(source)==digest,relative
        compile(source.read_bytes(),str(ROOT/relative),'exec')
    with maintenance_lock():
        for relative,digest in proof['before_hashes'].items():
            assert sha(ROOT/relative)==digest, 'concurrent_change:'+relative
        status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
        assert 0<=int(time.time()*1000)-status['generated_at_ms']<10000
        # No blanket enable: the known venue incident must remain fail-closed.
        assert status.get('state')=='ENTRY_PAUSED_RECOVERY_REQUIRED',status.get('state')
        pids=[]
        for proc in Path('/proc').iterdir():
            if not proc.name.isdigit():continue
            try:parts=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
            except (OSError,UnicodeError):continue
            if parts==expected:pids.append(int(proc.name))
        assert len(pids)==1, pids
        from tools.successor_writer_namespace import singleton_owner
        stat=Path('/tmp/successor-v4-consumer-v2.lock').stat()
        assert singleton_owner(Path('/proc/locks').read_text(),
            (os.major(stat.st_dev),os.minor(stat.st_dev),stat.st_ino))==pids[0]
        backup=ROOT/'backups'/('successor_emergency_repair_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir()
        before={relative:sha(ROOT/relative) for relative in files}
        for relative,digest in before.items():
            if digest is not None:
                target=backup/relative;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(ROOT/relative,target)
        for relative in proof['before_hashes']:
            if '/config/' in relative:
                target=backup/relative;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(ROOT/relative,target)
        with sqlite3.connect(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3') as source:
            with sqlite3.connect(backup/'reservations_EVIDENCE_ONLY.sqlite3') as target:source.backup(target)
        shutil.copy2(STAGE/'tests.json',backup/'image_tests.json')
        shutil.copy2(STAGE/'linux-tests.txt',backup/'linux-tests.txt')
        receipt=dict(schema_version='SuccessorExecutionRepairDeploymentV1',
            before_hashes=proof['before_hashes'],installed_hashes=files,old_consumer_pid=pids[0],
            old_consumer_epoch=status.get('counters',{}).get('started_at_ms'),backup=str(backup),
            strategy_policy_changed=False,financial_execution_repair=True,
            original_seal_unchanged=True,ledger_restore_forbidden=True,
            tests=170,skips=0,installed=False,consumer_signaled=False)
        (backup/'deployment.json').write_text(json.dumps(receipt,indent=2))
        for relative in files:
            target=ROOT/relative;target.parent.mkdir(parents=True,exist_ok=True)
            pending=target.with_name(target.name+'.emergency-repair-stage')
            shutil.copy2(STAGE/Path(relative).name,pending)
            os.chmod(pending,target.stat().st_mode&0o777 if target.exists() else 0o644)
            pending.replace(target)
        assert all(sha(ROOT/r)==h for r,h in files.items())
        assert all(sha(ROOT/r)==h for r,h in proof['before_hashes'].items() if '/config/' in r)
        receipt['installed']=True
        (backup/'deployment.json').write_text(json.dumps(receipt,indent=2))
        os.kill(pids[0],signal.SIGTERM)
        receipt['consumer_signaled']=True
        (backup/'deployment.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt))


if __name__=='__main__':main()
