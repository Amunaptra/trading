import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock
import json

from execution_layer_v4.src.successor_demo_quotes_v2 import DemoQuotes
from execution_layer_v4.src.successor_attempts_v2 import Attempts


class QuoteTests(unittest.TestCase):
    def setUp(self):
        self.clock=Mock(return_value=10000)
        self.feed=DemoQuotes(['BTCUSDT'],clock=self.clock)
        self.feed.connected=True

    def event(self, **changes):
        return dict(dict(e='bookTicker',s='BTCUSDT',E=9900,T=9890,u=1,b='99',a='100'),**changes)

    def test_exchange_age_is_not_restamped_at_retrieval(self):
        self.assertTrue(self.feed.accept(self.event()))
        self.clock.return_value=11000
        quote=self.feed.get('BTCUSDT',not_before_ms=9800,deadline_ms=11500)
        self.assertEqual(quote['observed_at_ms'],9890)
        self.assertEqual(quote['received_at_ms'],10000)

    def test_stale_future_crossed_wrong_symbol_and_cm_rejected(self):
        for changes in ({'E':7999},{'E':10001},{'T':7999},{'a':'98'},
                        {'s':'ETHUSDT'},{'st':2},{'b':'NaN'}):
            self.assertFalse(self.feed.accept(self.event(**changes)))

    def test_duplicate_and_reordered_rejected(self):
        self.assertTrue(self.feed.accept(self.event()))
        self.assertFalse(self.feed.accept(self.event()))
        self.assertFalse(self.feed.accept(self.event(u=2,E=9800)))
        self.assertEqual(self.feed.quotes['BTCUSDT']['update_id'],1)

    def test_disconnect_clears_generation_and_requires_new_event(self):
        self.feed.accept(self.event())
        self.feed.disconnect('ConnectionClosed')
        self.assertEqual(self.feed.quotes,{})
        self.assertFalse(self.feed.accept(self.event(u=2)))
        self.feed.connected=True
        self.assertTrue(self.feed.accept(self.event()))

    def test_preplan_stale_and_expired_never_pass(self):
        self.feed.accept(self.event())
        for kwargs in (dict(not_before_ms=9999),dict(deadline_ms=9999)):
            with self.assertRaises(ValueError):self.feed.get('BTCUSDT',**kwargs)
        self.clock.return_value=13000
        with self.assertRaises(ValueError):self.feed.get('BTCUSDT')

    def test_scope_and_status_bounded(self):
        with self.assertRaises(ValueError):DemoQuotes(['BAD-SYMBOL'])
        with self.assertRaises(ValueError):self.feed.get('ETHUSDT')
        self.feed.accept(self.event())
        self.assertEqual(self.feed.status()['fresh_symbol_count'],1)

    def test_full_capacity_subscriptions_bounded_exact_and_ordered(self):
        symbols=['P%04dUSDT'%i for i in range(1024)]
        feed=DemoQuotes(symbols,clock=self.clock)
        messages=feed.subscription_messages()
        self.assertEqual(len(messages),16)
        self.assertEqual([message['id'] for message in messages],list(range(1,17)))
        self.assertTrue(all(len(message['params'])==64 for message in messages))
        self.assertEqual([s for message in messages for s in message['params']],
            [s.lower()+'@bookTicker' for s in symbols])
        with self.assertRaises(ValueError):DemoQuotes(symbols+['ZZZZUSDT'])

    def test_control_acks_not_quotes_and_batch_rejection_isolated(self):
        pending={1,2}
        ws=Mock()
        ws.recv.return_value=json.dumps(dict(result=None,id=1))
        self.feed.consume(ws,pending)
        self.assertEqual(pending,{2})
        self.assertFalse(self.feed.subscription_acknowledged)
        ws.recv.return_value=json.dumps(dict(code=2,msg='bad subscription',id=2))
        self.feed.consume(ws,pending)
        self.assertTrue(self.feed.connected)
        self.assertFalse(self.feed.subscription_acknowledged)
        self.assertEqual(self.feed.status()['subscription_errors'],1)
        self.assertTrue(self.feed.accept(self.event()))
        self.assertEqual(self.feed.status()['fresh_symbol_count'],1)
        self.feed.disconnect()
        self.assertEqual(self.feed.quotes,{})

    def test_full_acknowledged_raw_and_wrapped_books(self):
        ws=Mock();pending={1}
        ws.recv.return_value=json.dumps(dict(result=None,id=1))
        self.feed.consume(ws,pending)
        self.assertTrue(self.feed.subscription_acknowledged)
        ws.recv.return_value=json.dumps(self.event())
        self.feed.consume(ws,pending)
        ws.recv.return_value=json.dumps(dict(stream='btcusdt@bookTicker',data=self.event(u=2)))
        self.feed.consume(ws,pending)
        self.assertEqual(self.feed.quotes['BTCUSDT']['update_id'],2)

    def test_post_plan_event_after_old_400ms_cutoff_is_accepted_within_original_deadline(self):
        import threading
        self.feed.accept(self.event())
        timer=threading.Timer(.55,lambda:self.feed.accept(self.event(E=10000,T=10000,u=2)))
        timer.start()
        try:quote=self.feed.get('BTCUSDT',not_before_ms=9999,deadline_ms=16000)
        finally:timer.join()
        self.assertEqual(quote['observed_at_ms'],10000)

    def test_rejected_event_classes_visible_without_refreshing_cached_quote(self):
        self.feed.accept(self.event())
        self.feed.accept(self.event())
        self.feed.accept(self.event(E=7000))
        counts=self.feed.status()['rejection_reasons']
        self.assertEqual(counts['duplicate_update'],1)
        self.assertEqual(counts['stale_event_timestamp'],1)
        self.assertEqual(self.feed.quotes['BTCUSDT']['observed_at_ms'],9890)

    def test_full_scope_partition_retains_all_symbols_without_overlap(self):
        symbols=['P%04dUSDT'%i for i in range(456)]
        feed=DemoQuotes(symbols,clock=self.clock)
        self.assertEqual(len(feed.shards),16)
        self.assertTrue(all(len(s.symbols)<=30 for s in feed.shards))
        self.assertEqual(set(feed.symbol_shard),set(symbols))
        self.assertEqual(sum(len(s.symbols) for s in feed.shards),456)
        self.assertFalse(any(s.shards for s in feed.shards))

    def test_shard_disconnect_does_not_clear_other_symbols_or_require_global_connection(self):
        feed=DemoQuotes(['P%04dUSDT'%i for i in range(456)],clock=self.clock)
        for shard in feed.shards:
            shard.connected=True;shard.subscription_acknowledged=True
        symbol='P0000USDT';other='P0060USDT'
        self.assertTrue(feed.accept(self.event(s=symbol)))
        self.assertTrue(feed.accept(self.event(s=other)))
        feed.symbol_shard[symbol].disconnect('ConnectionClosedError','keepalive ping timeout')
        with self.assertRaises(ValueError):feed.get(symbol,deadline_ms=9999)
        self.assertEqual(feed.get(other)['observed_at_ms'],9890)
        status=feed.status()
        self.assertFalse(status['connected'])
        self.assertEqual(status['connected_connection_count'],15)
        self.assertEqual(status['fresh_symbol_count'],1)
        self.assertEqual(status['error_type'],'ConnectionClosedError')
        self.assertEqual(status['shards'][0]['error_detail'],'keepalive ping timeout')

    def test_reconnection_never_reuses_old_shard_quotes(self):
        feed=DemoQuotes(['P%04dUSDT'%i for i in range(70)],clock=self.clock)
        shard=feed.shards[0];shard.connected=True
        self.assertTrue(feed.accept(self.event(s='P0000USDT')))
        shard.disconnect('ConnectionClosedError');shard.connected=True
        self.assertEqual(shard.quotes,{})
        self.assertTrue(feed.accept(self.event(s='P0000USDT',u=2)))
        self.clock.return_value=13000
        with self.assertRaises(ValueError):feed.get('P0000USDT',deadline_ms=13000)

    def test_full_start_has_one_io_thread_and_is_idempotent(self):
        from unittest.mock import patch
        feed=DemoQuotes(['P%04dUSDT'%i for i in range(456)],clock=self.clock)
        with patch('threading.Thread') as thread:
            feed.start();feed.start()
            self.assertEqual(thread.call_count,1)
            thread.return_value.start.assert_called_once()
        self.assertTrue(all(shard.thread is None for shard in feed.shards))

    def test_async_closed_socket_clears_cache_and_backoff_without_restamping(self):
        import asyncio
        from unittest.mock import patch, AsyncMock
        from types import ModuleType
        feed=self.feed
        event=self.event()
        class Socket:
            async def __aenter__(self):return self
            async def __aexit__(self,*args):pass
            def __aiter__(self):return self
            async def __anext__(self):
                if getattr(self,'done',False):raise StopAsyncIteration
                self.done=True
                return json.dumps(event)
        connection=Mock(return_value=Socket())
        module=ModuleType('websockets.asyncio.client');module.connect=connection
        with patch.dict('sys.modules',{'websockets.asyncio.client':module}), \
             patch('asyncio.sleep',new=AsyncMock(side_effect=asyncio.CancelledError)):
            with self.assertRaises(asyncio.CancelledError):asyncio.run(feed.run_async())
        self.assertFalse(feed.connected)
        self.assertEqual(feed.quotes,{})
        self.assertEqual(feed.reconnects,1)
        self.assertEqual(feed.status()['last_accepted_at_ms'],10000)
        self.assertEqual(feed.error_detail,'DemoWebSocketClosed')
        self.assertIn('btcusdt@bookTicker',connection.call_args[0][0])


class AttemptTests(unittest.TestCase):
    def test_durable_idempotent_and_bounded_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'attempts.sqlite3'
            attempts=Attempts(path)
            attempts.record(dict(candidate_id='a',finished_at_ms=1,status='REJECTED',reason='test'))
            attempts.record(dict(candidate_id='a',finished_at_ms=2,status='OVERRIDE'))
            attempts.record(dict(candidate_id='b',finished_at_ms=3,status='PROTECTED_OPEN'))
            restored=Attempts(path)
            self.assertEqual(restored.recent(1)[0]['candidate_id'],'b')
            self.assertEqual(restored.recent()[1]['status'],'REJECTED')
            with self.assertRaises(ValueError):restored.recent(129)
            self.assertEqual(len(restored.recent(1044,max_limit=1044)),2)
            with self.assertRaises(ValueError):restored.recent(2049,max_limit=2049)


if __name__=='__main__':unittest.main()
