import copy
import unittest

from research_lab.cpc_successor_v1 import public_5m_feed_v2 as legacy
from research_lab.cpc_successor_v1 import public_5m_flow_adapter_v1 as candidate
from research_lab.cpc_successor_v1.aggressor_flow_v1 import flow_evidence, normalize_flow
from research_lab.cpc_successor_v1.five_minute_source_v2 import visible_public_bars
from research_lab.cpc_successor_v1.tests import test_public_5m_feed_v2 as fixtures


class FlowTests(unittest.TestCase):
    def payload(self, **change):
        return fixtures.PublicFeedTests().ws(v='10', q='1010', V='6', Q='606', n=10, **change)

    def row(self, payload=None, received=300150):
        return candidate.closed_ws_receipt(payload or self.payload(), symbol='AAAUSDT', received_at_ms=received)

    def evidence(self, rows, at=300150):
        return flow_evidence(rows, symbol='AAAUSDT', as_of_ms=at, max_close_delay_ms=1000)

    def test_ws_legacy_projection_exact_and_no_price_evidence_drift(self):
        payload=self.payload();row=self.row(payload)
        self.assertEqual({k:v for k,v in row.items() if k!='aggressor_flow'},
            legacy.closed_ws_receipt(payload,symbol='AAAUSDT',received_at_ms=300150))
        flow=row['aggressor_flow'];self.assertEqual('OK',flow['quality'])
        self.assertEqual('404',flow['values']['taker_sell_quote'])
        self.assertEqual('202',flow['values']['signed_quote_delta'])
        old=visible_public_bars([row],symbol='AAAUSDT',as_of_ms=300150,max_close_delay_ms=1000)
        self.assertEqual(old['source_evidence_id'],self.evidence([row])['price_evidence_id'])

    def test_rest_full_fields_and_actual_receipt_not_retroactive(self):
        payload=[[0,'100','102','99','101','10',299999,'1010',10,'6','606','0']]
        row=candidate.bootstrap_receipts(payload,symbol='AAAUSDT',requested_at_ms=300010,received_at_ms=300150)[0]
        self.assertEqual('606',row['aggressor_flow']['values']['taker_buy_quote'])
        self.assertEqual(300150,row['aggressor_flow']['observed_at_ms'])
        self.assertIn('NOT_HISTORICAL',row['receipt_origin'])

    def test_missing_old_payload_not_zero_or_rejected_price(self):
        row=self.row(fixtures.PublicFeedTests().ws(v='10'))
        self.assertEqual('MISSING',row['aggressor_flow']['quality'])
        self.assertIsNone(self.evidence([row])['bars'][0]['values'])
        payload=[[0,'100','102','99','101','10',299999]]
        row=candidate.bootstrap_receipts(payload,symbol='AAAUSDT',requested_at_ms=300010,received_at_ms=300150)[0]
        self.assertEqual('MISSING',row['aggressor_flow']['quality'])

    def test_zero_trades_distinct_from_missing(self):
        row=self.row(fixtures.PublicFeedTests().ws(v='0',q='0',V='0',Q='0',n=0))
        self.assertEqual('NO_RECORDED_TRADES',row['aggressor_flow']['quality'])
        self.assertEqual('0',row['aggressor_flow']['values']['signed_quote_delta'])

    def test_invalid_flow_does_not_reject_price(self):
        for change in ({'V':'11'},{'Q':'NaN'},{'n':True},{'q':'0'},{'v':'1e1000'}, {'Q':'x'*1000}):
            payload=self.payload();payload['k'].update(change)
            row=self.row(payload)
            self.assertEqual('INVALID',row['aggressor_flow']['quality'])
            self.evidence([row])
            self.assertEqual('101',row['close'])

    def test_later_complete_observation_never_backdated(self):
        earlier=self.row(fixtures.PublicFeedTests().ws(v='10'),received=300100)
        later=self.row(received=300200)
        self.assertEqual('MISSING',self.evidence([earlier,later])['bars'][0]['quality'])
        known=self.evidence([earlier,later],at=300250)['bars'][0]
        self.assertEqual('OK',known['quality']);self.assertEqual(300200,known['observed_at_ms'])

    def test_conflicting_flow_only_after_second_visible_receipt(self):
        first=self.row(received=300100);payload=self.payload();payload['k'].update(V='7',Q='707')
        second=self.row(payload,received=300200)
        self.assertEqual('OK',self.evidence([first,second])['bars'][0]['quality'])
        conflict=self.evidence([first,second],at=300250)['bars'][0]
        self.assertEqual('CONFLICT',conflict['quality']);self.assertEqual(300200,conflict['observed_at_ms'])

    def test_equivalent_decimal_representations_not_conflict(self):
        first=self.row(received=300100);payload=self.payload();payload['k'].update(V='6.0',Q='606.00')
        second=self.row(payload,received=300200)
        self.assertEqual('OK',self.evidence([first,second],at=300250)['bars'][0]['quality'])

    def test_clock_authority_and_tampered_derived_values_rejected(self):
        original=self.row()
        for key,value in (('observed_at_ms',299999),('runtime_authority','DEMO'),('values',{})):
            row=copy.deepcopy(original);row['aggressor_flow'][key]=value
            with self.assertRaises(ValueError):self.evidence([row])

    def test_open_event_and_combined_stream_identity_unchanged(self):
        payload=self.payload();payload['k']['x']=False
        self.assertIsNone(candidate.closed_ws_receipt(payload,symbol='AAAUSDT',received_at_ms=300150))
        combined={'stream':'aaausdt@kline_5m','data':self.payload()}
        self.assertEqual('OK',self.row(combined)['aggressor_flow']['quality'])
        combined['stream']='bbbusdt@kline_5m'
        with self.assertRaises(ValueError):self.row(combined)

    def test_current_hot_cache_drops_sidecar_not_live_integration(self):
        from research_lab.cpc_successor_v1.entry_admission_v2 import _bounded_row
        row=self.row()
        self.assertIn('aggressor_flow',row)
        self.assertNotIn('aggressor_flow',_bounded_row(row))


if __name__=='__main__':unittest.main()
