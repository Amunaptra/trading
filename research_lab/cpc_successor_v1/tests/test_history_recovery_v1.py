import asyncio
import tempfile
import unittest
from collections import OrderedDict
from research_lab.cpc_successor_v1.history_recovery_v1 import history_profile
from research_lab.cpc_successor_v1.run_coverage_feed_v2 import CoverageWorker,FEED
from research_lab.cpc_successor_v1.coverage_resources_v2 import CoverageResourcesFull
from research_lab.cpc_successor_v1.full_universe_contract_v2 import full_universe_membership
from research_lab.cpc_successor_v1.tests.test_full_universe_core import universe,MARKET
from research_lab.cpc_successor_v1.tests.test_coverage_worker_v2 import release,make_worker
from research_lab.cpc_successor_v1.tests.test_entry_market_join_v2 import inputs


class HistoryRecoveryTests(unittest.IsolatedAsyncioTestCase):
    def test_explicit_scope_and_no_entry_authority(self):
        for full,cap,pace in ((False,12,5.1),(True,120,.51)):
            p=history_profile(full_universe=full)
            self.assertEqual(p['requests_per_rolling_minute'],cap)
            self.assertEqual(p['request_interval_seconds'],pace)
            self.assertEqual(p['max_inflight'],1)
            self.assertEqual(p['host_weight_headroom_fraction'],.7)
            self.assertFalse(p['rest_receipts_are_entry_triggers'])
        with self.assertRaises(ValueError):history_profile(full_universe=1)

    def test_legacy_worker_budget_unchanged(self):
        with tempfile.TemporaryDirectory() as root:
            w,_=make_worker(root)
            try:
                self.assertEqual(w.request_starts.maxlen,12)
                self.assertEqual(w.history_policy['request_interval_seconds'],5.1)
            finally:release(w)

    async def test_full_repair_uses_explicit_pace_and_seeds_without_signal(self):
        at=inputs()['as_of_ms'];mono=[10.];calls=[]
        with tempfile.TemporaryDirectory() as root:
            scope=universe(2,at)
            w=CoverageWorker(root,CoverageResourcesFull(symbols=2),FEED,inputs()['policy'],MARKET,
                full_universe_membership(scope,at),clock=lambda:at,monotonic=lambda:mono[0],
                market_capture=lambda s:None,source_budget=lambda:True)
            symbol=w.symbols[0];w.repairs=OrderedDict([(symbol,'SOURCE_UNAVAILABLE')])
            def reader(s):
                calls.append(s)
                receipts=[dict(r,symbol=s,received_at_ms=at,event_time_ms=at,
                    receipt_origin='REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT')
                    for r in inputs()['receipts']]
                return dict(receipts=receipts,host_weight_used=10)
            w.history_reader=reader
            async def pause(_):w.stop.set()
            w.pause=pause
            try:
                await w.history_loop()
                self.assertEqual(calls,[symbol]);self.assertAlmostEqual(w.rest_next,10.51)
                self.assertNotIn(symbol,w.repairs)
                self.assertEqual(w.counts['signal_plans_added'],0)
                self.assertFalse(w.core.take_batch(as_of_ms=at))
                self.assertEqual(w.snapshot()['history_recovery']['requests_per_rolling_minute'],120)
            finally:release(w)

    async def test_market_backoff_budget_and_rolling_cap_prevent_history(self):
        for blocked in ('market','backoff','budget','rolling'):
            with tempfile.TemporaryDirectory() as root:
                at=inputs()['as_of_ms'];scope=universe(2,at);calls=[]
                w=CoverageWorker(root,CoverageResourcesFull(symbols=2),FEED,inputs()['policy'],MARKET,
                    full_universe_membership(scope,at),clock=lambda:at,monotonic=lambda:10.,
                    market_capture=lambda s:None,source_budget=lambda:blocked!='budget')
                w.history_reader=lambda s:calls.append(s)
                if blocked=='market':w.cohort.pending[w.symbols[0]]=object()
                if blocked=='backoff':w.rest_retry_until=11.
                if blocked=='rolling':w.request_starts.extend([9.]*120)
                async def pause(_):w.stop.set()
                w.pause=pause
                try:
                    await w.history_loop()
                    self.assertEqual(calls,[])
                finally:release(w)
