"""Cohort-only shared public rules, bounded GET workers, no write authority."""
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from threading import Barrier, Lock
from unittest import TestCase
from unittest.mock import Mock, patch

from execution_layer_v4 import successor_demo_gateway_v2 as gateway_module
from execution_layer_v4 import successor_demo_consumer_v2 as consumer_module

def plans(count):
    return [dict(symbol='P%dUSDT'%i,candidate_id=str(i),expires_at_ms=20000,prepared_at_ms=900)
            for i in range(count)]


class ReadClient:
    def __init__(self):self.calls=[];self.lock=Lock();self.deadlines=[]

    @contextmanager
    def read_deadline(self,value):
        with self.lock:self.deadlines.append(value)
        yield

    def demo_get(self,path,params=None,*,signed=True):
        with self.lock:self.calls.append((path,params,signed))
        symbol=(params or {}).get('symbol')
        if path.endswith('exchangeInfo'):
            result={'symbols':[dict(symbol='P%dUSDT'%i,status='TRADING',contractType='PERPETUAL',
                filters=[dict(filterType='PRICE_FILTER',tickSize='.01'),
                    dict(filterType='LOT_SIZE',stepSize='1',minQty='1',maxQty='10000'),
                    dict(filterType='MARKET_LOT_SIZE',stepSize='1',minQty='1',maxQty='10000'),
                    dict(filterType='MIN_NOTIONAL',notional='5')]) for i in range(10)]}
        elif path.endswith('leverageBracket'):
            result=[dict(symbol=symbol,notionalCoef=1,brackets=[])]
        elif path.endswith('commissionRate'):
            result=dict(symbol=symbol,takerCommissionRate='.0005')
        else:raise AssertionError('unexpected endpoint: '+path)
        return dict(ok=True,data=result)


class SharedRulesTests(TestCase):
    def gateway(self):
        obj=gateway_module.DemoGateway.__new__(gateway_module.DemoGateway)
        obj.client=ReadClient();obj.symbol_ticks={};obj.pool=ThreadPoolExecutor(max_workers=7)
        self.addCleanup(lambda:obj.pool.shutdown(wait=True,cancel_futures=True))
        return obj

    @patch.object(gateway_module,'milliseconds',return_value=1000)
    def test_ten_symbols_use_one_rules_and_twenty_symbol_gets(self,_):
        obj=self.gateway();shared=obj.start_shared_rules(not_before_ms=900,deadline_ms=19000)
        with ThreadPoolExecutor(max_workers=10) as pool:
            jobs=[pool.submit(obj.prerequisites,'P%dUSDT'%i,deadline_ms=19000,shared_rules=shared)
                  for i in range(10)]
            rows=[job.result(timeout=3) for job in jobs]
        self.assertEqual(len(obj.client.calls),21)
        self.assertEqual(sum(call[0].endswith('exchangeInfo') for call in obj.client.calls),1)
        self.assertEqual({row['rules']['symbol'] for row in rows},{'P%dUSDT'%i for i in range(10)})
        self.assertEqual(set(obj.client.deadlines),{19000})
        self.assertEqual(obj.pool._max_workers,7)

    @patch.object(gateway_module,'milliseconds',return_value=1000)
    def test_failed_shared_read_is_not_retried_per_symbol(self,_):
        obj=self.gateway();original=obj.client.demo_get
        def read(path,*args,**kwargs):
            reply=original(path,*args,**kwargs)
            return dict(ok=False,error={'code':'ReadTimeout'}) if path.endswith('exchangeInfo') else reply
        obj.client.demo_get=read
        shared=obj.start_shared_rules(not_before_ms=900,deadline_ms=19000)
        for i in range(2):
            with self.assertRaisesRegex(ValueError,'ReadTimeout'):
                obj.prerequisites('P%dUSDT'%i,deadline_ms=19000,shared_rules=shared)
        self.assertEqual(sum(call[0].endswith('exchangeInfo') for call in obj.client.calls),1)

    def test_shared_request_rejects_preplan_or_expired_actual_start(self):
        obj=self.gateway()
        for now in (899,19000):
            with patch.object(gateway_module,'milliseconds',return_value=now):
                future=obj.start_shared_rules(not_before_ms=900,deadline_ms=19000)
                with self.assertRaisesRegex(ValueError,'outside_original_window'):future.result(timeout=2)
        self.assertEqual(obj.client.calls,[])

    @patch.object(gateway_module,'milliseconds',return_value=1000)
    def test_noncohort_preparation_stays_three_gets(self,_):
        obj=self.gateway();result=obj.prerequisites('P0USDT',deadline_ms=19000)
        self.assertEqual(len(obj.client.calls),3);self.assertEqual(result['rules']['symbol'],'P0USDT')

    @patch.object(consumer_module,'validate_signal_plan',return_value=[])
    @patch.object(consumer_module,'milliseconds',return_value=1000)
    def test_ten_outer_jobs_do_not_queue_behind_two_candidate_slots(self,*_):
        # A deterministic barrier proves all ten candidate jobs may start;
        # this is scheduling proof, NOT a live ten-order latency claim.
        obj=consumer_module.Consumer.__new__(consumer_module.Consumer)
        obj.full_universe=True;obj.limits={'max_open_positions':10};obj.gateway=Mock()
        barrier=Barrier(10)
        def facts(symbol,**kwargs):barrier.wait(timeout=3);return symbol
        obj.gateway.prerequisites.side_effect=facts;obj.gateway.account.return_value={}
        cohort=plans(10)
        try:
            jobs=obj.start_initial_reads(cohort)
            self.assertEqual(len([job.result(timeout=4) for job in jobs.values()]),10)
            obj.gateway.start_shared_rules.assert_called_once_with(not_before_ms=900,deadline_ms=19000)
            self.assertEqual(obj.initial_read_pool._max_workers,11)
            obj.gateway.configure.assert_not_called();obj.gateway.submit_entry.assert_not_called()
        finally:obj.initial_read_pool.shutdown(wait=True,cancel_futures=True)

    @patch.object(consumer_module,'validate_signal_plan',return_value=[])
    def test_later_plan_creates_new_rules_not_a_crossclose_cache(self,_):
        obj=consumer_module.Consumer.__new__(consumer_module.Consumer)
        obj.full_universe=True;obj.limits={'max_open_positions':10};obj.gateway=Mock()
        obj.gateway.account.return_value={};obj.gateway.prerequisites.return_value={}
        first=dict(plans(1)[0])
        second=dict(first,candidate_id='later',prepared_at_ms=1100)
        try:
            for now,plan in ((1000,first),(1200,second)):
                with patch.object(consumer_module,'milliseconds',return_value=now):
                    jobs=obj.start_initial_reads([plan])
                    for job in jobs.values():job.result(timeout=2)
            self.assertEqual(obj.gateway.start_shared_rules.call_count,2)
            self.assertEqual(obj.gateway.account.call_count,2)
            self.assertEqual(obj.gateway.start_shared_rules.call_args.kwargs['not_before_ms'],1100)
        finally:obj.initial_read_pool.shutdown(wait=True,cancel_futures=True)

    @patch.object(gateway_module,'milliseconds',return_value=1000)
    def test_shared_future_exception_does_not_turn_into_success(self,_):
        obj=self.gateway();future=Future();future.set_exception(OSError('offline'))
        with self.assertRaises(OSError):obj.prerequisites('P0USDT',deadline_ms=19000,shared_rules=future)
        self.assertFalse(any(call[0].endswith('exchangeInfo') for call in obj.client.calls))

    @patch.object(gateway_module,'milliseconds',return_value=1000)
    def test_symbol_validation_still_required_in_shared_document(self,_):
        obj=self.gateway();future=obj.start_shared_rules(not_before_ms=900,deadline_ms=19000)
        with self.assertRaisesRegex(ValueError,'demo_symbol_rules_missing'):
            obj.prerequisites('UNKNOWNUSDT',deadline_ms=19000,shared_rules=future)
