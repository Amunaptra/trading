from copy import deepcopy
import unittest
from tools.analyze_successor_historical_directional_first_passage import (
    symmetric_paths, first_observations, FIVE)


def fixture(side='long'):
    bars=[dict(close_time=(i+1)*FIVE-1,open=100,high=100.5,low=99.5) for i in range(290)]
    return bars,dict(symbol='TEST',side=side,reference=100,stop=99 if side=='long' else 101,
                     signal_close_time=FIVE-1,decision_time=FIVE-1)


class HistoricalDirectionalTests(unittest.TestCase):
    def test_both_sides_correct_favorable_distance(self):
        for side in ('long','short'):
            bars,row=fixture(side)
            bars[1]['high' if side=='long' else 'low']=101.1 if side=='long' else 98.9
            result=symmetric_paths(bars,0,row)
            self.assertEqual(result['paths'],{'120':'TARGET_FIRST','1440':'TARGET_FIRST'})

    def test_gap_and_dual_not_fills(self):
        bars,row=fixture();bars[1].update(high=101.2,low=98.8)
        self.assertEqual(symmetric_paths(bars,0,row)['paths']['120'],'SAME_BAR_BOTH_AMBIGUOUS')
        bars[1]['open']=101.1
        self.assertEqual(symmetric_paths(bars,0,row)['paths']['120'],'OPEN_GAP_TOUCH_NOT_FILL')

    def test_censoring_and_no_touch_retained(self):
        bars,row=fixture()
        self.assertEqual(symmetric_paths(bars[:26],0,row)['paths'],{'120':'NO_TOUCH','1440':'RIGHT_CENSORED'})

    def test_gap_clock_rejected(self):
        bars,row=fixture();bars[1]['close_time']+=FIVE
        with self.assertRaisesRegex(ValueError,'path_gap'):symmetric_paths(bars,0,row)

    def test_future_does_not_change_120m_observation(self):
        bars,row=fixture();before=deepcopy((bars,row))
        first=symmetric_paths(bars,0,row)
        self.assertEqual((bars,row),before)
        bars[25]['high']=101.2
        later=symmetric_paths(bars,0,row)
        self.assertEqual(first['paths']['120'],later['paths']['120'])
        self.assertEqual(later['paths']['1440'],'TARGET_FIRST')

    def test_first_context_choice_not_outcome_selected(self):
        _,row=fixture();rows=[dict(row,signal_close_time=FIVE*3-1),row,
            dict(row,side='short',signal_close_time=FIVE*2-1)]
        selected=first_observations(rows)
        self.assertEqual(len(selected),2)
        self.assertEqual(selected[0]['signal_close_time'],FIVE-1)


if __name__=='__main__':unittest.main()
