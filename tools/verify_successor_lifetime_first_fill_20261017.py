"""Read one known natural owner; no transport, service or ledger writes."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import time

root = Path('/srv/ai-server/trading')
candidate = 'a42421aab970801f2c687961d29c90c16c4eea2998d8c7fe67105f419ebfd4d1'
path = root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=2)) as db:
    db.execute('PRAGMA query_only=ON')
    rows = db.execute('SELECT state,payload FROM reservations WHERE candidate=?', (candidate,)).fetchall()
if len(rows) != 1:
    raise ValueError('exact_owner_required')
state, raw = rows[0]
owner = json.loads(raw)
binding = owner['binding']
legs = owner.get('verified_protection', [])
print(json.dumps(dict(observed_at_ms=int(time.time()*1000), candidate=candidate, state=state,
    quote_clock=binding.get('quote_clock'), prepared_at_ms=binding.get('prepared_at_ms'),
    verified_protection=legs, protection_verification_failed=owner.get('protection_verification_failed'),
    emergency_exit_attempted=owner.get('emergency_exit_attempted'),
    evidence_kind='RECORDED_EXCHANGE_VERIFICATION_NOT_NEW_SIGNED_QUERY',
    exchange_requests=0, runtime_changes=0), sort_keys=True))
