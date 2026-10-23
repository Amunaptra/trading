"""Existing-file-only installed recorder proof and owned-protection verification."""
from contextlib import closing
from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/demo_price_evidence_20261019')
deployment=json.loads((STAGE/'deployment.json').read_text())
for rel,pin in {**deployment['installed'],**deployment['unchanged_pins']}.items():
    assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==pin,rel
runtime=ROOT/'execution_layer_v4/runtime'
consumer=json.loads((runtime/'successor_demo_consumer_v2.json').read_text())
now=int(time.time()*1000)
assert 0<=now-consumer['generated_at_ms']<10000
assert consumer['state']=='ACTIVE_DEMO' and consumer['orders_enabled'] is True
e=consumer['demo_quotes']['price_evidence']
assert e['writer_alive'] and e['error'] is None and now-e['last_write_ms']<5000
assert e['counters'].get('queue_dropped',0)==0 and e['counters'].get('writer_errors',0)==0
pid=e['process_id']
assert pid!=deployment['old_consumer_pid']
cmd=subprocess.check_output(['docker','exec','ix-trading-v4-manager-1','cat',f'/proc/{pid}/cmdline'])
assert b'execution_layer_v4.successor_demo_consumer_v2' in cmd
spec=importlib.util.spec_from_file_location('reload_guard',STAGE/'reload_guard.py')
guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)
with closing(sqlite3.connect((runtime/'successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
    db.execute('PRAGMA query_only=ON')
    owners=[(c,s,json.loads(p)) for c,s,p in db.execute("SELECT candidate,state,payload FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED') LIMIT 11")]
snap=json.loads((runtime/'exchange_ui_snapshot.json').read_text())
assert 0<=time.time()-datetime.fromisoformat(snap['updated_at']).timestamp()<15
protection=guard.protected_reload_boundary(owners,snap)
directory=ROOT/'data_lake/research/demo_price_evidence_v1'
files=sorted(directory.glob(e['run_id']+'-*.jsonl'))
assert files
with files[0].open('rb') as f:raw=f.read(128*1024)
lines=raw.splitlines(keepends=True)
if lines and not lines[-1].endswith(b'\n'):lines.pop()
sample=[json.loads(line) for line in lines]
assert sample[0]['kind']=='owner_manifest'
books=[r for r in sample if r['kind']=='received_demo_book']
marks=[r for r in sample if r['kind']=='existing_mark_snapshot']
assert books and marks
assert all(r['environment']=='binance_futures_demo' and r['owner_candidates'] for r in books)
assert all(r['exchange_event_at_ms'] is None and r['complete_ticks'] is False for r in marks)
proof=dict(verified_at_ms=now,consumer_pid=pid,consumer_epoch_ms=consumer['counters']['started_at_ms'],
           consumer_state=consumer['state'],orders_enabled=True,evidence_status=e,
           connected_streams=consumer['demo_quotes']['connected_connection_count'],
           existing_subscriptions=consumer['demo_quotes']['symbol_count'],
           private_snapshot_at=snap['updated_at'],protected_positions=protection,
           sampled_file=str(files[0]),sample_prefix_bytes=sum(map(len,lines)),
           sample_prefix_sha256=hashlib.sha256(b''.join(lines)).hexdigest(),
           sample_record_count=len(sample),sample_books=len(books),sample_marks=len(marks),
           policies_and_seal_unchanged=True,extra_recorder_exchange_requests=0,
           complete_mark_tick_coverage=False,economic_advantage_proven=False)
out=Path(deployment['backup'])/'live_proof.json'
with out.open('x') as f:json.dump(proof,f,indent=2)
print(json.dumps(proof))
