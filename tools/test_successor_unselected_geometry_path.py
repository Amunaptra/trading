from copy import deepcopy
import unittest
from tools.analyze_successor_unselected_geometry_path import measure,FIVE


class GeometryPathTests(unittest.TestCase):
    def fixture(self,side='long'):
        at=3*FIVE-1
        recent=[dict(close_time=t,open=100,high=101,low=99,close=100) for t in (at-2*FIVE,at-FIVE,at)]
        event=dict(event_id='e',entry_sha256='h',entry=dict(symbol='X',features=None,
            signal_receipt=dict(close_time=at,received_at_ms=at+10,close=100),
            entry_owner=dict(state=dict(active=dict(side=side,first_cross=at),recent=recent))))
        history=[dict(symbol='X',timeframe='5m',market_environment='binance_usdm_public',closed=True,
            open_time=at+(i-1)*FIVE+1,close_time=at+i*FIVE,open=100,high=100.5,low=99.5,close=100)
            for i in range(1,5)]
        return event,history

    def test_target_first_both_sides(self):
        for side in ('long','short'):
            event,history=self.fixture(side)
            history[1]['high' if side=='long' else 'low']=102 if side=='long' else 98
            self.assertEqual(measure(event,history,15)['state'],'TARGET_FIRST')

    def test_first_forward_touch_not_authenticated_entry(self):
        event,history=self.fixture();history[0]['high']=102
        self.assertEqual(measure(event,history,15)['state'],'PRE_VISIBLE_BAR_AMBIGUOUS')

    def test_same_bar_dual_touch_unknown(self):
        event,history=self.fixture();history[1].update(high=102,low=99)
        self.assertEqual(measure(event,history,15)['state'],'SAME_BAR_BOTH_AMBIGUOUS')

    def test_missing_future_not_no_touch(self):
        event,history=self.fixture();history.pop(1)
        self.assertEqual(measure(event,history,15)['state'],'RIGHT_CENSORED')

    def test_fourth_bar_cannot_change_fifteen_minutes(self):
        event,history=self.fixture();before=deepcopy(event);result=measure(event,history,15)
        history[3]['high']=1000
        self.assertEqual(measure(event,history,15),result);self.assertEqual(event,before)

    def test_sealed_geometry_and_market_rejected(self):
        event,history=self.fixture();event['entry']['signal_receipt']['close']=103
        with self.assertRaises(ValueError):measure(event,history,15)
        event,history=self.fixture();history[0]['market_environment']='binance_futures_demo'
        with self.assertRaises(ValueError):measure(event,history,15)


if __name__=='__main__':unittest.main()
