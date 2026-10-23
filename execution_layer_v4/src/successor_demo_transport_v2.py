"""Demo-only pooled V4 transport. No retry of exchange writes.

Sessions are thread-local, TLS validation stays enabled, signed requests are
never logged. Existing V4 credentials and safe write-event logger are reused.
"""
import hashlib
import hmac
import threading
import time
import urllib.parse
from contextlib import contextmanager

from .binance_client import BinanceClient

DEMO = 'https://demo-fapi.binance.com'
GET_PATHS = frozenset(('/fapi/v2/account','/fapi/v3/positionRisk','/fapi/v2/positionRisk',
    '/fapi/v1/openOrders','/fapi/v1/openAlgoOrders','/fapi/v1/order','/fapi/v1/algoOrder',
    '/fapi/v1/leverageBracket','/fapi/v1/commissionRate','/fapi/v1/symbolConfig',
    '/fapi/v1/positionSide/dual','/fapi/v1/exchangeInfo','/fapi/v1/ticker/bookTicker',
    '/fapi/v1/userTrades'))
POST_PATHS = frozenset(('/fapi/v1/order','/fapi/v1/algoOrder','/fapi/v1/leverage','/fapi/v1/marginType'))


class DemoTransport(BinanceClient):
    def __init__(self, settings):
        if settings.get('environment') != 'binance_futures_demo' or settings.get('base_url') != DEMO:
            raise ValueError('successor_transport_demo_only')
        idle=settings.get('successor_http_session_max_idle_seconds',60)
        if type(idle) is not int or not 5<=idle<=300:
            raise ValueError('http_session_idle_seconds_integer_5_to_300_required')
        super().__init__(dict(settings, private_get_retry={'attempts':1}))
        self.session_max_idle_seconds=idle
        self._local = threading.local()
        self._metrics_lock = threading.Lock()
        self._read_metrics = {'requests':0,'retries':0,'deadline_exhausted':0}
        from .successor_demo_dns_v2 import DemoResolver
        self._dns_resolver = DemoResolver()

    def read_metrics(self):
        with self._metrics_lock:result=dict(self._read_metrics)
        if hasattr(self,'_dns_resolver'):result['dns']=self._dns_resolver.metrics()
        return result

    def _metric(self, key):
        with self._metrics_lock:self._read_metrics[key]+=1

    @contextmanager
    def read_deadline(self, deadline_ms):
        if type(deadline_ms) is not int:raise ValueError('read_deadline_integer_required')
        previous=getattr(self._local,'read_deadline_ms',None)
        self._local.read_deadline_ms=deadline_ms
        try:yield
        finally:self._local.read_deadline_ms=previous

    def _request(self, method, base, path, params=None, signed=False):
        method = method.upper()
        if (base != DEMO or (method=='GET' and path not in GET_PATHS)
                or (method=='POST' and path not in POST_PATHS)
                or (method=='DELETE' and path not in ('/fapi/v1/order','/fapi/v1/algoOrder'))
                or method not in ('GET','POST','DELETE')
                or (path not in ('/fapi/v1/exchangeInfo','/fapi/v1/ticker/bookTicker') and not signed)):
            raise RuntimeError('successor_transport_allowlist_rejected')
        import requests
        from urllib3.util import Timeout
        deadline=getattr(self._local,'read_deadline_ms',None)
        if deadline is not None and method!='GET':
            raise RuntimeError('read_window_cannot_write')
        # Only explicitly scoped preparation GETs can retry. Entry, settings,
        # protection, exit and cancel writes retain EXACTLY ONE network attempt.
        for attempt in range(2 if deadline is not None else 1):
            timeout=(3,7)
            if deadline is not None:
                remaining=(deadline-int(time.time()*1000))/1000
                if remaining<=.05:
                    self._metric('deadline_exhausted')
                    return dict(ok=False,error={'code':'READ_DEADLINE_EXHAUSTED'})
                # Normal Demo metadata reads measured 1.5–3 seconds. Do not
                # misclassify them by using a sub-second-ish read timeout.
                total=min(3.7,remaining)
                timeout=Timeout(total=total,connect=min(1.5,total),read=min(3.,total))
                self._metric('requests')
                if attempt:self._metric('retries')
            # A pooled socket left idle across signal windows can consume the
            # read budget before reconnecting. Retire it BEFORE sending anything;
            # this is connection lifecycle, never a retry of an exchange write.
            now_idle=time.monotonic()
            session=getattr(self._local,'session',None)
            last_used=getattr(self._local,'session_last_used_at',None)
            if session is not None and (last_used is None or now_idle-last_used<0
                    or now_idle-last_used>=getattr(self,'session_max_idle_seconds',60)):
                session.close()
                del self._local.session
            if not hasattr(self._local,'session'):
                self._local.session=requests.Session()
                self._local.session.trust_env=False
                if hasattr(self,'_dns_resolver'):
                    from .successor_demo_dns_v2 import DemoDNSAdapter
                    self._local.session.mount(DEMO+'/',DemoDNSAdapter(self._dns_resolver))
            values={k:v for k,v in (params or {}).items() if v is not None}
            headers={'User-Agent':'v4-successor-demo/2'}
            if signed:
                if not self.has_credentials():return dict(ok=False,error={'code':'MISSING_CREDENTIALS'})
                # Re-sign the read with its actual attempt timestamp.
                values.update(timestamp=int(time.time()*1000),recvWindow=self.recv_window)
                query=urllib.parse.urlencode(values,doseq=True)
                signature=hmac.new(str(self.api_secret).encode(),query.encode(),hashlib.sha256).hexdigest()
                query+='&signature='+signature
                headers['X-MBX-APIKEY']=str(self.api_key)
            else:query=urllib.parse.urlencode(values,doseq=True)
            transient=False
            request_started_at_ms=int(time.time()*1000)
            try:
                response=self._local.session.request(method,base+path,params=query,headers=headers,timeout=timeout)
                try:payload=response.json()
                except ValueError:payload={'code':'NON_JSON_RESPONSE'}
                result=dict(ok=response.ok,http_status=response.status_code,
                    **({'data':payload} if response.ok else {'error':payload}))
                transient=response.status_code in (502,503,504)
            except requests.RequestException as exc:
                result=dict(ok=False,http_status=None,error={'code':type(exc).__name__})
                transient=isinstance(exc,(requests.Timeout,requests.ConnectionError))
            finally:
                self._local.session_last_used_at=time.monotonic()
            if deadline is not None:
                result.update(read_started_at_ms=request_started_at_ms,read_attempt_count=attempt+1)
            if not (deadline is not None and attempt==0 and transient
                    and deadline-int(time.time()*1000)>=700):return result
            # A timed-out idle TLS session must not be reused for the retry.
            self._local.session.close()
            del self._local.session
        return result

    def demo_get(self, path, params=None, *, signed=True):
        return self._request('GET',DEMO,path,params=params,signed=signed)

    def submit_algo_order(self, params):
        return super().submit_algo_order(dict(params,algoType='CONDITIONAL'))
