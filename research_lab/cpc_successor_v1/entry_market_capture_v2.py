"""Bounded Public depth + exact-Demo commission reads, no order capability."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import hmac
import json
import math
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request

from research_lab.alpha_program_v1.cpc_v4_gateway import build_cpc_v4_gateway, require_demo_base_url
from .public_5m_feed_v2 import _identity

class MarketReadFailure(ValueError):
    def __init__(self, code, retry_after=0, *, details=()):
        super().__init__(code)
        self.details=list(details)[:2]
        try:delay=float(retry_after)
        except (ValueError,TypeError):delay=60
        self.retry_after=max(0,min(86400,delay)) if math.isfinite(delay) else 60

def _read(request, *, label):
    started=time.monotonic()
    try:
        with urllib.request.urlopen(request,timeout=4) as response:
            raw=response.read(1000001)
            weight=response.headers.get('X-MBX-USED-WEIGHT-1M')
    except urllib.error.HTTPError as exc:
        # Never retain the signed URL, arbitrary message, headers or raw body.
        detail=dict(source=label,http_status=exc.code,
            elapsed_ms=round((time.monotonic()-started)*1000),exchange_code=None)
        try:
            raw=exc.read(4097)
            detail['error_body_state']='OVERSIZED' if len(raw)>4096 else 'INVALID'
            if len(raw)<=4096:
                payload=json.loads(raw)
                code=payload.get('code') if isinstance(payload,dict) else None
                if type(code) is int and -100000<=code<=-1:
                    detail.update(exchange_code=code,error_body_state='NUMERIC_CODE_ONLY')
        except (OSError,ValueError,TypeError,AttributeError):
            detail['error_body_state']='UNREADABLE_OR_INVALID'
        finally:
            exc.close()
        weight=exc.headers.get('X-MBX-USED-WEIGHT-1M')
        if isinstance(weight,str) and weight.isdigit() and len(weight)<=9:
            detail['host_weight_used']=int(weight)
        raise MarketReadFailure(label+'_http_'+str(exc.code),
            exc.headers.get('Retry-After','60') if exc.code in (418,429) else 0,
            details=[detail]) from None
    except (OSError,urllib.error.URLError):
        raise MarketReadFailure(label+'_transport_unavailable') from None
    if len(raw)>1000000:raise MarketReadFailure(label+'_response_bound')
    if weight is None or not weight.isdigit():raise MarketReadFailure(label+'_weight_unknown',60)
    try:payload=json.loads(raw)
    except (ValueError,TypeError):raise MarketReadFailure(label+'_payload_invalid') from None
    return payload,int(weight),time.time_ns()//1000000

def build_demo_commission_reader(settings, request_counter, read=None):
    # Validate host BEFORE loading credentials. Existing V4 loader/signing format
    # is reused, but the transport accepts only this exact signed GET endpoint.
    require_demo_base_url(settings.get('base_url'))
    from execution_layer_v4.src.binance_client import BinanceClient
    class CommissionOnlyClient(BinanceClient):
        def _request(self, method, base, path, params=None, signed=False):
            if (method!='GET' or base!='https://demo-fapi.binance.com'
                or path!='/fapi/v1/commissionRate' or signed is not True
                or set(params or {})!={'symbol'}):
                raise MarketReadFailure('commission_read_allowlist_violation')
            symbol=params['symbol'];_identity(symbol)
            if not self.has_credentials():raise MarketReadFailure('demo_commission_credentials_unavailable')
            request_counter['demo_commission_get_attempts']+=1
            # Use the same configured signing window as the existing Demo
            # client. This is NOT the signal TTL or permission to reuse a quote.
            request_counter['demo_commission_recv_window_ms']=self.recv_window
            query=urllib.parse.urlencode({'symbol':symbol,'recvWindow':self.recv_window,
                'timestamp':time.time_ns()//1000000})
            signature=hmac.new(str(self.api_secret).encode(),query.encode(),hashlib.sha256).hexdigest()
            req=urllib.request.Request(base+path+'?'+query+'&signature='+signature,
                headers={'X-MBX-APIKEY':str(self.api_key),'User-Agent':'entry-v2-commission-readonly'},method='GET')
            try:payload,weight,received=(read or _read)(req,label='demo_commission')
            except MarketReadFailure as exc:
                for detail in exc.details:
                    if 'host_weight_used' in detail:request_counter['demo_host_weight_used']=detail['host_weight_used']
                raise
            if not isinstance(payload,dict) or payload.get('symbol')!=symbol:
                raise MarketReadFailure('demo_commission_symbol_invalid')
            request_counter['demo_host_weight_used']=weight
            request_counter['demo_received_at_ms']=received
            return {'ok':True,'http_status':200,'data':payload}
    client=CommissionOnlyClient(dict(settings,private_get_retry={'attempts':1},private_read_retry={'attempts':1}))
    gateway=build_cpc_v4_gateway(settings,client=client)
    return gateway.capture_execution_commission

def capture_public_depth(symbol, counters, read=None):
    read = read or _read
    _identity(symbol);requested=time.time_ns()//1000000
    counters['public_depth_get_attempts']+=1
    query=urllib.parse.urlencode({'symbol':symbol,'limit':20})
    try:
        payload,weight,received=read(urllib.request.Request('https://fapi.binance.com/fapi/v1/depth?'+query,
            headers={'User-Agent':'entry-v2-public-readonly'},method='GET'),label='public_depth')
    except MarketReadFailure as exc:
        for detail in exc.details:
            if 'host_weight_used' in detail:counters['public_host_weight_used']=detail['host_weight_used']
        raise
    if (not isinstance(payload,dict) or any(not isinstance(payload.get(k),list)
        or not 1<=len(payload[k])<=20 for k in ('bids','asks'))):
        raise MarketReadFailure('public_depth_rows_invalid')
    counters['public_host_weight_used']=weight
    reference=f'entry-v2-public-depth:{symbol}:{requested}:{received}'
    shared=dict(symbol=symbol,market_environment='binance_usdm_public',observed_at_ms=received,source_ref=reference)
    return (dict(shared,best_bid=payload['bids'][0][0],best_ask=payload['asks'][0][0]),
        dict(shared,bids=payload['bids'],asks=payload['asks'],exchange_last_update_id=payload.get('lastUpdateId')))

class ReadOnlyMarketCapture:
    def __init__(self, settings):
        require_demo_base_url(settings.get('base_url'))
        self.settings=settings
    @classmethod
    def from_root(cls,root):
        return cls(json.loads((Path(root)/'execution_layer_v4/config/settings.json').read_text()))
    def __call__(self,symbol):
        counters={'public_depth_get_attempts':0,'demo_commission_get_attempts':0}
        fee_reader=build_demo_commission_reader(self.settings,counters)
        with ThreadPoolExecutor(max_workers=2,thread_name_prefix='entry-readonly-pair') as pool:
            book=pool.submit(capture_public_depth,symbol,counters)
            fee=pool.submit(fee_reader,symbol)
            values=[];errors=[]
            for future in (book,fee):
                try:values.append(future.result())
                except Exception as exc:errors.append(exc)
        if errors:
            # Await BOTH results: do not lose the second host's longer Retry-After.
            codes=[str(exc) if isinstance(exc,MarketReadFailure) else 'market_capture_'+type(exc).__name__ for exc in errors]
            failure=MarketReadFailure('__'.join(codes),max(getattr(exc,'retry_after',0) for exc in errors),
                details=[detail for exc in errors for detail in getattr(exc,'details',())])
            failure.request_counts=counters;raise failure from None
        (quote,depth),commission=values
        return dict(quote=quote,depth=depth,commission=commission,request_counts=counters)
