"""Read-only mount/lock identities; no API, lock acquire, or process mutation."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

ROOT = Path('/mnt/SlotEng/Project/trading')
CONTAINERS = ('ix-trading-v4-manager-1', 'ix-trading-v4-sync-1')
CODE = '''
import json,os
from pathlib import Path
paths=['/tmp/execution-layer-v4-write.lock','/srv/ai-server/trading/execution_layer_v4/runtime/successor_reservations_v2.sqlite3']
result={}
for name in paths:
 p=Path(name)
 if p.exists():
  s=p.stat();result[name]=dict(device=s.st_dev,inode=s.st_ino)
 else:result[name]=None
result['mount_namespace']=os.readlink('/proc/self/ns/mnt')
print(json.dumps(result))
'''


def main():
    evidence = {}
    for name in CONTAINERS:
        result = subprocess.run(['sudo', 'docker', 'exec', name, 'python', '-c', CODE],
                                capture_output=True, text=True, check=True, timeout=15)
        evidence[name] = json.loads(result.stdout)
    manager, sync = [evidence[n] for n in CONTAINERS]
    lock = '/tmp/execution-layer-v4-write.lock'
    ledger = '/srv/ai-server/trading/execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    proof = dict(at_utc=datetime.now(timezone.utc).isoformat(), containers=evidence,
        container_tmp_locks_distinct=manager[lock] is not None and sync[lock] is not None
            and manager[lock] != sync[lock],
        financial_ledger_shared=manager[ledger] is not None and manager[ledger] == sync[ledger],
        exchange_calls=0, exchange_writes=0, locks_acquired=0, process_changes=0,
        doctrine='FINANCIAL_MAINTENANCE_RUNS_IN_ACTUAL_MANAGER_WRITER_NAMESPACE')
    path = ROOT / 'research_lab/reports' / ('successor_writer_lock_namespaces_' +
                                         datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '.json')
    path.write_text(json.dumps(proof, indent=2) + '\n')
    print(json.dumps(dict(report=str(path), **proof)))


if __name__ == '__main__':
    main()
