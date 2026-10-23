"""Bounded existing journal capture after observation activation, no API calls."""
from contextlib import closing
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import time
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,default=STAGE/'successor_natural_read_timing_20261013_v1.json')
    args=parser.parse_args()
    target=args.output.resolve()
    if target.parent!=STAGE or target.exists() or target.suffix!='.json':raise ValueError('new_staged_output_required')
    raw=(ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_bytes()
    status=json.loads(raw);now=time.time_ns()//1000000
    if not 0<=now-status['generated_at_ms']<5000 or status['state']!='ACTIVE_DEMO':raise ValueError('fresh_active_snapshot')
    start=status['counters']['started_at_ms'];rows=[]
    dbpath=ROOT/'execution_layer_v4/runtime/successor_attempts_v2.sqlite3'
    with closing(sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        for candidate,finished,payload in db.execute('SELECT candidate,finished,payload FROM attempts WHERE finished>=? AND finished<=?',(start,now)):
            if len(payload.encode())>65536:raise ValueError('attempt_bound')
            r=json.loads(payload)
            if (r['candidate_id'],r['finished_at_ms'])!=(candidate,finished):raise ValueError('journal_identity')
            timing=r.get('preparation_trace',{}).get('initial_read_timing')
            if timing is None:continue
            if timing['clock_basis']!='OUTER_PREPARATION_JOB_NOT_HTTP_ENDPOINT_REQUEST_START':raise ValueError('clock_basis')
            rows.append(r)
            if len(rows)>100:raise ValueError('bounded_new_sample')
        db.rollback()
    proof=dict(captured_at_ms=now,consumer_started_at_ms=start,consumer_state=status['state'],
        status_snapshot_sha256=hashlib.sha256(raw).hexdigest(),natural_timed_attempts=sorted(rows,key=lambda r:r['finished_at_ms']),
        natural_sample_count=len(rows),financial_writes=0,exchange_requests=0,
        consumer_sha256=hashlib.sha256((ROOT/'execution_layer_v4/successor_demo_consumer_v2.py').read_bytes()).hexdigest(),
        new_signed_test_orders_forced=False,source_loss_cure=False)
    with target.open('x',encoding='utf-8',newline='\n') as out:json.dump(proof,out,sort_keys=True,indent=2)
    print(json.dumps(dict(samples=len(rows),symbols=[r['symbol'] for r in rows],
        statuses=[r['status'] for r in rows],read_failure_codes=[r.get('read_error_code') for r in rows])))


if __name__=='__main__':main()
