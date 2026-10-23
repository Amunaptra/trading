"""Bounded service evidence, no exchange requests and no financial writes."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path


def markers(path,prefixes):
    with path.open('rb') as handle:
        handle.seek(0,2);size=handle.tell();handle.seek(max(0,size-4*1024*1024))
        raw=handle.read(4*1024*1024)
    return [line for line in raw.decode('utf-8',errors='replace').splitlines()
        if line.startswith(prefixes)][-24:]


def main():
    root=Path('/srv/ai-server/trading');v4=root/'execution_layer_v4'
    files=('run_sync_once.sh','run_sync_telemetry_once.sh')
    proof=dict(at_utc=datetime.now(timezone.utc).isoformat(),
        hashes={name:hashlib.sha256((v4/name).read_bytes()).hexdigest() for name in files},
        sync_markers=markers(v4/'logs/sync.log',('--- TELEMETRY_DISPATCHED','--- STEP_DONE','=== v4 sync')),
        telemetry_markers=markers(v4/'logs/sync_telemetry.log',('=== v4 telemetry','--- STEP_DONE','sync_recent_fills_once.py timeout_or_failed')),
        activity=json.loads((v4/'runtime/sync_activity.json').read_text()),
        exchange_requests=0,financial_writes=0,full_stability_proven=False)
    path=root/'research_lab/reports'/('closed_telemetry_isolation_live_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps(dict(report=str(path),**proof)))


if __name__=='__main__':main()
