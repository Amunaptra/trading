from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import threading
import unittest
from unittest.mock import Mock,patch
import urllib.parse

import requests
from execution_layer_v4.src import successor_demo_transport_v2 as transport
from execution_layer_v4 import successor_demo_gateway_v2 as gateway


@contextmanager
def read_window(_deadline):yield


class ReadRecoveryTests(unittest.TestCase):
    def client(self):
        c=transport.DemoTransport.__new__(transport.DemoTransport)
        c._local=threading.local();c._metrics_lock=threading.Lock()
        c._read_metrics=dict(requests=0,retries=0,deadline_exhausted=0)
        c.api_key='FIXTURE';c.api_secret='FIXTURE';c.recv_window=5000
        c.has_credentials=Mock(return_value=True)
        return c

    def test_scoped_get_retries_once_new_session_and_signature(self):
        c=self.client();clock=[1.]
        first,second=Mock(),Mock()
        def failed(*args,**kwargs):
            clock[0]+=.5
            raise requests.ReadTimeout('fixture error that must never escape')
        first.request.side_effect=failed
        second.request.return_value=Mock(ok=True,status_code=200,json=Mock(return_value={'value':1}))
        with patch.object(transport.time,'time',side_effect=lambda:clock[0]),patch('requests.Session',side_effect=[first,second]):
            with c.read_deadline(6000):reply=c.demo_get('/fapi/v2/account')
        self.assertTrue(reply['ok']);self.assertEqual(reply['read_attempt_count'],2)
        self.assertEqual(reply['read_started_at_ms'],1500)
        old=urllib.parse.parse_qs(first.request.call_args.kwargs['params'])
        new=urllib.parse.parse_qs(second.request.call_args.kwargs['params'])
        self.assertGreater(int(new['timestamp'][0]),int(old['timestamp'][0]))
        self.assertNotEqual(new['signature'],old['signature'])
        first.close.assert_called_once();self.assertEqual(c.read_metrics()['retries'],1)
        self.assertIsNone(c._local.read_deadline_ms)

    def test_no_retry_for_writes_or_unscoped_recovery_reads(self):
        for method,path in [('POST','/fapi/v1/order'),('DELETE','/fapi/v1/algoOrder'),('GET','/fapi/v1/order')]:
            c=self.client();session=Mock();session.request.side_effect=requests.ReadTimeout('private fixture URL')
            with patch('requests.Session',return_value=session):
                reply=c._request(method,transport.DEMO,path,signed=True)
            self.assertEqual(session.request.call_count,1)
            self.assertEqual(reply['error'],{'code':'ReadTimeout'})

    def test_expired_scope_cannot_issue_network_or_write(self):
        c=self.client()
        with patch.object(transport.time,'time',return_value=10),patch('requests.Session') as session:
            with c.read_deadline(9999):
                self.assertEqual(c.demo_get('/fapi/v2/account')['error']['code'],'READ_DEADLINE_EXHAUSTED')
                with self.assertRaisesRegex(RuntimeError,'read_window_cannot_write'):
                    c._request('POST',transport.DEMO,'/fapi/v1/order',signed=True)
            session.assert_not_called()

    def test_permanent_http_failure_does_not_retry(self):
        c=self.client();session=Mock()
        session.request.return_value=Mock(ok=False,status_code=429,json=Mock(return_value={'code':-1003}))
        with patch.object(transport.time,'time',return_value=1),patch('requests.Session',return_value=session):
            with c.read_deadline(6000):reply=c.demo_get('/fapi/v2/account')
        self.assertFalse(reply['ok']);self.assertEqual(session.request.call_count,1)

    def test_initial_seven_reads_are_concurrent(self):
        g=gateway.DemoGateway.__new__(gateway.DemoGateway)
        g.pool=ThreadPoolExecutor(max_workers=7);self.addCleanup(g.pool.shutdown)
        g.client=Mock(read_deadline=read_window)
        barrier=threading.Barrier(7)
        def read():barrier.wait(timeout=2);return {'ok':True,'data':1}
        g._prerequisite_calls=Mock(return_value={k:read for k in ('brackets','commission','rules')})
        g._account_calls=Mock(return_value={k:read for k in ('balance','positions','entry_orders','mode')})
        g._prerequisite_result=Mock(return_value='facts');g._account_result=Mock(return_value='account')
        self.assertEqual(g.preparation('BTCUSDT',deadline_ms=999999),('facts','account'))
        values,stamps=g._account_result.call_args.args
        self.assertEqual(len(values),7);self.assertEqual(len(stamps),7)

    def test_missing_ws_uses_exchange_quote_clock_and_retains_http_attempt_clock(self):
        g=gateway.DemoGateway.__new__(gateway.DemoGateway)
        g.quotes=Mock();g.quotes.get.side_effect=ValueError('demo_stream_fresh_post_plan_quote_unavailable')
        g.client=Mock(read_deadline=read_window)
        g.client.demo_get.return_value=dict(ok=True,read_started_at_ms=11300,
            data=dict(symbol='BTCUSDT',bidPrice='99',askPrice='100',time=11200))
        with patch.object(gateway,'milliseconds',side_effect=[11000,11000,11400,11400]):
            quote=g.market('BTCUSDT',not_before_ms=10900,deadline_ms=16000)
        self.assertEqual(quote['observed_at_ms'],11200)
        self.assertEqual(quote['read_started_at_ms'],11300)
        self.assertEqual(quote['quote_transport'],'DEMO_REST_FRESH_RECOVERY')
        g.client.demo_get.assert_called_once_with('/fapi/v1/ticker/bookTicker',{'symbol':'BTCUSDT'},signed=False)

    def test_stale_rest_recovery_is_rejected_not_restamped(self):
        g=gateway.DemoGateway.__new__(gateway.DemoGateway)
        g.quotes=Mock();g.quotes.get.side_effect=ValueError('demo_stream_fresh_post_plan_quote_unavailable')
        g.client=Mock(read_deadline=read_window)
        g.client.demo_get.return_value=dict(ok=True,read_started_at_ms=11000,
            data=dict(symbol='BTCUSDT',bidPrice='99',askPrice='100',time=11300))
        with patch.object(gateway,'milliseconds',side_effect=[11000,11000,14100]):
            with self.assertRaisesRegex(ValueError,'not_fresh'):
                g.market('BTCUSDT',not_before_ms=10900,deadline_ms=16000)


if __name__=='__main__':unittest.main()
