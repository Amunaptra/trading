"""Signing freshness follows existing Demo configuration, not order TTL."""
import hashlib
import hmac
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit
from research_lab.cpc_successor_v1 import entry_market_capture_v2 as transport
from execution_layer_v4.src.binance_client import BinanceClient


class ReceiveWindowTests(unittest.TestCase):
    def reader(self,settings,elapsed):
        counts={'demo_commission_get_attempts':0};calls=[]
        def read(request,*,label):
            calls.append(request);query=urlsplit(request.full_url).query
            params=parse_qs(query);unsigned=query.rsplit('&signature=',1)[0]
            self.assertEqual(params['signature'][0],hmac.new(b'fixture-secret',unsigned.encode(),hashlib.sha256).hexdigest())
            self.assertEqual(request.get_method(),'GET')
            self.assertEqual(urlsplit(request.full_url).path,'/fapi/v1/commissionRate')
            if elapsed>int(params['recvWindow'][0]):
                raise transport.MarketReadFailure('demo_commission_http_400',details=[{'exchange_code':-1021}])
            return dict(symbol='AAAUSDT',takerCommissionRate='0.0005'),10,int(params['timestamp'][0])+elapsed
        with patch.object(BinanceClient,'_load_env'):
            reader=transport.build_demo_commission_reader(dict(base_url='https://demo-fapi.binance.com',**settings),counts,read=read)
        reader.__self__.client.api_key='fixture-key';reader.__self__.client.api_secret='fixture-secret'
        return reader,counts,calls

    def test_existing_60000_window_survives_observed_6000ms_delay(self):
        reader,counts,calls=self.reader({'recv_window':60000},6000)
        result=reader('AAAUSDT')
        self.assertEqual(result['taker_rate'],'0.0005')
        self.assertEqual(counts['demo_commission_get_attempts'],1)
        self.assertEqual(parse_qs(urlsplit(calls[0].full_url).query)['recvWindow'],['60000'])

    def test_configured_nondefault_window_is_not_replaced_with_global_maximum(self):
        reader,counts,calls=self.reader({'recv_window':10000},6000);reader('AAAUSDT')
        self.assertEqual(parse_qs(urlsplit(calls[0].full_url).query)['recvWindow'],['10000'])

    def test_absent_setting_keeps_legacy_default_and_no_retry(self):
        reader,counts,calls=self.reader({},6000)
        with self.assertRaises(transport.MarketReadFailure):reader('AAAUSDT')
        self.assertEqual(counts['demo_commission_get_attempts'],1);self.assertEqual(len(calls),1)
        self.assertEqual(parse_qs(urlsplit(calls[0].full_url).query)['recvWindow'],['5000'])

    def test_request_timestamp_is_not_future_shifted(self):
        reader,counts,calls=self.reader({'recv_window':60000},6000)
        with patch.object(transport.time,'time_ns',return_value=1791900000000000000):reader('AAAUSDT')
        self.assertEqual(parse_qs(urlsplit(calls[0].full_url).query)['timestamp'],['1791900000000'])
