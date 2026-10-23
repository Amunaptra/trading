import json
import os
from pathlib import Path
import tempfile
import time
import unittest

from execution_layer_v4.src.demo_price_evidence_v1 import PriceEvidence


class CapacityHealthTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.config=dict(queue_records=64,segment_bytes=65536,total_bytes=256*1024**3,
                         max_owners=10,post_close_ms=86400000)
        self.rec=PriceEvidence(self.root,self.config)
        self.rec.destination.mkdir(parents=True)
        self.addCleanup(lambda:self.rec.handle.close() if self.rec.handle else None)

    def test_capacity_above_old_quota_without_allocating_or_deleting(self):
        sentinel=self.rec.destination/'previous.jsonl'
        sentinel.write_bytes(b'preserved\n')
        self.rec.total_size=2*1024**3
        self.rec.write_record(dict(kind='fixture'))
        self.rec.handle.flush()
        self.assertEqual(sentinel.read_bytes(),b'preserved\n')
        self.assertGreater(self.rec.total_size,2*1024**3)
        self.assertEqual(self.rec.status()['recording_quota_bytes'],256*1024**3)
        with self.assertRaises(ValueError):
            PriceEvidence(self.root,dict(self.config,total_bytes=256*1024**3+1))

    def test_error_and_gap_survive_recovery_and_new_epoch(self):
        self.rec.last_write_ms=100
        self.rec.record_error(OSError('synthetic storage failure'),200)
        self.rec.publish_status()
        self.rec.recover_error(250)
        self.assertIsNotNone(self.rec.error)
        self.rec.last_write_ms=300
        self.rec.recover_error(350)
        self.rec.publish_status()
        again=PriceEvidence(self.root,self.config)
        again.load_health_history()
        self.assertEqual(again.last_error['detail'],'OSError:synthetic storage failure')
        self.assertEqual(again.last_recovered_at_ms,350)
        self.assertEqual(again.recent_gaps[0]['coverage_unknown_since_ms'],100)
        self.assertIsNone(again.recent_gaps[0]['lost_record_count'])
        self.assertIsNotNone(again.active_gap)  # New epoch is not zero missing ticks.

    def test_legacy_quota_gap_imported_and_not_invented_complete(self):
        prior=dict(run_id='prior',generated_at_ms=200,last_write_ms=100,
                   error='ValueError:evidence_quota_exhausted_no_deletion')
        (self.rec.destination/'status-prior.json').write_text(json.dumps(prior))
        self.rec.load_health_history()
        self.assertEqual(self.rec.active_gap['coverage_unknown_since_ms'],100)
        self.assertEqual(self.rec.last_error['detail'],prior['error'])
        self.assertTrue(self.rec.last_error['imported_legacy_status'])
        self.assertFalse(self.rec.status()['complete_tick_coverage'])

    def test_history_bounded_and_last_error_not_cleared(self):
        for i in range(40):
            self.rec.record_error(OSError('fixture'),100+i*10)
            self.rec.last_write_ms=101+i*10
            self.rec.recover_error(102+i*10)
        self.rec.publish_status()
        self.assertEqual(len(self.rec.recent_gaps),32)
        self.assertEqual(self.rec.gap_count,40)
        self.assertIsNone(self.rec.error)
        self.assertIsNotNone(self.rec.status()['last_error'])
        self.assertLess((self.rec.destination/'health_history_v1.json').stat().st_size,65536)

    @unittest.skipUnless(os.name=='posix','Linux worker lock')
    def test_actual_worker_recovers_and_persists_injected_error(self):
        class Injected(PriceEvidence):
            def __init__(self,*args):
                super().__init__(*args)
                self.refreshes=0
            def refresh_owners(self,now):
                self.refreshes+=1
                if self.refreshes==1:raise OSError('SYNTHETIC_TRANSIENT_READ_FAILURE')
                self.write_record(dict(kind='fixture'))
            def capture_existing_marks(self,now):pass
        rec=Injected(self.root,self.config).start()
        try:
            until=time.monotonic()+7
            while time.monotonic()<until:
                if rec.last_recovered_at_ms is not None:break
                time.sleep(.02)
            self.assertIsNotNone(rec.last_recovered_at_ms)
        finally:
            rec.stop_event.set();rec.thread.join(4)
        self.assertFalse(rec.thread.is_alive())
        history=json.loads((rec.destination/'health_history_v1.json').read_bytes())
        self.assertIn('SYNTHETIC_TRANSIENT_READ_FAILURE',history['last_error']['detail'])
        self.assertEqual(len(history['recent_gaps']),1)
        self.assertIsNone(rec.error)


if __name__=='__main__':unittest.main()
