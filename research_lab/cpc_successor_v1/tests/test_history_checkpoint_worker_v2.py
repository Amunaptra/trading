import tempfile
import unittest
from unittest.mock import patch

from research_lab.cpc_successor_v1.coverage_resources_v2 import CoverageResourcesFull
from research_lab.cpc_successor_v1.full_universe_contract_v2 import full_universe_membership
from research_lab.cpc_successor_v1.run_coverage_feed_v2 import CoverageWorker, FEED
from research_lab.cpc_successor_v1.tests.test_entry_market_join_v2 import inputs
from research_lab.cpc_successor_v1.tests.test_full_universe_core import universe, MARKET
from research_lab.cpc_successor_v1.tests.test_coverage_worker_v2 import release
from research_lab.cpc_successor_v1.tests.test_history_checkpoint_v2 import history, NOW, FIVE


def worker(root, clock):
    manifest = full_universe_membership(universe(2,NOW),NOW)
    return CoverageWorker(root, CoverageResourcesFull(symbols=2), FEED, inputs()['policy'],
        MARKET, manifest, clock=lambda:clock[0], market_capture=lambda *args:None)


class CheckpointWorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_restart_recovers_history_without_http_or_signal_replay(self):
        clock=[NOW]
        with tempfile.TemporaryDirectory() as root:
            old=worker(root,clock)
            try:
                for symbol in old.symbols:old.core.seed(symbol,history(symbol),as_of_ms=clock[0])
                await old.save_history_checkpoint(force=True)
            finally:release(old)
            new=worker(root,clock)
            try:
                await new.restore_history_checkpoint()
                self.assertEqual(new.repairs,{})
                self.assertEqual(new.history_checkpoint['restored_symbols'],2)
                self.assertEqual(new.core.take_batch(as_of_ms=clock[0]),[])
                self.assertEqual(new.counts['public_history_get_attempts'],0)
                self.assertEqual(new.last_closes,{})
                self.assertEqual(new.core.snapshot()['cached_bars'],48)
            finally:release(new)

    async def test_missing_or_corrupt_cache_keeps_normal_repair_queue(self):
        clock=[NOW]
        with tempfile.TemporaryDirectory() as root:
            w=worker(root,clock)
            try:
                await w.restore_history_checkpoint()
                self.assertEqual(w.history_checkpoint['state'],'CACHE_MISS')
                self.assertEqual(len(w.repairs),2)
                w.runtime.mkdir(parents=True,exist_ok=True)
                (w.runtime/'history_checkpoint.json').write_bytes(b'broken')
                await w.restore_history_checkpoint()
                self.assertEqual(w.history_checkpoint['state'],'CACHE_REJECTED')
                self.assertEqual(len(w.repairs),2)
            finally:release(w)

    async def test_missed_close_rejected_not_faked_current(self):
        clock=[NOW]
        with tempfile.TemporaryDirectory() as root:
            old=worker(root,clock)
            try:
                for symbol in old.symbols:old.core.seed(symbol,history(symbol),as_of_ms=clock[0])
                await old.save_history_checkpoint(force=True)
            finally:release(old)
            clock[0]+=FIVE
            new=worker(root,clock)
            try:
                await new.restore_history_checkpoint()
                self.assertEqual(new.history_checkpoint['restored_symbols'],0)
                self.assertEqual(new.history_checkpoint['rejected_symbols'],2)
                self.assertEqual(len(new.repairs),2)
            finally:release(new)

    async def test_no_save_in_original_close_window_or_while_market_active(self):
        clock=[NOW]
        with tempfile.TemporaryDirectory() as root:
            w=worker(root,clock)
            try:
                for symbol in w.symbols:w.core.seed(symbol,history(symbol),as_of_ms=clock[0])
                await w.save_history_checkpoint()
                self.assertFalse((w.runtime/'history_checkpoint.json').exists())
                clock[0]+=30000
                w.jobs['test']={}
                await w.save_history_checkpoint()
                self.assertFalse((w.runtime/'history_checkpoint.json').exists())
                w.jobs.clear()
                await w.save_history_checkpoint()
                self.assertTrue((w.runtime/'history_checkpoint.json').exists())
                before=w.history_checkpoint['last_save_at_ms']
                clock[0]+=30000
                await w.save_history_checkpoint()
                self.assertEqual(w.history_checkpoint['last_save_at_ms'],before)
            finally:release(w)

    async def test_save_failure_is_visible_and_cannot_crash_worker(self):
        clock=[NOW]
        with tempfile.TemporaryDirectory() as root:
            w=worker(root,clock)
            try:
                for symbol in w.symbols:w.core.seed(symbol,history(symbol),as_of_ms=clock[0])
                with patch('research_lab.cpc_successor_v1.history_checkpoint_v2.write_checkpoint',side_effect=OSError('test')):
                    await w.save_history_checkpoint(force=True)
                self.assertEqual(w.history_checkpoint['save_error_code'],'OSError')
                self.assertEqual(w.counts['history_checkpoint_save_failures'],1)
                self.assertEqual(w.core.snapshot()['cached_bars'],48)
            finally:release(w)


if __name__=='__main__':unittest.main()
