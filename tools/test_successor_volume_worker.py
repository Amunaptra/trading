"""Candidate import graph -> native worker -> durable cache, no real network."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research_lab.cpc_successor_v1.tests.test_history_checkpoint_worker_v2 import worker
from research_lab.cpc_successor_v1.tests.test_history_checkpoint_v2 import history, NOW
from research_lab.cpc_successor_v1.tests.test_coverage_worker_v2 import release


class VolumeWorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_worker_checkpoint_retains_volume_without_replaying_orders(self):
        clock=[NOW]
        with tempfile.TemporaryDirectory() as root:
            old=worker(root,clock)
            try:
                # Fail explicitly if this runs accidentally against native, lossy code.
                self.assertIn('successor_semantic_contract_stage',
                    __import__(type(old.core).__module__,fromlist=['__file__']).__file__)
                for symbol in old.symbols:
                    rows=history(symbol)
                    for i,row in enumerate(rows):row.update(volume=i+1,volume_quality='OK')
                    old.core.seed(symbol,rows,as_of_ms=clock[0])
                await old.save_history_checkpoint(force=True)
                cached=json.loads((old.runtime/'history_checkpoint.json').read_bytes())
                self.assertEqual(24,cached['histories'][old.symbols[0]][-1]['volume'])
                self.assertGreater(old.history_checkpoint['saved_bytes'],0)
            finally:release(old)
            new=worker(root,clock)
            try:
                with patch('urllib.request.urlopen',side_effect=AssertionError('no_network')):
                    await new.restore_history_checkpoint()
                self.assertEqual(new.history_checkpoint['restored_symbols'],2)
                self.assertEqual(new.core.export_history(),cached['histories'])
                self.assertEqual(new.core.take_batch(as_of_ms=clock[0]),[])
                self.assertEqual(new.jobs,{})
                self.assertEqual(new.counts['public_history_get_attempts'],0)
            finally:release(new)


if __name__=='__main__':unittest.main()
