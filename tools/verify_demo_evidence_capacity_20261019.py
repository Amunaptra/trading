"""Post-reload proof via existing local artifacts only; no new exchange reads."""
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
STAGE=Path('/tmp/demo_price_evidence_capacity_20261019')
deployment=json.loads((STAGE/'deployment.json').read_bytes())
backup=Path(deployment['backup'])
for rel,pin in {**deployment['installed'],**deployment['unchanged_pins']}.items():
    assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==pin,rel
runtime=ROOT/'execution_layer_v4/runtime'
consumer=json.loads((runtime/'successor_demo_consumer_v2.json').read_bytes())
now=int(time.time()*1000)
assert 0<=now-consumer['generated_at_ms']<10000
assert consumer['state']=='ACTIVE_DEMO' and consumer['orders_enabled'] is True
e=consumer['demo_quotes']['price_evidence'];pid=e['process_id']
assert pid!=deployment['old_consumer_pid']
cmd=subprocess.check_output(['docker','exec','ix-trading-v4-manager-1','cat',f'/proc/{pid}/cmdline'])
assert b'execution_layer_v4.successor_demo_consumer_v2' in cmd
assert e['writer_alive'] and e['error'] is None and now-e['last_write_ms']<5000
assert e['counters'].get('writer_errors',0)==0 and e['counters'].get('queue_dropped',0)==0
assert e['watched_symbols']>0 and e['recording_quota_bytes']==256*1024**3
assert e['last_error']['detail']=='ValueError:evidence_quota_exhausted_no_deletion'
assert e['active_gap'] is None and e['last_recovered_at_ms'] is not None
assert any(g['coverage_unknown_since_ms']==1792381854828 and g['lost_record_count'] is None
           for g in e['recent_gaps'])
guardpath=ROOT/'backups/demo_price_evidence_20261018T214610Z/reload_guard.py'
spec=importlib.util.spec_from_file_location('reload_guard',guardpath)
guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)
with closing(sqlite3.connect((runtime/'successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
    db.execute('PRAGMA query_only=ON')
    owners=[(c,s,json.loads(raw)) for c,s,raw in db.execute(
        "SELECT candidate,state,payload FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED') LIMIT 11")]
snapshot=json.loads((runtime/'exchange_ui_snapshot.json').read_bytes())
assert 0<=time.time()-datetime.fromisoformat(snapshot['updated_at']).timestamp()<15
protected=guard.protected_reload_boundary(owners,snapshot)
directory=ROOT/'data_lake/research/demo_price_evidence_v1'
old=json.loads((backup/'journal_manifest_before.json').read_bytes())
for name,expected in old.items():
    path=directory/name
    assert path.stat().st_size==expected['bytes']
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024**2),b''):digest.update(block)
    assert digest.hexdigest()==expected['sha256'],name
files=sorted(directory.glob(e['run_id']+'-*.jsonl'));assert files
with files[0].open('rb') as f:raw=f.read(256*1024)
lines=raw.splitlines(keepends=True)
if lines and not lines[-1].endswith(b'\n'):lines.pop()
rows=[json.loads(r) for r in lines]
assert any(r['kind']=='received_demo_book' for r in rows)
assert any(r['kind']=='existing_mark_snapshot' for r in rows)
proof=dict(verified_at_ms=now,consumer_pid=pid,consumer_epoch_ms=consumer['counters']['started_at_ms'],
    consumer_state=consumer['state'],orders_enabled=True,evidence_status=e,protected_positions=protected,
    connected_streams=consumer['demo_quotes']['connected_connection_count'],
    existing_subscriptions=consumer['demo_quotes']['symbol_count'],
    unchanged_journal_files_verified=len(old),sample_prefix_sha256=hashlib.sha256(b''.join(lines)).hexdigest(),
    sample_records=len(rows),policies_and_original_seal_unchanged=True,extra_recorder_exchange_requests=0,
    old_gap_not_backfilled=True,economic_advantage_proven=False)
with (backup/'live_proof.json').open('x') as f:json.dump(proof,f,indent=2)
print(json.dumps(proof))
