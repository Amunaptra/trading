"""Real Demo protection E2E with LOCAL read fault + fresh REST recovery.

Patch is confined to this synthetic test process. All exchange writes are real,
single-attempt, <=100 USDT; natural entry stays paused until verified cleanup.
"""
import threading
from unittest.mock import patch
import requests
from tools import test_successor_br_protection_demo as probe

probe.REPORT=probe.ROOT/'research_lab/reports/successor_read_recovery_controlled_demo_20261005.json'
RealConsumer=probe.Consumer

class RecoveryTestConsumer(RealConsumer):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        actual_market=self.gateway.market
        def bootstrap_market(symbol,**options):
            # The older probe acquired its bootstrap price without a read
            # window. Use the NEW recovery path there too, before any plan;
            # the probe still creates only a REAL close+15s original deadline.
            if options.get('deadline_ms') is None:
                options['deadline_ms']=probe.milliseconds()+5000
            return actual_market(symbol,**options)
        self.gateway.market=bootstrap_market

    def prepare_and_dispatch(self,*args,**kwargs):
        gateway=self.gateway
        real_request=requests.sessions.Session.request
        real_quote=gateway.quotes.get
        real_market=gateway.market
        proof=dict(local_read_timeout_injected=0,local_missing_ws_injected=0,quotes=[])
        mutex=threading.Lock()
        def request(session,method,url,*a,**kw):
            with mutex:
                fail=(method=='GET' and url.endswith('/fapi/v2/account')
                    and getattr(gateway.client._local,'read_deadline_ms',None) is not None
                    and proof['local_read_timeout_injected']==0)
                if fail:proof['local_read_timeout_injected']=1
            if fail:raise requests.ReadTimeout('LOCAL_SAFE_READ_FAULT')
            return real_request(session,method,url,*a,**kw)
        def quote(*a,**kw):
            if proof['local_missing_ws_injected']==0:
                proof['local_missing_ws_injected']=1
                raise ValueError('demo_stream_fresh_post_plan_quote_unavailable')
            return real_quote(*a,**kw)
        def market(*a,**kw):
            result=real_market(*a,**kw);proof['quotes'].append(dict(result));return result
        with patch.object(requests.sessions.Session,'request',new=request),patch.object(gateway.quotes,'get',new=quote),patch.object(gateway,'market',new=market):
            result=super().prepare_and_dispatch(*args,**kwargs)
        proof['read_metrics']=gateway.client.read_metrics()
        proof['preparation_trace']=self.last_trace
        result['read_recovery_proof']=proof
        # Do not interrupt probe's cleanup if assertions fail. Its protected
        # exit/flat proof is the priority; the verifier checks faults afterwards.
        return result

probe.Consumer=RecoveryTestConsumer
if __name__=='__main__':probe.main()
