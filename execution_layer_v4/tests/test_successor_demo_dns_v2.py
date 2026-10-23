"""Bounded DNS/TCP, original TLS identity, no global patches or write retry."""
from concurrent.futures import ThreadPoolExecutor
import socket
import threading
import time
import unittest
from unittest.mock import Mock, patch

import urllib3.poolmanager
from urllib3.connection import HTTPSConnection
from urllib3.exceptions import ConnectTimeoutError, NewConnectionError
from execution_layer_v4.src import successor_demo_dns_v2 as m
from execution_layer_v4.src import successor_demo_transport_v2 as transport


def records():
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('192.0.2.1', 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('192.0.2.2', 443))]


class DemoDNSTests(unittest.TestCase):
    def test_seven_cold_connections_share_one_lookup(self):
        resolver=m.DemoResolver();started=threading.Event();release=threading.Event()
        def lookup(*args):started.set();release.wait(2);return records()
        with patch.object(m.socket,'getaddrinfo',side_effect=lookup) as call:
            with ThreadPoolExecutor(max_workers=7) as pool:
                jobs=[pool.submit(resolver.resolve,1) for _ in range(7)]
                self.assertTrue(started.wait(1));release.set()
                self.assertTrue(all(len(job.result(2))==2 for job in jobs))
            self.assertEqual(1,call.call_count)
        self.assertEqual(1,resolver.metrics()['lookups'])

    def test_stuck_lookup_is_bounded_and_does_not_spawn_retry_workers(self):
        resolver=m.DemoResolver();release=threading.Event();started=threading.Event()
        def lookup(*args):started.set();release.wait(2);return records()
        try:
            with patch.object(m.socket,'getaddrinfo',side_effect=lookup) as call:
                before=time.monotonic()
                for _ in range(7):
                    with self.assertRaises(socket.timeout):resolver.resolve(.01)
                self.assertLess(time.monotonic()-before,1)
                self.assertTrue(started.is_set());self.assertEqual(1,call.call_count)
                self.assertTrue(resolver.metrics()['lookup_inflight'])
                release.set()
                self.assertEqual(2,len(resolver.resolve(1)))
                self.assertEqual(1,call.call_count)
        finally:release.set()

    def test_expired_answer_is_not_used_when_refresh_fails(self):
        resolver=m.DemoResolver()
        with patch.object(m.socket,'getaddrinfo',return_value=records()):resolver.resolve(1)
        with resolver._lock:resolver._expires=0
        with patch.object(m.socket,'getaddrinfo',side_effect=OSError('PRIVATE ERROR')):
            with self.assertRaisesRegex(OSError,'^demo_dns_resolution_unavailable$'):
                resolver.resolve(1)
        self.assertEqual(1,resolver.metrics()['lookup_failures'])

    def test_ttl_configuration_is_bounded(self):
        for value in (True,4,61,30.,'30',None):
            with self.assertRaises(ValueError):m.DemoResolver(value)

    def test_cached_addresses_rotate_without_a_new_resolution(self):
        resolver=m.DemoResolver()
        with patch.object(m.socket,'getaddrinfo',return_value=records()) as call:
            first=resolver.resolve(1);second=resolver.resolve(1)
        self.assertNotEqual(first[0],second[0]);self.assertEqual(set(first),set(second))
        self.assertEqual(1,call.call_count);self.assertEqual(1,resolver.metrics()['cache_hits'])

    def test_empty_invalid_or_wrong_port_answer_fails_closed(self):
        for answer in ([],[(socket.AF_INET,socket.SOCK_STREAM,6,'',('not-an-ip',443))],
                       [(socket.AF_INET,socket.SOCK_STREAM,6,'',('192.0.2.1',80))]):
            with patch.object(m.socket,'getaddrinfo',return_value=answer):
                with self.assertRaises(OSError):m.DemoResolver().resolve(1)

    def test_adapter_registry_is_private_and_http_retry_disabled(self):
        registry=dict(urllib3.poolmanager.pool_classes_by_scheme)
        first,second=m.DemoDNSAdapter(m.DemoResolver()),m.DemoDNSAdapter(m.DemoResolver())
        self.addCleanup(first.close);self.addCleanup(second.close)
        self.assertEqual(registry,urllib3.poolmanager.pool_classes_by_scheme)
        a=first.poolmanager.pool_classes_by_scheme['https'].ConnectionCls
        b=second.poolmanager.pool_classes_by_scheme['https'].ConnectionCls
        self.assertIsNot(a.resolver,b.resolver)
        self.assertEqual(0,first.max_retries.total)

    def connection(self,host=m.HOST,port=443):
        connection=m.DemoHTTPSConnection(host,port=port,timeout=1.5)
        connection.resolver=Mock(resolve=Mock(return_value=tuple(
            (row[0],row[1],row[2],row[4]) for row in records())))
        return connection

    def test_non_demo_host_and_port_cannot_open_socket(self):
        for host,port in [('fapi.binance.com',443),(m.HOST,80)]:
            connection=self.connection(host,port)
            with patch.object(m.socket,'socket') as create:
                with self.assertRaises(NewConnectionError):connection._new_conn()
                create.assert_not_called();connection.resolver.resolve.assert_not_called()

    def test_socket_uses_resolved_address_and_preserves_hostname(self):
        connection=self.connection();connection.source_address=('0.0.0.0',0)
        sock=Mock()
        with patch.object(m.socket,'socket',return_value=sock):
            self.assertIs(sock,connection._new_conn())
        sock.connect.assert_called_once_with(('192.0.2.1',443))
        sock.bind.assert_called_once_with(('0.0.0.0',0));sock.setsockopt.assert_called()
        self.assertEqual(m.HOST,connection.host);self.assertEqual(m.HOST,connection._dns_host)
        self.assertGreater(connection.timeout,0);self.assertLessEqual(connection.timeout,1.5)
        self.assertIsNone(connection.assert_hostname)

    def test_unreachable_first_ip_can_fall_back_before_http_is_sent(self):
        connection=self.connection();bad,good=Mock(),Mock();bad.connect.side_effect=OSError('PRIVATE')
        with patch.object(m.socket,'socket',side_effect=[bad,good]):
            self.assertIs(good,connection._new_conn())
        bad.close.assert_called_once();good.close.assert_not_called()
        good.connect.assert_called_once_with(('192.0.2.2',443))

    def test_connect_budget_exhaustion_closes_socket_and_does_not_try_next_ip(self):
        connection=self.connection();sock=Mock()
        with patch.object(m.time,'monotonic',side_effect=[1.,1.1,3.,3.]),\
                patch.object(m.socket,'socket',return_value=sock) as create:
            with self.assertRaises(ConnectTimeoutError):connection._new_conn()
        sock.close.assert_called_once();self.assertEqual(1,create.call_count)

    def test_dns_timeout_raises_typed_connection_timeout_without_socket(self):
        connection=self.connection();connection.resolver.resolve.side_effect=socket.timeout('PRIVATE')
        with patch.object(m.socket,'socket') as create:
            with self.assertRaises(ConnectTimeoutError):connection._new_conn()
        create.assert_not_called()

    def test_tls_connect_implementation_is_not_overridden(self):
        self.assertIs(HTTPSConnection.connect,m.DemoHTTPSConnection.connect)
        self.assertNotIn('connect',m.DemoHTTPSConnection.__dict__)

    def test_real_transport_installs_adapter_and_keeps_total_read_deadline(self):
        session=Mock();session.request.return_value=Mock(ok=True,status_code=200,
                                                       json=Mock(return_value={}))
        with patch.object(transport.BinanceClient,'__init__'),patch('requests.Session',return_value=session):
            client=transport.DemoTransport(dict(environment='binance_futures_demo',base_url=transport.DEMO))
            with client.read_deadline(int(time.time()*1000)+14000):
                self.assertTrue(client.demo_get('/fapi/v1/exchangeInfo',signed=False)['ok'])
        prefix,adapter=session.mount.call_args.args
        self.addCleanup(adapter.close)
        self.assertEqual(transport.DEMO+'/',prefix);self.assertIsInstance(adapter,m.DemoDNSAdapter)
        timeout=session.request.call_args.kwargs['timeout']
        self.assertEqual(3.7,timeout.total);self.assertEqual(1.5,timeout.connect_timeout)
        self.assertFalse(session.trust_env)

    def test_no_process_global_socket_patch(self):
        dns,create=socket.getaddrinfo,socket.socket
        adapter=m.DemoDNSAdapter(m.DemoResolver());adapter.close()
        self.assertIs(dns,socket.getaddrinfo);self.assertIs(create,socket.socket)

    def test_read_metrics_publish_only_bounded_dns_counters(self):
        with patch.object(transport.BinanceClient,'__init__'):
            client=transport.DemoTransport(dict(environment='binance_futures_demo',base_url=transport.DEMO))
        self.assertEqual(0,client.read_metrics()['dns']['lookups'])
        self.assertFalse(client.read_metrics()['dns']['lookup_inflight'])


if __name__=='__main__':unittest.main()
