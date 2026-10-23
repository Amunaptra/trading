import unittest
from research_lab.cpc_successor_v1.public_5m_feed_v2 import bootstrap_receipts,closed_ws_receipt,public_stream_url


class PublicFeedTests(unittest.TestCase):
    def ws(self,**change):
        row={'e':'kline','E':300000,'s':'AAAUSDT','k':{'s':'AAAUSDT','i':'5m',
            'x':True,'t':0,'T':299999,'o':'100','h':'102','l':'99','c':'101'}}
        row['k'].update(change)
        return row

    def test_closed_event_keeps_actual_exchange_and_receipt_clocks(self):
        row=closed_ws_receipt(self.ws(),symbol='AAAUSDT',received_at_ms=300150)
        self.assertEqual(row['event_time_ms'],300000)
        self.assertEqual(row['received_at_ms'],300150)
        self.assertEqual(row['receipt_origin'],'LIVE_WS_CLOSED_EVENT')

    def test_current_market_route_and_combined_identity(self):
        self.assertEqual(public_stream_url('AAAUSDT'),
            'wss://fstream.binance.com/market/stream')
        row=closed_ws_receipt({'stream':'aaausdt@kline_5m','data':self.ws()},
            symbol='AAAUSDT',received_at_ms=300150)
        self.assertEqual(row['receipt_origin'],'LIVE_WS_CLOSED_EVENT')
        with self.assertRaisesRegex(ValueError,'combined_stream'):
            closed_ws_receipt({'stream':'bbbusdt@kline_5m','data':self.ws()},
                symbol='AAAUSDT',received_at_ms=300150)

    def test_open_event_is_never_confirmation(self):
        self.assertIsNone(closed_ws_receipt(self.ws(x=False),symbol='AAAUSDT',received_at_ms=200000))

    def test_wrong_interval_identity_bad_ohlc_future_clock_reject(self):
        for change in ({'i':'1h'},{'s':'BBBUSDT'},{'h':'90'},{'T':599999}):
            with self.assertRaises(ValueError):
                closed_ws_receipt(self.ws(**change),symbol='AAAUSDT',received_at_ms=300150)

    def test_rest_history_never_gets_an_invented_historical_receipt(self):
        raw=[[0,'100','102','99','101','10',299999],[300000,'100','102','99','101','10',599999]]
        rows=bootstrap_receipts(raw,symbol='AAAUSDT',requested_at_ms=300010,received_at_ms=300150)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['received_at_ms'],300150)
        self.assertEqual(rows[0]['event_time_ms'],300150)
        self.assertIn('NOT_HISTORICAL_RECEIPT',rows[0]['receipt_origin'])

    def test_rest_bounds_and_incorrect_timestamps_reject(self):
        for raw in ([[]], [[0,'100','102','99','101','10',299999]]*26):
            with self.assertRaises(ValueError):
                bootstrap_receipts(raw,symbol='AAAUSDT',requested_at_ms=300010,received_at_ms=300150)
