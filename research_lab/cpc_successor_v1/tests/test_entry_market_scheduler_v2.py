import asyncio
import io
import copy
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import MagicMock,patch
import urllib.error

from research_lab.cpc_successor_v1.entry_admission_v2 import evaluate_closed_work
from research_lab.cpc_successor_v1.entry_market_scheduler_v2 import MarketScheduler,validate_market_policy
from research_lab.cpc_successor_v1 import entry_market_capture_v2 as transport
from research_lab.cpc_successor_v1.tests.test_entry_admission_v2 import prepared
from research_lab.cpc_successor_v1.tests.test_entry_market_join_v2 import inputs
from research_lab.cpc_successor_v1.run_entry_feed_v2 import EntryFeedPilot

CONFIG=Path(__file__).resolve().parents[2]/'config'
POLICY=json.loads((CONFIG/'cpc_successor_market_scheduler_v2.json').read_text())

def job_inputs(side='long'):
    core,args,live=prepared(side);core.ingest(live,as_of_ms=args['as_of_ms'])
    work=core.take_batch(as_of_ms=args['as_of_ms'])[0]
    structures={side:args['structure']};barriers={side:args['barriers']}
    result=evaluate_closed_work(work,structures=structures,barriers=barriers,
        policy=args['policy'],as_of_ms=args['as_of_ms'],max_close_delay_ms=1000)
    return args,work,structures,barriers,result

class SchedulerTests(unittest.TestCase):
    def test_error_details_and_failed_host_weight_reach_audit_and_snapshot(self):
        detail=dict(source='demo_commission',http_status=400,exchange_code=-1021)
        failure=transport.MarketReadFailure('demo_commission_http_400',details=[detail])
        failure.request_counts={'demo_commission_get_attempts':1,'demo_host_weight_used':1700}
        s,args,job,reader,clock,audit=self.make(capture=MagicMock(side_effect=failure))
        s.enqueue(*job);asyncio.run(s.consume_one())
        self.assertEqual(s.snapshot()['latest_results']['AAAUSDT']['market_read_failures'],[detail])
        self.assertEqual(audit[-1][1]['result']['market_read_failures'],[detail])
        self.assertGreater(s.backoff_until-s.monotonic(),59)
        reader.assert_called_once()

    def make(self,side='long',capture=None):
        args,*job=job_inputs(side);clock=[args['as_of_ms']];audit=[]
        market={k:args[k] for k in ('quote','depth','commission')}
        market['request_counts']={'public_depth_get_attempts':1,'demo_commission_get_attempts':1}
        reader=capture or MagicMock(return_value=market)
        s=MarketScheduler(POLICY,args['policy'],symbols=['AAAUSDT','BBBUSDT'],weight_limit=2400,
            headroom_fraction=.7,capture=reader,clock=lambda:clock[0],
            audit=lambda kind,**data:audit.append((kind,data)),source_budget=lambda:True,max_delay_ms=1000)
        return s,args,job,reader,clock,audit

    def test_current_long_and_short_join_and_no_order_authority(self):
        for side in ('long','short'):
            s,args,job,reader,clock,audit=self.make(side)
            self.assertEqual(s.enqueue(*job),'QUEUED')
            asyncio.run(s.consume_one());reader.assert_called_once_with('AAAUSDT')
            r=s.latest['AAAUSDT']['joins'][side]
            self.assertEqual(r['status'],'ENTRY_MARKET_WINDOW_OBSERVED',r)
            self.assertFalse(r['eligible_for_execution'])
            self.assertEqual(s.inflight,0);self.assertNotIn('market',s.snapshot()['latest_results']['AAAUSDT'])

    def test_no_wait_geometry_or_old_pattern_causes_market_read(self):
        for status in ('WAIT_GEOMETRY','WAIT_BREAKOUT','WAIT_RETEST','INVALIDATED','UNAVAILABLE'):
            s,args,job,reader,clock,audit=self.make()
            job[-1]['long']['status']=status
            self.assertEqual(s.enqueue(*job),'NO_STRUCTURALLY_ADMISSIBLE_WINDOW')
            asyncio.run(s.consume_one());reader.assert_not_called()

    def test_duplicate_and_expiry_never_renew_source_time(self):
        s,args,job,reader,clock,audit=self.make();s.enqueue(*job)
        self.assertEqual(s.enqueue(*job),'DUPLICATE_OR_OLDER_CLOSE')
        clock[0]+=1001;asyncio.run(s.consume_one());reader.assert_not_called()
        self.assertEqual(s.latest['AAAUSDT']['reason_codes'],['original_close_deadline_expired'])

    def test_late_capture_does_not_join_or_retry(self):
        s,args,job,reader,clock,audit=self.make()
        response=reader.return_value
        def late(symbol):clock[0]+=1001;return response
        s.capture=late;s.enqueue(*job);asyncio.run(s.consume_one())
        self.assertNotIn('joins',s.latest['AAAUSDT'])
        self.assertIn('after_capture',s.latest['AAAUSDT']['reason_codes'][0])

    def test_shared_pressure_and_pair_budget_block_io_without_stale_chase(self):
        s,args,job,reader,clock,audit=self.make();s.enqueue(*job)
        s.source_budget=lambda:False;asyncio.run(s.consume_one());reader.assert_not_called()
        s.source_budget=lambda:True;s.starts.extend([s.monotonic()]*6)
        asyncio.run(s.consume_one());reader.assert_not_called()

    def test_retry_after_and_partial_read_counts_survive_failure(self):
        failure=transport.MarketReadFailure('demo_commission_http_429',123)
        failure.request_counts={'public_depth_get_attempts':1,'demo_commission_get_attempts':1}
        s,args,job,reader,clock,audit=self.make(capture=MagicMock(side_effect=failure))
        s.enqueue(*job);asyncio.run(s.consume_one())
        self.assertGreater(s.backoff_until-s.monotonic(),122)
        self.assertEqual(s.counts['demo_commission_get_attempts'],1)
        self.assertEqual(s.latest['AAAUSDT']['status'],'UNAVAILABLE')

    def test_observed_either_host_weight_blocks_following_capture(self):
        for host in ('public_host_weight_used','demo_host_weight_used'):
            s,args,job,reader,clock,audit=self.make()
            reader.return_value['request_counts'][host]=2616
            s.enqueue(*job);asyncio.run(s.consume_one())
            self.assertGreater(s.snapshot()['backoff_remaining_seconds'],59)
            other=copy.deepcopy(job);other[0]['symbol']='BBBUSDT';s.enqueue(*other)
            self.assertFalse(asyncio.run(s.consume_one()));self.assertEqual(reader.call_count,1)

    def test_capture_does_not_block_event_loop_and_two_inflight_is_hard_limit(self):
        async def check():
            release=threading.Event()
            reader=MagicMock(side_effect=lambda symbol:(release.wait(2) or True) and
                {**{k:inputs()[k] for k in ('quote','depth','commission')},'request_counts':{}})
            s,args,job,_,clock,audit=self.make(capture=reader);s.enqueue(*job)
            other=copy.deepcopy(job);other[0]['symbol']='BBBUSDT'
            s.enqueue(*other)
            tasks=[asyncio.create_task(s.consume_one()) for _ in range(2)]
            for _ in range(100):
                if s.inflight==2:break
                await asyncio.sleep(.001)
            self.assertEqual(s.inflight,2)
            self.assertFalse(await s.consume_one())
            release.set();await asyncio.gather(*tasks)
        asyncio.run(check())

    def test_hot_feed_queues_candidate_without_http_and_real_audit_callback_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            args,work,structures,barriers,result=job_inputs()
            feedpolicy=json.loads((CONFIG/'cpc_successor_entry_feed_pilot_v2.json').read_text())
            reader=MagicMock(return_value={**{k:args[k] for k in ('quote','depth','commission')},'request_counts':{}})
            w=EntryFeedPilot(Path(tmp),dict(feedpolicy,pilot_symbols=1,market_reads_enabled=True),
                args['policy'],['AAAUSDT'],2400,clock=lambda:args['as_of_ms'],
                market_policy=POLICY,market_capture=reader)
            core,_,live=prepared();w.core=core
            w.contexts[('AAAUSDT',args['structure']['decision_time'])]=(structures,barriers)
            w.process_closed(live);reader.assert_not_called()
            w.market.source_budget=lambda:True
            asyncio.run(w.market.consume_one())
            self.assertEqual(w.market.latest['AAAUSDT']['status'],'CURRENT_MARKET_EVALUATED')
            self.assertFalse(w.snapshot()['orders_enabled'])

    def test_authority_and_resource_bounds_cannot_be_expanded(self):
        for key,value in [('orders_enabled',True),('execution_authority','V4'),('max_inflight',3),
            ('max_pending',13),('max_captures_per_minute',7),('diagnostic_notional_usdt',0)]:
            with self.assertRaises(ValueError):validate_market_policy(dict(POLICY,**{key:value}))

class TransportTests(unittest.TestCase):
    def test_http_error_body_keeps_only_bounded_numeric_code_and_weight(self):
        error=urllib.error.HTTPError('dummy?signature=DO_NOT_LOG',400,'PRIVATE',
            {'X-MBX-USED-WEIGHT-1M':'1800'},io.BytesIO(b'{"code":-1021,"msg":"secret signature=DO_NOT_LOG"}'))
        with patch('urllib.request.urlopen',side_effect=error):
            with self.assertRaises(transport.MarketReadFailure) as caught:
                transport._read(urllib.request.Request('https://demo-fapi.binance.com'),label='demo_commission')
        detail=caught.exception.details[0]
        self.assertEqual(detail['exchange_code'],-1021);self.assertEqual(detail['host_weight_used'],1800)
        self.assertNotIn('secret',json.dumps(detail));self.assertNotIn('DO_NOT_LOG',json.dumps(detail))
        self.assertEqual(str(caught.exception),'demo_commission_http_400')

    def test_invalid_error_bodies_never_become_exchange_codes(self):
        for body in (b'x'*4097,b'not json',b'[]',b'{"code":true}',b'{"code":"-1021"}',b'{"code":-999999}'):
            error=urllib.error.HTTPError('dummy',400,'PRIVATE',{},io.BytesIO(body))
            with patch('urllib.request.urlopen',side_effect=error):
                with self.assertRaises(transport.MarketReadFailure) as caught:
                    transport._read(urllib.request.Request('https://demo-fapi.binance.com'),label='demo_commission')
            self.assertIsNone(caught.exception.details[0]['exchange_code'])

    def test_aggregate_preserves_two_host_numeric_errors(self):
        capture=transport.ReadOnlyMarketCapture({'base_url':'https://demo-fapi.binance.com'})
        def book(symbol,counts):
            raise transport.MarketReadFailure('public_depth_http_400',details=[{'source':'public_depth','exchange_code':-1121}])
        def build(settings,counts):
            def fee(symbol):
                raise transport.MarketReadFailure('demo_commission_http_400',details=[{'source':'demo_commission','exchange_code':-1021}])
            return fee
        with patch.object(transport,'capture_public_depth',side_effect=book),patch.object(transport,'build_demo_commission_reader',side_effect=build):
            with self.assertRaises(transport.MarketReadFailure) as caught:capture('AAAUSDT')
        self.assertEqual([d['exchange_code'] for d in caught.exception.details],[-1121,-1021])

    def test_failed_fee_preserves_host_weight_without_retry(self):
        counts={'demo_commission_get_attempts':0}
        reader=transport.build_demo_commission_reader({'base_url':'https://demo-fapi.binance.com'},counts)
        reader.__self__.client.api_key='fixture-key';reader.__self__.client.api_secret='fixture-secret'
        failure=transport.MarketReadFailure('demo_commission_http_400',details=[{'host_weight_used':1800}])
        with patch.object(transport,'_read',side_effect=failure) as read:
            with self.assertRaises(transport.MarketReadFailure):reader('AAAUSDT')
        read.assert_called_once();self.assertEqual(counts['demo_host_weight_used'],1800)

    def test_both_host_failures_preserve_longest_backoff_and_attempts(self):
        capture=transport.ReadOnlyMarketCapture({'base_url':'https://demo-fapi.binance.com'})
        def book(symbol,counts):
            counts['public_depth_get_attempts']+=1
            raise transport.MarketReadFailure('public_depth_transport_unavailable',1)
        def build(settings,counts):
            def fee(symbol):
                counts['demo_commission_get_attempts']+=1
                raise transport.MarketReadFailure('demo_commission_http_429',123)
            return fee
        with patch.object(transport,'capture_public_depth',side_effect=book),patch.object(transport,'build_demo_commission_reader',side_effect=build):
            with self.assertRaises(transport.MarketReadFailure) as caught:capture('AAAUSDT')
        self.assertEqual(caught.exception.retry_after,123)
        self.assertEqual(caught.exception.request_counts,{'public_depth_get_attempts':1,'demo_commission_get_attempts':1})

    def test_probe_output_is_unique_and_inside_pilot_write_scope(self):
        from ..run_entry_market_transport_probe_v2 import validate_output
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);parent=root/'research_lab/runtime/entry_v2_pilot';parent.mkdir(parents=True)
            name='cpc_successor_market_transport_probe_v2_fixture.json'
            self.assertEqual(validate_output(root,parent/name),(parent/name).resolve())
            for invalid in (parent.parent/name,parent/'other.json',root/name):
                with self.assertRaisesRegex(ValueError,'scope_invalid'):validate_output(root,invalid)
            (parent/name).touch()
            with self.assertRaisesRegex(ValueError,'already_exists'):validate_output(root,parent/name)

    def test_demo_only_get_allowlist_rejects_writes_and_wrong_endpoint_before_io(self):
        reader=transport.build_demo_commission_reader({'base_url':'https://demo-fapi.binance.com'}, {})
        client=reader.__self__.client
        with patch('urllib.request.urlopen',side_effect=AssertionError('no_network')):
            for method,base,path,signed in [('POST',client.base_url,'/fapi/v1/order',True),
                ('GET','https://fapi.binance.com','/fapi/v1/commissionRate',True),
                ('GET',client.base_url,'/fapi/v1/account',True),('GET',client.base_url,'/fapi/v1/commissionRate',False)]:
                with self.assertRaisesRegex(transport.MarketReadFailure,'allowlist'):
                    client._request(method,base,path,{'symbol':'AAAUSDT'},signed)
        with self.assertRaises(ValueError):transport.build_demo_commission_reader({'base_url':'https://fapi.binance.com'}, {})

    def test_signed_get_rate_normalization_and_endpoint_pinned(self):
        counts={'demo_commission_get_attempts':0}
        reader=transport.build_demo_commission_reader({'base_url':'https://demo-fapi.binance.com'}, counts)
        reader.__self__.client.api_key='fixture-key';reader.__self__.client.api_secret='fixture-secret'
        with patch.object(transport,'_read',return_value=({'symbol':'AAAUSDT','takerCommissionRate':'0.0005'},20,123)) as read:
            value=reader('AAAUSDT')
        self.assertEqual(value['execution_environment'],'binance_futures_demo')
        self.assertEqual(value['taker_rate'],'0.0005');self.assertEqual(counts['demo_commission_get_attempts'],1)
        request=read.call_args.args[0]
        self.assertTrue(request.full_url.startswith('https://demo-fapi.binance.com/fapi/v1/commissionRate?'))
        self.assertEqual(request.method,'GET')

    def test_429_and_missing_header_are_sanitized_backoffs(self):
        error=urllib.error.HTTPError('dummy?signature=DO_NOT_LOG',429,'rate',{'Retry-After':'125'},None)
        with patch('urllib.request.urlopen',side_effect=error):
            with self.assertRaises(transport.MarketReadFailure) as ctx:
                transport._read(urllib.request.Request('https://demo-fapi.binance.com'),label='demo_commission')
        self.assertEqual(ctx.exception.retry_after,125);self.assertNotIn('signature',str(ctx.exception))
        response=MagicMock();response.__enter__.return_value=response;response.read.return_value=b'{}';response.headers={}
        with patch('urllib.request.urlopen',return_value=response):
            with self.assertRaisesRegex(transport.MarketReadFailure,'weight_unknown'):
                transport._read(urllib.request.Request('https://fapi.binance.com'),label='public_depth')
