from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import time

from execution_layer_v4.src.demo_price_evidence_v1 import PriceEvidence


def test_existing_recorder_busy_read_reproduced_in_temporary_ledger_only():
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory)
        path=root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
        path.parent.mkdir(parents=True)
        with closing(sqlite3.connect(path,isolation_level=None)) as writer:
            writer.execute('CREATE TABLE reservations(candidate TEXT,state TEXT,payload TEXT,expires INTEGER)')
            payload=json.dumps(dict(symbol='ALTUSDT',entry_order=dict(orderId=1,time=10000)))
            writer.execute('INSERT INTO reservations VALUES(?,?,?,?)',('fixture','FILLED',payload,11000))
            rec=PriceEvidence(root,dict(queue_records=64,segment_bytes=65536,total_bytes=1048576,
                                       max_owners=10,post_close_ms=86400000))
            rec.destination.mkdir(parents=True)
            writer.execute('BEGIN EXCLUSIVE')
            started=time.monotonic()
            try:
                rec.refresh_owners(12000)
                raise AssertionError('expected_busy_read')
            except sqlite3.OperationalError as exc:
                assert str(exc)=='database is locked'
            finally:
                writer.rollback()
            assert time.monotonic()-started<2  # Recording-only timeout, not infinite wait.
            try:
                rec.refresh_owners(13000)
                assert rec.watches=={'ALTUSDT':('fixture',)}
            finally:
                if rec.handle:rec.handle.close()


def test_new_alt_stop_conserved_original_bracket_and_gap_diagnosis():
    p=Path('data_lake/research/successor_alt_stop_20261019T0719_v1')
    a=json.loads((p/'analysis_v1.json').read_bytes())
    capture=json.loads((p/'capture.json').read_bytes())
    owner=capture['owners'][0]['owner']
    assert a['cash']['rows'][0]['net']=='-1.43230120'
    terminal=a['terminal_cash']['closed'][0]['terminal'][0]
    assert terminal['algo_id']==1000000246342526
    assert terminal['child_order_id']==316092803 and terminal['trigger_to_child_ms']==1
    assert owner['exit_order']['executedQty']=='11110'
    assert owner['exit_progress']['closure_ready'] and owner['exit_progress']['flat']
    assert a['source']['all_original_predicates_reproduced']
    assert a['economic_cause_established'] is False
    recorder=capture['recorder_status']
    assert recorder['last_error']['detail']=='OperationalError:database is locked'
    assert recorder['error'] is None and recorder['active_gap'] is None
    assert len(recorder['recent_gaps'])==3  # Old quota + two recovered busy reads.
