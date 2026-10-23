"""Existing indexed Public MARK store only. No constructor, API or DB writes."""
from contextlib import closing
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import socket
import sqlite3
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
PACK=ROOT/'data_lake/research/successor_recent_public_paths_20261018_v1'
OUTPUT=Path('/tmp/successor_existing_mark_coverage_20261018_v1.json')


def deny(*args,**kwargs):raise AssertionError('network_forbidden')


def main():
    if OUTPUT.exists():raise ValueError('immutable_output_required')
    socket.socket.connect=deny;socket.socket.connect_ex=deny;socket.create_connection=deny
    manifest_raw=(PACK/'manifest.json').read_bytes();manifest=json.loads(manifest_raw)
    cases=[]
    for group in manifest['groups']:
        raw=(PACK/group['name']/'capture.json').read_bytes()
        if hashlib.sha256(raw).hexdigest()!=group['capture_sha256']:raise ValueError('frozen_group_drift')
        for row in json.loads(raw)['owners']:
            owner=row['owner'];entry=owner['entry_order'];exits=owner['exit_orders']
            cases.append(dict(candidate=row['candidate'],symbol=owner['symbol'],side=owner['signal_plan']['side'],
                outcome=row['canonical']['outcome'],entry_ms=entry['time'],exit_ms=max(o['time'] for o in exits),
                source_stop=owner['signal_plan']['stop_price'],source_target=owner['signal_plan']['target_price']))
    if len(cases)!=10 or len({c['candidate'] for c in cases})!=10:raise ValueError('whole_ten_required')
    path=ROOT/'research_lab/runtime/cpc_successor_mark_capture.sqlite'
    if not path.is_file():raise ValueError('existing_store_required')
    now=int(time.time()*1000);deadline=time.monotonic()+5;total=0;results=[]
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        db.set_progress_handler(lambda:1 if time.monotonic()>deadline else 0,1000)
        for case in cases:
            if not 0<case['exit_ms']-case['entry_ms']<=2*3600000:raise ValueError('holding_time_bound')
            records=db.execute('SELECT event_ms,received_ms,price,sequence_id FROM marks '
                'WHERE symbol=? AND event_ms>? AND event_ms<=? ORDER BY event_ms LIMIT 7501',
                (case['symbol'],case['entry_ms'],case['exit_ms'])).fetchall()
            total+=len(records)
            if len(records)>7500 or total>30000:raise ValueError('row_budget')
            results.append(dict(case,records=records))
        db.rollback()
    policy=ROOT/'research_lab/config/cpc_successor_forward_capture_v1.json'
    policy_raw=policy.read_bytes()
    report=dict(captured_at=datetime.now(timezone.utc).isoformat(),observed_at_ms=now,
        manifest_sha256=hashlib.sha256(manifest_raw).hexdigest(),store=str(path),rows=results,
        records=total,read_mode='URI_MODE_RO_QUERY_ONLY_SNAPSHOT',policy_sha256=hashlib.sha256(policy_raw).hexdigest(),
        current_hot_retention_ms=json.loads(policy_raw).get('mark_hot_retention_ms'),
        source='binance_usdm_public_markPrice_1s',environment='PUBLIC_NOT_DEMO',
        absence_scope='ONLY_EXACT_WINDOWS_IN_EXISTING_HOT_STORE_NOT_GLOBAL_HISTORY',
        network_calls_allowed=False,exchange_requests=0,runtime_changes=0,financial_writes=0)
    raw=json.dumps(report,sort_keys=True,indent=2)
    if len(raw.encode())>8*1024**2:raise ValueError('output_bound')
    with OUTPUT.open('x') as stream:stream.write(raw)
    print(json.dumps(dict(output=str(OUTPUT),records=total,by_owner=[dict(symbol=r['symbol'],count=len(r['records'])) for r in results])))


if __name__=='__main__':main()
