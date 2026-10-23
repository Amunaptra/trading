"""Observe installed worker/quote contracts without API calls or trading writes."""
from contextlib import closing
import hashlib
import inspect
import json
from pathlib import Path
import sqlite3
import sys
import time

ROOT=Path('/srv/ai-server/trading');sys.path.insert(0,str(ROOT))
from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
from execution_layer_v4.src.successor_demo_binding_v2 import original_quote_deadline

status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
expected=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
pids=[]
for proc in Path('/proc').iterdir():
    if not proc.name.isdigit():continue
    try:args=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
    except (OSError,UnicodeError):continue
    if args==expected:pids.append(int(proc.name))
now=int(time.time()*1000);started=status['counters']['started_at_ms']
if len(pids)!=1 or type(started)is not int or not 0<=now-status['generated_at_ms']<10000:
    raise ValueError('one_fresh_started_consumer_required')
path=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
    db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
    rows=db.execute("SELECT candidate,state,payload FROM reservations WHERE state IN "
        "('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED','CLOSED','EXPIRED_UNSENT','TERMINAL_REJECTED','TERMINAL_ZERO_FILL') "
        "AND expires>=? LIMIT 1001",(started,)).fetchall()
    db.rollback()
if len(rows)>1000:raise ValueError('recent_owner_bound')
recent=[]
for cid,state,raw in rows:
    owner=json.loads(raw);binding=owner['binding'];clock=binding.get('quote_clock')
    if binding['prepared_at_ms']<started:continue
    if clock is not None:original_quote_deadline(binding)
    recent.append(dict(candidate=cid,state=state,quote_clock=clock,
        unsent_expiry_evidence=owner.get('unsent_expiry_evidence'),claim_token_persisted='claim_token' in owner))
names=('execution_layer_v4/src/successor_demo_binding_v2.py','execution_layer_v4/src/successor_reservations_v2.py',
       'execution_layer_v4/src/successor_dispatch_v2.py','execution_layer_v4/config/settings.json',
       'execution_layer_v4/config/successor_demo_activation_v2.json','research_lab/cpc_successor_v1/entry_window_v2.py',
       'execution_layer_v4/successor_demo_gateway_v2.py','execution_layer_v4/src/successor_demo_quotes_v2.py')
q=status.get('demo_quotes') or {}
print(json.dumps(dict(observed_at_ms=now,exact_consumer_pids=pids,consumer_started_at_ms=started,
    status_age_ms=now-status['generated_at_ms'],state=status['state'],orders_enabled=status['orders_enabled'],
    quote_connections=q.get('connected_connection_count'),quote_connection_count=q.get('connection_count'),
    fresh_quote_symbols=q.get('fresh_symbol_count'),quote_symbol_count=q.get('symbol_count'),
    active_reservations=status.get('active_reservations'),recent_natural_owners=recent,
    natural_post_repair_owner_count=len(recent),
    live_claim_capability_supported='claim_token' in inspect.signature(SuccessorReservations.expire_not_sent).parameters,
    final_quote_boundary_clock_supported='clock_fn' in inspect.signature(SuccessorReservations.begin_post).parameters,
    code_sha256={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in names},
    exchange_requests=0,financial_writes=0,runtime_changes=0),sort_keys=True))
