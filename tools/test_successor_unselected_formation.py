import copy
import unittest
from tools.analyze_successor_unselected_formation import analyze
from tools.test_successor_event_range import stream


def fixture():
    rows=[dict(b,schema_version='CPCSuccessorClosed5mReceiptV2',symbol='TESTUSDT',
        received_at_ms=b['close_time']+100,event_time_ms=b['close_time']+1,
        source_ref='fixture',receipt_origin='LIVE_WS_CLOSED_EVENT',timeframe='5m',
        market_environment='binance_usdm_public',closed=True,runtime_authority='NONE',execution_authority='NONE',
        volume=100,volume_quality='OK',volume_observed_at_ms=b['close_time']+100) for b in stream()]
    return dict(histories={'TESTUSDT':rows},saved_at_ms=rows[-1]['received_at_ms'],retained_bars=len(rows))


class UnselectedAuditTests(unittest.TestCase):
    def test_no_selected_trades_required_and_future_separate(self):
        x=fixture();a=analyze(x)
        self.assertEqual(a['discovered_first_crosses'],1);self.assertEqual(a['unavailable'],[])
        x['histories']['TESTUSDT'][-1].update(high=999,close=900)
        b=analyze(x)
        self.assertEqual(a['events'][0]['features'],b['events'][0]['features'])
        self.assertNotEqual(a['events'][0]['followup'],b['events'][0]['followup'])
        self.assertFalse(a['economic_validation']);self.assertEqual(a['entry_decision_or_orders_produced'],0)

    def test_missing_volume_and_bootstrap_not_promoted(self):
        x=fixture();x['histories']['TESTUSDT'][2].pop('volume')
        x['histories']['TESTUSDT'][8]['receipt_origin']='REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT'
        a=analyze(x);self.assertEqual(a['unavailable'],[])
        self.assertFalse(a['events'][0]['contemporaneous_ws_event'])
        self.assertIsNone(a['events'][0]['features']['signal_volume_over_formation'])

    def test_late_inconsistent_or_gap_symbol_not_silently_evaluated(self):
        for mode in ('late','wrong_symbol','gap'):
            x=fixture();r=x['histories']['TESTUSDT']
            if mode=='late':r[0]['received_at_ms']+=20000
            elif mode=='wrong_symbol':r[0]['symbol']='OTHERUSDT'
            else:r.pop(3)
            a=analyze(x)
            self.assertEqual(len(a['unavailable']),1)
            self.assertEqual(a['discovered_first_crosses'],0)

if __name__=='__main__':unittest.main()
