"""Bounded existing evidence inventory; no market requests or production writes."""
from contextlib import closing
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sqlite3

root=Path('/mnt/SlotEng/Project/trading')
path=Path('/tmp/successor_post_clock_epoch_20261017/risk_exit_baseline_20261019_v1.json')
raw=path.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='3a4066fb8e1f1373ab6be77945a169d4b574c9345b4d35f260916ced9b757279'
capture=json.loads(raw)
rows=[]
for row in capture['owners']:
    if row['state']!='CLOSED':continue
    if row['owner']['entry_order']['time']<1792337525306:continue
    if row['canonical']['outcome']!='profit_lock' and row['canonical']['symbol']!='APRUSDT':continue
    owner=row['owner'];peak=row.get('recorded_mark_excursion') or {}
    start=owner['entry_order']['time'];end=max(o['time'] for o in owner['exit_orders'])
    def ms(value):return int(datetime.fromisoformat(value).timestamp()*1000) if value else None
    first,last=ms(peak.get('first_seen_at')),ms(peak.get('last_seen_at'))
    rows.append(dict(candidate=row['candidate'],symbol=row['canonical']['symbol'],
                     entry_ms=start,exit_ms=end,sampled_count=peak.get('observation_count'),
                     sampled_first_lag_ms=first-start if first else None,
                     sampled_last_to_exit_ms=end-last if last else None,
                     sampled_span_ms=last-first if first and last else None,
                     sampled_mean_spacing_ms=(last-first)/(peak['observation_count']-1)
                        if first and last and peak.get('observation_count',0)>1 else None,
                     complete_mark_ticks=False,ordered_samples_retained_in_peak=False,
                     existing_own_bracket_and_child_fills=True,
                     alternative_exit_replay_status='NOT_REPLAYABLE_FROM_OWNER_EVIDENCE'))
db_path=root/'research_lab/runtime/cpc_successor_mark_capture.sqlite'
db_result={'exists':db_path.exists(),'environment':'PUBLIC_NOT_DEMO'}
if db_path.exists():
    with closing(sqlite3.connect(db_path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON')
        calls=[0]
        def bound():
            calls[0]+=1
            return int(calls[0]>2000) # Max 2 million VM ops across bounded queries.
        db.set_progress_handler(bound,1000)
        db_result['schema']=db.execute('PRAGMA table_info(marks)').fetchall()
        db_result['window_counts']=[]
        for row in rows:
            query='SELECT event_ms,received_ms FROM marks WHERE symbol=? AND event_ms BETWEEN ? AND ? ORDER BY event_ms LIMIT 10001'
            observations=db.execute(query,(row['symbol'],row['entry_ms'],row['exit_ms'])).fetchall()
            assert len(observations)<=10000
            db_result['window_counts'].append(dict(candidate=row['candidate'],
                count=len(observations),first=observations[0] if observations else None,
                last=observations[-1] if observations else None,
                not_demo_execution_path=True))
        db_result['query_vm_callback_count']=calls[0]
source_pins={}
for name in ['execution_layer_v4/src/successor_demo_quotes_v2.py',
             'research_lab/cpc_successor_v1/worker_runtime.py',
             'execution_layer_v4/profit_lock_mirror_once.py']:
    p=root/name
    assert p.stat().st_size<200000
    source_pins[name]=hashlib.sha256(p.read_bytes()).hexdigest()
result=dict(schema='successor_risk_exit_path_inventory_v1',capture_sha256=hashlib.sha256(raw).hexdigest(),
            rows=rows,public_mark_store=db_result,source_pins=source_pins,
            public_archive_payload_scan_performed=False,new_exchange_requests=0,
            production_writes=0,exact_microstructure_cause_established=False)
out=Path('/tmp/successor_risk_exit_path_inventory_20261019_v1.json')
with out.open('x') as f:json.dump(result,f,indent=2,sort_keys=True)
print(json.dumps(result))
