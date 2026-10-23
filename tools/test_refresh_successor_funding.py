import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock
from tools.refresh_successor_funding import refresh
from execution_layer_v4.tests import test_successor_funding_projection as fixtures


@unittest.skipUnless(os.name=='posix','Linux single-flight lock required')
class RefreshFundingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.row,self.receipt,unused=fixtures.FundingProjectionTests().fixture()
        self.now=int(time.time()*1000);delta=self.now-self.receipt['window_end_ms']
        self.receipt['window_start_ms']+=delta;self.receipt['window_end_ms']+=delta
        for owner in self.receipt['owners']:
            owner['start_ms']+=delta;owner['end_ms']+=delta
            for event in owner['transactions']:event['time_ms']+=delta
        self.collect=Mock(return_value=(Path('/evidence/receipt.json'),self.receipt))

    def test_first_publish_and_five_minute_throttle(self):
        self.assertEqual(refresh(self.root,self.collect,self.now)['status'],'UPDATED')
        self.assertEqual(refresh(self.root,self.collect,self.now+299999)['status'],'NOT_DUE')
        self.collect.assert_called_once()
        self.assertEqual(refresh(self.root,self.collect,self.now+300000)['status'],'UPDATED')

    def test_failure_retains_prior_snapshot_and_strips_sensitive_error(self):
        refresh(self.root,self.collect,self.now)
        p=self.root/'research_lab/runtime/successor_funding/latest.json';before=p.read_bytes()
        self.collect.side_effect=RuntimeError('signed-url-secret')
        out=refresh(self.root,self.collect,self.now+300000)
        self.assertEqual(out['status'],'READ_FAILED_PRIOR_SNAPSHOT_RETAINED')
        self.assertNotIn('signed-url-secret',json.dumps(out));self.assertEqual(p.read_bytes(),before)

    def test_existing_singleflight_lock_never_calls_collector(self):
        import fcntl
        d=self.root/'research_lab/runtime/successor_funding';d.mkdir(parents=True)
        with (d/'refresh.lock').open('a+') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.assertEqual(refresh(self.root,self.collect,self.now)['status'],'SKIPPED_BUSY')
            self.collect.assert_not_called()

    def test_incomplete_receipt_never_published(self):
        self.receipt['query_complete']=False
        self.assertEqual(refresh(self.root,self.collect,self.now)['status'],'READ_FAILED_PRIOR_SNAPSHOT_RETAINED')
        self.assertFalse((self.root/'research_lab/runtime/successor_funding/latest.json').exists())
