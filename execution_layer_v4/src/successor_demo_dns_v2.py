"""Demo-only bounded, single-flight DNS; never patch process-global sockets.

Only addresses freshly returned by the operating system resolver are used.
TLS/HTTP still see the original hostname. A stuck resolver leaves at most one
daemon worker per transport, not one blocked worker per candidate or retry.
"""
import ipaddress
import socket
import threading
import time

from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPSConnection
from urllib3.connectionpool import HTTPSConnectionPool
from urllib3.exceptions import ConnectTimeoutError, NewConnectionError

HOST = 'demo-fapi.binance.com'


class DemoResolver:
    def __init__(self, ttl_seconds=30):
        if type(ttl_seconds) is not int or not 5 <= ttl_seconds <= 60:
            raise ValueError('demo_dns_ttl_integer_5_to_60_required')
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._addresses = ()
        self._expires = 0.
        self._pending = None
        self._rotation = 0
        self._metrics = dict(lookups=0, cache_hits=0, wait_timeouts=0,
                             lookup_failures=0, last_lookup_ms=0)

    def metrics(self):
        with self._lock:
            return dict(self._metrics, lookup_inflight=self._pending is not None)

    def _lookup(self, ticket):
        started = time.monotonic()
        try:
            records = socket.getaddrinfo(HOST, 443, socket.AF_UNSPEC, socket.SOCK_STREAM)
            addresses = []
            for family, socktype, proto, _, sockaddr in records:
                if family not in (socket.AF_INET, socket.AF_INET6) or socktype != socket.SOCK_STREAM:
                    continue
                ipaddress.ip_address(sockaddr[0])
                if sockaddr[1] != 443:
                    raise ValueError('invalid_demo_dns_port')
                item = (family, socktype, proto, sockaddr)
                if item not in addresses:
                    addresses.append(item)
                if len(addresses) >= 16:
                    break
            if not addresses:
                raise ValueError('empty_demo_dns_answer')
            with self._lock:
                self._addresses = tuple(addresses)
                self._expires = time.monotonic() + self.ttl_seconds
                ticket['ok'] = True
        except Exception:
            # Never retain raw resolver exception text or fall back to stale IPs.
            with self._lock:
                self._metrics['lookup_failures'] += 1
                ticket['ok'] = False
        finally:
            with self._lock:
                self._metrics['last_lookup_ms'] = round((time.monotonic()-started)*1000)
                self._pending = None
                ticket['event'].set()

    def resolve(self, timeout):
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise socket.timeout('demo_dns_budget_exhausted')
        deadline = time.monotonic() + timeout
        with self._lock:
            if self._addresses and time.monotonic() < self._expires:
                self._metrics['cache_hits'] += 1
                return self._rotated()
            ticket = self._pending
            if ticket is None:
                ticket = dict(event=threading.Event(), ok=False)
                self._pending = ticket
                self._metrics['lookups'] += 1
                try:
                    threading.Thread(target=self._lookup, args=(ticket,),
                        name='successor-demo-dns', daemon=True).start()
                except Exception:
                    self._pending = None
                    raise
        if not ticket['event'].wait(max(0., deadline-time.monotonic())):
            with self._lock:
                self._metrics['wait_timeouts'] += 1
            raise socket.timeout('demo_dns_budget_exhausted')
        with self._lock:
            if not ticket['ok'] or not self._addresses or time.monotonic() >= self._expires:
                raise OSError('demo_dns_resolution_unavailable')
            return self._rotated()

    def _rotated(self):
        # Called with _lock held. Distribute simultaneous cold TCP connections.
        offset = self._rotation % len(self._addresses)
        self._rotation += 1
        return self._addresses[offset:] + self._addresses[:offset]


class DemoHTTPSConnection(HTTPSConnection):
    resolver = None

    def _new_conn(self):
        if self.host != HOST or self.port != 443 or self.proxy is not None or self._tunnel_host:
            raise NewConnectionError(self, 'demo_dns_connection_target_rejected')
        budget = self.timeout
        if isinstance(budget, bool) or not isinstance(budget, (int, float)) or budget <= 0:
            raise ConnectTimeoutError(self, 'demo_connect_budget_required')
        deadline = time.monotonic() + budget
        try:
            addresses = self.resolver.resolve(budget)
            for family, socktype, proto, sockaddr in addresses:
                remaining = deadline-time.monotonic()
                if remaining <= 0:
                    raise socket.timeout('demo_connect_budget_exhausted')
                sock = socket.socket(family, socktype, proto)
                try:
                    for option in self.socket_options or ():
                        sock.setsockopt(*option)
                    sock.settimeout(remaining)
                    if self.source_address:
                        sock.bind(self.source_address)
                    sock.connect(sockaddr)
                    remaining = deadline-time.monotonic()
                    if remaining <= 0:
                        raise socket.timeout('demo_tls_budget_exhausted')
                    # TLS in inherited connect() gets only the remaining budget.
                    self.timeout = remaining
                    sock.settimeout(remaining)
                    return sock
                except OSError:
                    sock.close()
                    if time.monotonic() >= deadline:
                        raise
            raise OSError('demo_all_resolved_addresses_unavailable')
        except socket.timeout as exc:
            raise ConnectTimeoutError(self, 'demo_dns_tcp_budget_exhausted') from exc
        except OSError as exc:
            raise NewConnectionError(self, 'demo_dns_tcp_unavailable') from exc


class DemoDNSAdapter(HTTPAdapter):
    def __init__(self, resolver):
        self.resolver = resolver
        # No urllib3 request retry, especially not for POST/DELETE.
        super().__init__(max_retries=0)

    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        connection = type('ScopedDemoHTTPSConnection', (DemoHTTPSConnection,),
                          dict(resolver=self.resolver))
        pool = type('ScopedDemoHTTPSPool', (HTTPSConnectionPool,),
                    dict(ConnectionCls=connection))
        # Do not mutate urllib3's global pool-class registry.
        self.poolmanager.pool_classes_by_scheme = dict(self.poolmanager.pool_classes_by_scheme)
        self.poolmanager.pool_classes_by_scheme['https'] = pool
