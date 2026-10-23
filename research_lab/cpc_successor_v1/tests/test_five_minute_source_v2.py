import unittest
from research_lab.cpc_successor_v1.five_minute_source_v2 import visible_public_bars


def receipt(i=0):
    return {'schema_version':'CPCSuccessorClosed5mReceiptV2','symbol':'AAAUSDT','timeframe':'5m',
            'market_environment':'binance_usdm_public','closed':True,
            'runtime_authority':'NONE','execution_authority':'NONE',
            'open_time':i*300000,'close_time':(i+1)*300000-1,
            'event_time_ms':(i+1)*300000,'received_at_ms':(i+1)*300000+100,
            'open':100,'high':102,'low':99,'close':101,'source_ref':f'receipt:{i}'}


class SourceTests(unittest.TestCase):
    def build(self,rows,now=600100,age=1000):
        return visible_public_bars(rows,symbol='AAAUSDT',as_of_ms=now,max_close_delay_ms=age)

    def test_visible_receipts_are_bounded_immutable_evidence(self):
        row=self.build([receipt(),receipt(1)])
        self.assertEqual(len(row['bars']),2)
        self.assertEqual(row['close_to_receipt_ms'],101)
        self.assertFalse(row['eligible_for_execution'])
        self.assertEqual(row,self.build([receipt(1),receipt()]))

    def test_future_receipt_does_not_confirm_the_latest_bar(self):
        rows=[receipt(),receipt(1)];rows[1]['received_at_ms']=600101
        with self.assertRaisesRegex(ValueError,'latest_closed_5m_not_received'):self.build(rows)

    def test_demo_or_unclosed_bar_is_not_silently_used_as_public(self):
        for key,value in [('market_environment','binance_futures_demo'),('closed',False),
                          ('execution_authority','V4'),('symbol','BBBUSDT')]:
            row=receipt(1);row[key]=value
            with self.assertRaisesRegex(ValueError,'source_identity'):self.build([receipt(),row])

    def test_duplicate_identical_uses_first_receipt_conflict_rejects(self):
        row=receipt(1);later=dict(row,received_at_ms=600099,source_ref='earlier-visible')
        result=self.build([receipt(),row,later])
        self.assertEqual(result['latest_received_at_ms'],600099)
        later['close']=100.5
        with self.assertRaisesRegex(ValueError,'conflicting'):self.build([receipt(),row,later])

    def test_delayed_entry_is_not_refreshed_by_a_late_read(self):
        with self.assertRaisesRegex(ValueError,'current_entry_close_age_exceeded'):
            self.build([receipt(),receipt(1)],now=602000,age=1000)

    def test_gap_clock_source_and_nonfinite_fail_closed(self):
        with self.assertRaisesRegex(ValueError,'gap'):self.build([receipt(),receipt(2)],now=900100)
        for change in ({'event_time_ms':599999},{'source_ref':''},{'high':float('inf')},{'low':None}):
            row=receipt(1);row.update(change)
            with self.assertRaises(ValueError):self.build([receipt(),row])
