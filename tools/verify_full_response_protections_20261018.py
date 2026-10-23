"""Recheck existing private snapshot/owners after reload, without exchange IO."""
from contextlib import closing
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
import sys
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_exit_observations_20261018_full_response')


def main():
    sys.path.insert(0,str(STAGE))
    from deploy_exit_full_response_20261018 import protected_reload_boundary
    rt=ROOT/'execution_layer_v4/runtime'
    snapshot=json.loads((rt/'exchange_ui_snapshot.json').read_bytes())
    if not 0<=time.time()-datetime.fromisoformat(snapshot['updated_at']).timestamp()<20:
        raise ValueError('fresh_existing_snapshot_required')
    with closing(sqlite3.connect((rt/'successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        rows=[(cid,state,json.loads(raw)) for cid,state,raw in db.execute("SELECT candidate,state,payload FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED') LIMIT 11")]
    matches=protected_reload_boundary(rows,snapshot)
    proof=dict(observed_at=datetime.now(timezone.utc).isoformat(),snapshot_at=snapshot['updated_at'],
        positions=len(snapshot['positions']),orders=len(snapshot['open_orders']),protected=matches,
        existing_private_reads_only=True,exchange_requests=0,runtime_changes=0)
    with (STAGE/'post_reload_protections_v1.json').open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
