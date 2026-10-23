from concurrent.futures import Future
import threading
import unittest
from tools.probe_successor_cohort_connection_reuse import guard_request, safe_window, round_reads, DEMO


class CohortConnectionReuseTests(unittest.TestCase):
    def test_no_mainnet_or_write_can_pass_wrapper(self):
        guard_request('GET',DEMO,'/fapi/v1/exchangeInfo')
        for args in [('POST',DEMO,'/fapi/v1/order'),('DELETE',DEMO,'/fapi/v1/order'),
                     ('GET','https://fapi.binance.com','/fapi/v1/exchangeInfo'),
                     ('GET',DEMO,'/unknown')]:
            with self.subTest(args=args),self.assertRaises(RuntimeError):guard_request(*args)

    def test_probe_excludes_close_window_and_late_start(self):
        for offset in (20000,239999):safe_window(30000000+offset)
        for offset in (0,19999,240000,299999):
            with self.subTest(offset=offset),self.assertRaises(ValueError):safe_window(30000000+offset)

    def test_same_gateway_reused_without_response_or_signed_param_logging(self):
        class Client:
            def _request(self,method,base,path,**kwargs):
                return dict(ok=True,data={'secret':'must not persist'},read_attempt_count=1)
            def read_metrics(self):return dict(requests=1)
        class Gateway:
            def __init__(self):self.client=Client();self.calls=0;self.lock=threading.Lock()
            def account(self,**kwargs):
                self.client._request('GET',DEMO,'/fapi/v2/account',params={'signature':'do-not-record'})
                return {}
            def start_shared_rules(self,**kwargs):
                future=Future();future.set_result(None);return future
            def prerequisites(self,symbol,**kwargs):
                with self.lock:self.calls+=1
                self.client._request('GET',DEMO,'/fapi/v1/commissionRate',params={'symbol':symbol})
        gateway=Gateway();events=[];original=gateway.client._request
        for label in ('cold','reused'):
            result=round_reads(gateway,('AAAUSDT','BBBUSDT'),label=label,events=events)
            self.assertEqual(result['validated_count'],2)
            self.assertEqual(gateway.client._request,original)
        self.assertEqual(gateway.calls,4)
        self.assertNotIn('must not persist',str(events));self.assertNotIn('signature',str(events))


if __name__=='__main__':unittest.main()
