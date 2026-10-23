import asyncio
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch
import urllib.error

from research_lab.cpc_successor_v1 import run_entry_feed_v2 as feed
from research_lab.cpc_successor_v1.tests.test_entry_admission_v2 import prepared
from research_lab.cpc_successor_v1.tests.test_entry_market_join_v2 import inputs

POLICY=json.loads((Path(__file__).resolve().parents[2]/'config/cpc_successor_entry_feed_pilot_v2.json').read_text())


class FeedTests(unittest.TestCase):
    def worker(self,root,**kwargs):
        args=inputs();policy=dict(POLICY,pilot_symbols=1,market_reads_enabled=False)
        worker=feed.EntryFeedPilot(root,policy,args['policy'],['AAAUSDT'],2400,
            clock=lambda:args['as_of_ms'],**kwargs)
        return worker,args

    def test_bounded_membership_deterministic_and_independent_of_v1_scores(self):
        names=sorted(['BTCUSDT','ETHUSDT']+[f'T{i:03}USDT' for i in range(523)])
        universe=dict(schema_version='SharedPublicUniverseV1',market_environment='binance_usdm_public',
            received_at_ms=1000,symbols=names,raw_payload={'rateLimits':[dict(rateLimitType='REQUEST_WEIGHT',
                interval='MINUTE',intervalNum=1,limit=2400)]})
        symbols,limit=feed.select_pilot(universe,12,2000)
        self.assertEqual(len(symbols),12);self.assertIn('BTCUSDT',symbols);self.assertIn('ETHUSDT',symbols)
        self.assertEqual(feed.select_pilot(universe,12,2000),(symbols,limit))
        with self.assertRaises(ValueError):feed.select_pilot(dict(universe,received_at_ms=3000),12,2000)
        with self.assertRaises(ValueError):feed.select_pilot(dict(universe,raw_payload={}),12,2000)

    def test_policy_cannot_turn_on_private_or_order_capabilities_or_expand_pilot(self):
        for key,value in (('orders_enabled',True),('market_reads_enabled','true'),
            ('execution_authority','V4'),('pilot_symbols',13),('rest_request_interval_seconds',1),
            ('max_audit_queue',10000)):
            with self.assertRaises(ValueError):feed.validate_policy(dict(POLICY,**{key:value}))

    def test_actual_closed_receipt_feeds_both_side_core_without_network_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker,args=self.worker(Path(tmp));core,_,live=prepared()
            worker.core=core;short=inputs('short')
            worker.contexts[('AAAUSDT',args['structure']['decision_time'])]=(
                {'long':args['structure'],'short':short['structure']},
                {'long':args['barriers'],'short':short['barriers']})
            with patch('urllib.request.urlopen',side_effect=AssertionError('no_read_on_closed_hot_path')):
                worker.process_closed(live)
            result=worker.last_results['AAAUSDT']['results']
            self.assertEqual(result['long']['status'],'ENTRY_WINDOW_OBSERVED')
            self.assertEqual(result['short']['status'],'WAIT_BREAKOUT')
            self.assertEqual(worker.snapshot()['private_exchange_requests'],0)
            self.assertEqual(worker.audit_queue.qsize(),2)

    def test_source_health_does_not_claim_bootstrap_or_forming_frames_as_closed_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker,args=self.worker(Path(tmp));worker.connected=worker.acked=True
            worker.seeded.add('AAAUSDT');worker.repairs.clear();worker.last_frames['AAAUSDT']=args['as_of_ms']
            worker.contexts[('AAAUSDT',args['structure']['decision_time'])]=({}, {})
            self.assertEqual(worker.snapshot()['health_state'],'WARMING')
            worker.last_closes['AAAUSDT']=args['receipts'][-1]['close_time']
            self.assertEqual(worker.snapshot()['health_state'],'HEALTHY_SOURCE')
            worker.repairs['AAAUSDT']='GAP'
            self.assertEqual(worker.snapshot()['health_state'],'DEGRADED')
            worker.repairs.clear();worker.connected=False
            self.assertEqual(worker.snapshot()['health_state'],'DEGRADED')

    def test_shared_backoff_or_repair_pressure_blocks_extra_public_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker,args=self.worker(Path(tmp));p=Path(tmp)/'research_lab/runtime/shared_public_capture_status.json'
            p.parent.mkdir(parents=True)
            state=dict(schema_version='SharedPublicCaptureStatusV1',source_environment='binance_usdm_public',
                health_state='HEALTHY',generated_at_ms=args['as_of_ms'],
                bounds={'shared_backoff_remaining_seconds':0},websocket={'queued_repairs':0})
            p.write_text(json.dumps(state));self.assertTrue(worker.shared_budget_available())
            state['websocket']['queued_repairs']=1;p.write_text(json.dumps(state))
            self.assertFalse(worker.shared_budget_available())
            state['websocket']['queued_repairs']=0;state['bounds']['shared_backoff_remaining_seconds']=1
            p.write_text(json.dumps(state));self.assertFalse(worker.shared_budget_available())

    def test_sparse_forming_updates_are_not_missing_actual_closed_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker,args=self.worker(Path(tmp));worker.connected=worker.acked=True
            worker.seeded.add('AAAUSDT');worker.repairs.clear()
            worker.contexts[('AAAUSDT',args['structure']['decision_time'])]=({}, {})
            worker.last_closes['AAAUSDT']=args['receipts'][-1]['close_time']
            status=worker.snapshot()
            self.assertEqual(status['health_state'],'HEALTHY_SOURCE')
            self.assertEqual(status['stale_frame_symbols'],['AAAUSDT'])
            self.assertTrue(status['admission']['transport_installed'])
            worker.last_closes.clear()
            self.assertIn('current_closed_event_not_observed_for_all_symbols',worker.snapshot()['health_reasons'])

    def test_http_429_retry_after_and_missing_weight_header_are_not_ignored(self):
        error=urllib.error.HTTPError('public_url',429,'limit',{'Retry-After':'123'},None)
        with patch('urllib.request.urlopen',side_effect=error):
            with self.assertRaises(feed.PublicBackoff) as ctx:feed.capture_history('AAAUSDT')
        self.assertEqual(ctx.exception.seconds,123)
        response=MagicMock();response.__enter__.return_value=response
        response.read.return_value=b'[]';response.headers={}
        with patch('urllib.request.urlopen',return_value=response):
            with self.assertRaisesRegex(feed.PublicBackoff,'weight_header_unknown'):
                feed.capture_history('AAAUSDT')

    def test_audit_queue_backpressure_is_a_visible_stop_not_silent_loss(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker,args=self.worker(Path(tmp))
            for i in range(worker.policy['max_audit_queue']):worker.audit('FIXTURE',i=i)
            with self.assertRaisesRegex(RuntimeError,'backpressure_stop'):worker.audit('EXTRA')

    def test_entry_policy_authority_cannot_be_promoted_by_pilot(self):
        with tempfile.TemporaryDirectory() as tmp:
            args=inputs();entry=dict(args['policy'],execution_authority='V4')
            with self.assertRaisesRegex(ValueError,'entry_policy_authority'):
                feed.EntryFeedPilot(Path(tmp),dict(POLICY,pilot_symbols=1,market_reads_enabled=False),entry,['AAAUSDT'],2400)

    def test_invalid_close_cannot_claim_live_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker,args=self.worker(Path(tmp));live=prepared()[2]
            with self.assertRaises(ValueError):worker.process_closed(dict(live,symbol='UNKNOWNUSDT'))
            self.assertFalse(worker.last_closes)

    def test_context_freezing_is_off_hot_path_and_records_source_cutoff(self):
        async def run(root):
            reader=MagicMock(return_value=({},{}));worker,args=self.worker(root,context_reader=reader)
            task=asyncio.create_task(worker.contexts_loop())
            for _ in range(100):
                if worker.counts['contexts_captured']:break
                await asyncio.sleep(.001)
            worker.stop.set();await task
            reader.assert_called_once()
            self.assertIn(('AAAUSDT',args['structure']['decision_time']),worker.contexts)
            self.assertEqual(worker.audit_queue.get_nowait()['kind'],'CONTEXT_FROZEN')
        with tempfile.TemporaryDirectory() as tmp:asyncio.run(run(Path(tmp)))

    def test_websocket_recovers_after_disconnect_without_marking_backoff_connected(self):
        from research_lab.cpc_successor_v1.tests.test_entry_market_probe_v2 import SocketFixture
        async def run(root):
            attempts=[]
            worker,args=self.worker(root)
            live=prepared()[2]
            event={'stream':'aaausdt@kline_5m','data':{'e':'kline','s':'AAAUSDT','E':live['event_time_ms'],
                'k':{'s':'AAAUSDT','i':'5m','x':True,'t':live['open_time'],'T':live['close_time'],
                    'o':live['open'],'h':live['high'],'l':live['low'],'c':live['close']}}}
            def connect(*a,**k):
                attempts.append(1)
                return SocketFixture(error=OSError()) if len(attempts)==1 else SocketFixture(event)
            worker.connect_factory=connect
            async def pause(seconds):
                self.assertFalse(worker.connected)
                if len(attempts)>1:worker.stop.set()
            worker.pause=pause
            def process(row):worker.counts['processed_fixture']+=1;worker.stop.set()
            worker.process_closed=process
            await worker.websocket_loop()
            self.assertEqual(len(attempts),2)
            self.assertEqual(worker.counts['processed_fixture'],1)
            self.assertEqual(worker.counts['ws_reconnects'],1)
        with tempfile.TemporaryDirectory() as tmp:asyncio.run(run(Path(tmp)))
