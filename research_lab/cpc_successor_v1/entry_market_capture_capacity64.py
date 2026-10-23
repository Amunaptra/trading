"""Capacity64 persistent, bounded GET-only HTTP pool; no order capability.

Four admitted symbol pairs share eight transport threads. TLS connections are
reused, but market observations and per-symbol fees are never reused as quotes.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import threading
import time
from urllib.parse import urlsplit

from .entry_market_capture_v2 import (ReadOnlyMarketCapture, MarketReadFailure,
    build_demo_commission_reader, capture_public_depth)


class ReadOnlyMarketCapture64(ReadOnlyMarketCapture):
    def __init__(self, settings):
        super().__init__(settings)
        self.pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix='coverage64-get')
        self.local = threading.local()
        self.sessions = []
        self.sessions_lock = threading.Lock()

    def read(self, request, *, label):
        import requests
        url = urlsplit(request.full_url)
        if (request.get_method() != 'GET' or url.scheme != 'https'
                or (url.netloc, url.path) not in (
                    ('fapi.binance.com', '/fapi/v1/depth'),
                    ('demo-fapi.binance.com', '/fapi/v1/commissionRate'))):
            raise MarketReadFailure('capacity64_read_allowlist_violation')
        if not hasattr(self.local, 'session'):
            session = requests.Session()
            session.trust_env = False
            self.local.session = session
            with self.sessions_lock:
                self.sessions.append(session)
        started = time.monotonic()
        try:
            with self.local.session.get(request.full_url, headers=dict(request.header_items()),
                    timeout=(3, 4), stream=True, allow_redirects=False) as response:
                # Requests negotiates gzip; bounded raw reads must decode it.
                response.raw.decode_content = True
                weight = response.headers.get('X-MBX-USED-WEIGHT-1M')
                if response.status_code != 200:
                    raw = response.raw.read(4097)
                    detail = dict(source=label, http_status=response.status_code,
                        elapsed_ms=round((time.monotonic()-started)*1000), exchange_code=None)
                    try:
                        value = json.loads(raw) if len(raw) <= 4096 else {}
                        code = value.get('code') if isinstance(value, dict) else None
                        if type(code) is int and -100000 <= code <= -1:
                            detail['exchange_code'] = code
                    except (ValueError, TypeError):
                        pass
                    if isinstance(weight, str) and weight.isdigit() and len(weight) <= 9:
                        detail['host_weight_used'] = int(weight)
                    raise MarketReadFailure(label+'_http_'+str(response.status_code),
                        response.headers.get('Retry-After', '60') if response.status_code in (418,429) else 0,
                        details=[detail])
                raw = response.raw.read(1000001)
        except (requests.RequestException, OSError):
            raise MarketReadFailure(label+'_transport_unavailable') from None
        if len(raw) > 1000000:
            raise MarketReadFailure(label+'_response_bound')
        if not isinstance(weight, str) or not weight.isdigit() or len(weight) > 9:
            raise MarketReadFailure(label+'_weight_unknown', 60)
        try:
            payload = json.loads(raw)
        except (ValueError, TypeError):
            raise MarketReadFailure(label+'_payload_invalid') from None
        return payload, int(weight), time.time_ns()//1000000

    def __call__(self, symbol):
        counters = dict(public_depth_get_attempts=0, demo_commission_get_attempts=0)
        reader = build_demo_commission_reader(self.settings, counters, read=self.read)
        futures = (self.pool.submit(capture_public_depth, symbol, counters, self.read),
                   self.pool.submit(reader, symbol))
        values, errors = [], []
        for future in futures:
            try:
                values.append(future.result())
            except Exception as exc:
                errors.append(exc)
        if errors:
            failure = MarketReadFailure('__'.join(str(exc) if isinstance(exc, MarketReadFailure)
                else 'market_capture_'+type(exc).__name__ for exc in errors),
                max(getattr(exc, 'retry_after', 0) for exc in errors),
                details=[item for exc in errors for item in getattr(exc, 'details', ())])
            failure.request_counts = counters
            raise failure from None
        (quote, depth), commission = values
        return dict(quote=quote, depth=depth, commission=commission, request_counts=counters)

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)
        for session in self.sessions:
            session.close()
