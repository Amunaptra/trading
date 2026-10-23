"""Read-only maintenance preflight inside the existing V4 sync container."""
from contextlib import closing
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time

ROOT=Path('/srv/ai-server/trading')
sys.path.insert(0,str(ROOT))
from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
from execution_layer_v4.successor_demo_gateway_v2 import data

settings=json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text())
client=DemoTransport(settings)
positions=data(client.demo_get('/fapi/v3/positionRisk'))
orders=data(client.demo_get('/fapi/v1/openAlgoOrders'))
if not isinstance(positions,list) or not isinstance(orders,list):raise ValueError('complete_exchange_lists_required')
opened=[r for r in positions if Decimal(r['positionAmt'])!=0]
ledger=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
with closing(sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
    db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
    rows=list(db.execute("SELECT candidate,symbol,state,payload FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED')"))
    active=[dict(candidate=c,symbol=s,state=t,verified_protection=bool(json.loads(p).get('verified_protection'))) for c,s,t,p in rows]
    db.rollback()
expected=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
pids=[]
for proc in Path('/proc').iterdir():
    if not proc.name.isdigit():continue
    try:parts=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
    except (OSError,UnicodeError):continue
    if parts==expected:pids.append(int(proc.name))
files=('execution_layer_v4/successor_demo_gateway_v2.py','execution_layer_v4/src/successor_demo_quotes_v2.py',
       'execution_layer_v4/tests/test_successor_read_recovery_v2.py',
       'execution_layer_v4/config/settings.json','execution_layer_v4/config/successor_demo_activation_v2.json')
result=dict(observed_at_ms=int(time.time()*1000),signed_get_requests=2,financial_writes=0,
    source_sha256={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files},
    active_reservations=active,exact_consumer_pids=pids,
    exchange_positions=[dict(symbol=r['symbol'],quantity=r['positionAmt'],position_side=r.get('positionSide')) for r in opened],
    open_protection_orders=[{k:r.get(k) for k in ('symbol','side','orderType','algoId','clientAlgoId','triggerPrice','quantity','reduceOnly')} for r in orders],
    maintenance_flat=not opened and not active,
    activation_changed=False,collector_or_other_service_changed=False)
print(json.dumps(result,sort_keys=True))
