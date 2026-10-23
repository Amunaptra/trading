"""Idle retirement occurs before ONE request; it never grants retry authority."""
import threading
import unittest
from unittest.mock import Mock,patch
import requests
from execution_layer_v4.src import successor_demo_transport_v2 as m


class SessionIdleTests(unittest.TestCase):
    def client(self):
        c=m.DemoTransport.__new__(m.DemoTransport)
        c._local=threading.local();c._metrics_lock=threading.Lock()
        c._read_metrics=dict(requests=0,retries=0,deadline_exhausted=0)
        c.api_key='FIXTURE';c.api_secret='FIXTURE';c.recv_window=5000
        c.has_credentials=Mock(return_value=True);c.session_max_idle_seconds=60
        return c

    def response(self):return Mock(ok=True,status_code=200,json=Mock(return_value={}))

    def test_recent_session_is_reused_and_timestamp_renewed(self):
        c=self.client();old=Mock();old.request.return_value=self.response()
        c._local.session=old;c._local.session_last_used_at=99
        with patch.object(m.time,'monotonic',return_value=100),patch('requests.Session') as create:
            self.assertTrue(c.demo_get('/fapi/v2/account')['ok'])
        create.assert_not_called();old.close.assert_not_called()
        self.assertEqual(100,c._local.session_last_used_at)

    def test_exact_idle_boundary_and_missing_age_retire_before_request(self):
        for stamp in (40,None,101):
            c=self.client();old,new=Mock(),Mock();new.request.return_value=self.response()
            c._local.session=old
            if stamp is not None:c._local.session_last_used_at=stamp
            with patch.object(m.time,'monotonic',return_value=100),patch('requests.Session',return_value=new):
                self.assertTrue(c.demo_get('/fapi/v2/account')['ok'])
            old.close.assert_called_once();old.request.assert_not_called()
            new.request.assert_called_once();self.assertFalse(new.trust_env)

    def test_idle_retirement_does_not_retry_unknown_post_or_delete(self):
        for method,path in (('POST','/fapi/v1/order'),('POST','/fapi/v1/algoOrder'),
                            ('DELETE','/fapi/v1/order')):
            c=self.client();old,new=Mock(),Mock();new.request.side_effect=requests.ReadTimeout('PRIVATE')
            c._local.session=old;c._local.session_last_used_at=1
            with patch.object(m.time,'monotonic',return_value=100),patch('requests.Session',return_value=new):
                reply=c._request(method,m.DEMO,path,signed=True)
            self.assertFalse(reply['ok']);self.assertEqual({'code':'ReadTimeout'},reply['error'])
            old.request.assert_not_called();new.request.assert_called_once()

    def test_expired_read_deadline_does_not_even_replace_idle_session(self):
        c=self.client();old=Mock();c._local.session=old;c._local.session_last_used_at=0
        with patch.object(m.time,'time',return_value=100),patch('requests.Session') as create:
            with c.read_deadline(99999):reply=c.demo_get('/fapi/v2/account')
        self.assertEqual('READ_DEADLINE_EXHAUSTED',reply['error']['code'])
        old.close.assert_not_called();old.request.assert_not_called();create.assert_not_called()

    def test_recent_post_still_has_one_network_attempt(self):
        c=self.client();old=Mock();old.request.side_effect=requests.ReadTimeout('PRIVATE')
        c._local.session=old;c._local.session_last_used_at=99
        with patch.object(m.time,'monotonic',return_value=100):
            c._request('POST',m.DEMO,'/fapi/v1/order',signed=True)
        old.request.assert_called_once();old.close.assert_not_called()

    def test_configuration_is_bounded_before_credentials_load(self):
        for value in (True,0,4,301,60.0,'60',None):
            with patch.object(m.BinanceClient,'__init__') as initialize:
                with self.assertRaisesRegex(ValueError,'http_session_idle'):
                    m.DemoTransport(dict(environment='binance_futures_demo',base_url=m.DEMO,
                        successor_http_session_max_idle_seconds=value))
                initialize.assert_not_called()

    def test_thread_local_sessions_are_not_closed_by_other_threads(self):
        c=self.client();parent=Mock();c._local.session=parent;c._local.session_last_used_at=1
        new=Mock();new.request.return_value=self.response();result=[]
        def child():result.append(c.demo_get('/fapi/v2/account'))
        with patch.object(m.time,'monotonic',return_value=100),patch('requests.Session',return_value=new):
            thread=threading.Thread(target=child);thread.start();thread.join(timeout=2)
        self.assertEqual(1,len(result));self.assertTrue(result[0]['ok'])
        parent.close.assert_not_called();parent.request.assert_not_called()
        self.assertIs(parent,c._local.session)


if __name__=='__main__':unittest.main()
