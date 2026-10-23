"""One new Q stop attribution; existing archives/RO Mark store only, no API."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time

CID='e85575415538656c0e2a42c3d4ab219846449bc1dc9cba4aeb5ddfaf1a7568b5'
PACK=Path('data_lake/research/successor_q_stop_20261018_v1')
STAGE=Path('/tmp/successor_q_stop_20261018')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--capture',action='store_true');parser.add_argument('--analyze',action='store_true')
    args=parser.parse_args()
    if args.capture:
        sys.path.insert(0,str(STAGE))
        import capture_successor_post_clock_sources_20261017 as original
        import capture_successor_post_clock_public_paths_20261017 as forward
        path=STAGE/'capture.json';raw=path.read_bytes();pin=hashlib.sha256(raw).hexdigest()
        original.main(capture_path=path,input_pin=pin,expected_count=1,stage=STAGE)
        forward.main(capture_path=path,input_pin=pin,stage=STAGE,archive_day='2026-10-18')
        row=json.loads(raw)['owners'][0];owner=row['owner'];entry=owner['entry_order']['time']
        end=max(o['time'] for o in owner['exit_orders']);deadline=time.monotonic()+3
        database=Path('/mnt/SlotEng/Project/trading/research_lab/runtime/cpc_successor_mark_capture.sqlite')
        if not database.is_file():raise ValueError('existing_mark_store_required')
        with closing(sqlite3.connect(database.as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
            db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
            db.set_progress_handler(lambda:1 if time.monotonic()>deadline else 0,1000)
            records=db.execute('SELECT event_ms,received_ms,price,sequence_id FROM marks WHERE symbol=? '
                'AND event_ms>? AND event_ms<=? ORDER BY event_ms LIMIT 7501',('QUSDT',entry,end)).fetchall()
            if len(records)>7500:raise ValueError('mark_row_bound')
            db.rollback()
        with (STAGE/'existing_public_marks_v1.json').open('x') as stream:
            json.dump(dict(candidate=CID,entry_ms=entry,exit_ms=end,records=records,public_not_demo=True,
                           mode='URI_RO_QUERY_ONLY',exchange_requests=0,financial_writes=0),stream,sort_keys=True,indent=2)
        print(json.dumps(dict(existing_public_mark_records=len(records))))
        return
    if args.analyze:
        from tools.analyze_successor_post_clock_epoch_20261017 import analyze as cash
        from tools.analyze_successor_post_clock_sources_20261017 import analyze as source
        from tools.analyze_successor_post_clock_public_paths_20261017 import analyze as price
        raw=(PACK/'capture.json').read_bytes();capture=json.loads(raw);pin=hashlib.sha256(raw).hexdigest()
        original=json.loads((PACK/'original_sources_v1.json').read_bytes())
        paths=json.loads((PACK/'public_paths_v1.json').read_bytes())
        result=dict(capture_sha256=pin,cash=cash(capture,expected_count=1),
            source=source(capture,original,expected_count=1,input_pin=pin),
            public_path=price(capture,original,paths,expected_count=1,input_pin=pin),
            public_mark=json.loads((PACK/'existing_public_marks_v1.json').read_bytes()),
            scope='ONE_NEW_Q_STOP_NOT_ALPHA_SELECTION_OR_CAUSAL_EFFECT_OF_UI_FIX',
            exchange_requests=0,runtime_changes=0,financial_writes=0,economic_cure_established=False)
        with (PACK/'analysis_v1.json').open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
        print(json.dumps(result,indent=2))
        return
    path=Path('data_lake/research/successor_closed_projection_20261018_v1/deployment/post_deploy_capture_v1.json')
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='78798f76b037df1700c7ca170c1de02ca80b2ee35bceace63c93af12d41cda5f':
        raise ValueError('post_deploy_capture_pin')
    capture=json.loads(raw);rows=[r for r in capture['owners'] if r['candidate']==CID]
    if len(rows)!=1 or rows[0]['state']!='CLOSED':raise ValueError('exact_new_closed_Q')
    PACK.mkdir(exist_ok=False)
    with (PACK/'capture.json').open('x') as stream:json.dump(dict(capture,owners=rows),stream,sort_keys=True,indent=2)


if __name__=='__main__':main()
