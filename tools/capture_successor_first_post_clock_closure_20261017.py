"""Bounded single-owner closure evidence, read-only, no exchange client."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import time

root=Path('/srv/ai-server/trading')
candidate='a42421aab970801f2c687961d29c90c16c4eea2998d8c7fe67105f419ebfd4d1'
def read_row(path, table, columns):
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON')
        row=db.execute('SELECT '+columns+' FROM '+table+' WHERE candidate=?',(candidate,)).fetchone()
    if row is None:
        return None
    if any(isinstance(v,str) and len(v.encode())>131072 for v in row):
        raise ValueError('owner_evidence_bound')
    return row
state,payload=read_row(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3','reservations','state,payload')
owner=json.loads(payload)
keys=('candidate_id','symbol','side','submitted_at_ms','signal_plan','binding',
      'entry_order','exit_order','exit_orders','exit_progress','verified_protection',
      'protection_history','execution_incident','external_closure','recovery_failure',
      'protection_verification_failed','emergency_exit_attempted','original_stop_price')
attempt=read_row(root/'execution_layer_v4/runtime/successor_attempts_v2.sqlite3','attempts','payload')
peaks=json.loads((root/'execution_layer_v4/runtime/profit_lock_peaks.json').read_bytes())
matches={k:v for k,v in peaks.get('peaks',{}).items() if candidate in k}
print(json.dumps(dict(observed_at_ms=int(time.time()*1000),state=state,
    owner={k:owner[k] for k in keys if k in owner},
    attempt=json.loads(attempt[0]) if attempt else None,recorded_mark_excursions=matches,
    exchange_requests=0,runtime_changes=0,financial_writes=0),sort_keys=True))
