import json
import os
import time
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

from execution_layer_v4.src.demo_price_evidence_v1 import PriceEvidence, start_evidence
from execution_layer_v4.src.successor_demo_quotes_v2 import DemoQuotes


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.config=dict(queue_records=64,segment_bytes=65536,total_bytes=1048576,
                         max_owners=10,post_close_ms=86400000)
        self.rec=PriceEvidence(self.root,self.config)
        self.rec.destination.mkdir(parents=True)
        self.addCleanup(lambda:self.rec.handle.close() if self.rec.handle else None)

    def event(self,**changes):
        return dict(dict(e='bookTicker',s='BTCUSDT',E=9900,T=9890,u=1,
                         b='99',a='100',B='2',A='3'),**changes)

    def ledger(self,rows):
        p=self.root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
        p.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(p)) as db, db:
            db.execute('CREATE TABLE reservations(candidate TEXT PRIMARY KEY,state TEXT,payload TEXT,expires INTEGER)')
            db.executemany('INSERT INTO reservations VALUES(?,?,?,?)',rows)
        return p

    def owner(self,state='FILLED',end=None):
        owner=dict(symbol='BTCUSDT',entry_order=dict(orderId=12,time=10000),exit_orders=[])
        if end:owner['exit_orders']=[dict(time=end)]
        return ('cid',state,json.dumps(owner),10050)

    def test_absent_config_disabled_and_bounds(self):
        self.assertIsNone(start_evidence(self.root))
        for change in (dict(queue_records=1),dict(total_bytes=10**15),dict(post_close_ms=0)):
            with self.assertRaises(ValueError):PriceEvidence(self.root,dict(self.config,**change))

    def test_hot_offer_has_no_disk_or_database_calls(self):
        self.rec.watches={'BTCUSDT':('cid',)}
        with patch.object(Path,'open',side_effect=AssertionError('disk_on_hot_path')):
            with patch.object(sqlite3,'connect',side_effect=AssertionError('database_on_hot_path')):
                self.rec.offer(self.event(),10000,'stream')
        self.assertEqual(self.rec.queue.qsize(),1)

    def test_raw_clock_depth_owners_preserved(self):
        self.rec.watches={'BTCUSDT':('cid',)}
        self.rec.offer(self.event(),10000,'connection1:2')
        row=self.rec.queue.get_nowait()
        self.assertEqual(row['event']['E'],9900)
        self.assertEqual(row['event']['T'],9890)
        self.assertEqual(row['event']['B'],'2')
        self.assertEqual(row['received_at_ms'],10000)
        self.assertEqual(row['owner_candidates'],('cid',))
        self.assertEqual(row['stream_id'],'connection1:2')
        self.assertEqual(row['decision_acceptance'],'NOT_ATTESTED_RAW_OBSERVATION')

    def test_queue_full_declares_loss_without_blocking(self):
        self.rec.watches={'BTCUSDT':('cid',)}
        for _ in range(65):self.rec.offer(self.event(),10000,'stream')
        self.assertEqual(self.rec.queue.qsize(),64)
        self.assertEqual(self.rec.counters['queue_dropped'],1)

    def test_unwatched_and_nonfinite_not_retained(self):
        self.rec.offer(self.event(),10000,'stream')
        self.rec.watches={'BTCUSDT':('cid',)}
        self.rec.offer(self.event(b=float('nan')),10000,'stream')
        self.assertEqual(self.rec.queue.qsize(),0)

    def test_ownership_manifest_and_post_close_horizon(self):
        p=self.ledger([self.owner()])
        self.rec.refresh_owners(11000)
        self.assertEqual(self.rec.watches,{'BTCUSDT':('cid',)})
        with closing(sqlite3.connect(p)) as db, db:
            row=self.owner('CLOSED',12000)
            db.execute('UPDATE reservations SET state=?,payload=? WHERE candidate=?',(row[1],row[2],'cid'))
        self.rec.refresh_owners(13000)
        self.assertEqual(self.rec.owner_manifest[0]['state'],'CLOSED')
        self.assertEqual(self.rec.watch_generation,2)
        self.rec.refresh_owners(86413000)
        self.assertEqual(self.rec.watches,{})

    def test_already_open_old_owner_survives_then_post_close_retained(self):
        p=self.ledger([self.owner()])
        self.rec.refresh_owners(200000000)
        self.assertIn('BTCUSDT',self.rec.watches)

        with closing(sqlite3.connect(p)) as db, db:
            row=self.owner('CLOSED',200001000)
            db.execute('UPDATE reservations SET state=?,payload=? WHERE candidate=?',(row[1],row[2],'cid'))
        self.rec.refresh_owners(200002000)
        self.assertIn('BTCUSDT',self.rec.watches)

    def test_transient_recorder_failure_recovers_unchanged_watch_set(self):
        self.ledger([self.owner()])
        self.rec.refresh_owners(11000)
        self.rec.watches={}
        self.rec.refresh_owners(12000)
        self.assertIn('BTCUSDT',self.rec.watches)

    def test_existing_mark_snapshot_keeps_source_clock_and_deduplicates(self):
        self.rec.watches={'BTCUSDT':('cid',)}
        p=self.root/'execution_layer_v4/runtime/positions_state.json'
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps(dict(generated_at='original-source-clock',positions=[
            dict(symbol='BTCUSDT',position=dict(markPrice='99.2'))])))
        self.rec.capture_existing_marks(20000)
        self.rec.capture_existing_marks(22000)
        self.rec.handle.flush()
        rows=[json.loads(line) for p in self.rec.destination.glob('*.jsonl') for line in p.read_text().splitlines()]
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['source_generated_at'],'original-source-clock')
        self.assertIsNone(rows[0]['exchange_event_at_ms'])
        self.assertFalse(rows[0]['complete_ticks'])

    def test_quota_does_not_delete_existing_evidence(self):
        self.rec.total_size=self.config['total_bytes']
        sentinel=self.rec.destination/'previous.jsonl';sentinel.write_text('preserved')
        with self.assertRaisesRegex(ValueError,'quota_exhausted'):
            self.rec.write_record(dict(kind='synthetic'))
        self.assertEqual(sentinel.read_text(),'preserved')

    def test_full_shards_share_one_sink(self):
        feed=DemoQuotes(['P%04dUSDT'%i for i in range(70)],evidence=self.rec)
        self.assertTrue(all(shard.evidence is self.rec for shard in feed.shards))

    def test_evidence_failure_cannot_reject_quote_or_break_status(self):
        broken=Mock()
        broken.offer.side_effect=OSError('disk')
        broken.status.side_effect=OSError('disk')
        feed=DemoQuotes(['BTCUSDT'],clock=lambda:10000,evidence=broken)
        feed.connected=True
        self.assertTrue(feed.accept(self.event()))
        self.assertEqual(feed.get('BTCUSDT')['best_bid'],'99')
        self.assertEqual(feed.status()['price_evidence']['error'],'evidence_status_unavailable')

    @unittest.skipUnless(os.name=='posix','Actual Linux writer lock tested in deployed image')
    def test_real_worker_writes_and_stops_without_network_or_ledger_mutation(self):
        import hashlib
        ledger=self.ledger([self.owner()])
        original=hashlib.sha256(ledger.read_bytes()).hexdigest()
        self.rec.start()
        self.addCleanup(self.rec.stop_event.set)
        try:
            until=time.monotonic()+4
            while 'BTCUSDT' not in self.rec.watches and time.monotonic()<until:time.sleep(.01)
            self.assertIn('BTCUSDT',self.rec.watches)
            self.rec.offer(self.event(),10000,'fixture:1')
            while self.rec.counters['written']<2 and time.monotonic()<until:time.sleep(.01)
            self.assertGreaterEqual(self.rec.counters['written'],2)
        finally:
            self.rec.stop_event.set()
            self.rec.thread.join(4)
        self.assertFalse(self.rec.thread.is_alive())
        self.assertIsNone(self.rec.error)
        self.assertEqual(hashlib.sha256(ledger.read_bytes()).hexdigest(),original)
        records=[json.loads(line) for p in self.rec.destination.glob('*.jsonl') for line in p.read_text().splitlines()]
        self.assertTrue(any(r['kind']=='received_demo_book' for r in records))


if __name__=='__main__':unittest.main()
