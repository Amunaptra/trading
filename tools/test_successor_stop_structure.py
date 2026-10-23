import unittest
from datetime import datetime, timezone
from tools.analyze_successor_stop_structure import FIVE, measure


def fixture(side='long'):
    bars=[]
    for i in range(12):
        bars.append(dict(close_time=(i+1)*FIVE-1,open='100',high='101',low='99',close='100'))
    decision=bars[-1]['close_time'];signal=decision+FIVE
    current=dict(close_time=signal,open='100',high='102',low='99.5',close='101.5')
    if side=='short':current.update(high='100.5',low='98',close='98.5')
    bars.append(current)
    post=dict(close_time=signal+FIVE,open='100',high='101',low='99',close='100')
    return dict(candidate='a',symbol='TESTUSDT',side=side,outcome='stop',net='-1',
        conflicting_close_times=[],causal_pre_bars=bars,public_post_bars=[post],
        closed_at=datetime.fromtimestamp((post['close_time']+1)/1000,tz=timezone.utc).isoformat(),
        pattern=dict(decision_time=decision,signal_close_time=signal,frozen_breakout_level='101' if side=='long' else '99',
            stop_price='99' if side=='long' else '101',signal_reference=current['close'],route='CLOSED_5M_BREAKOUT'))


class StructureTests(unittest.TestCase):
    def test_long_short_source_failure(self):
        for side in ('long','short'):
            result=measure(fixture(side))
            self.assertEqual(result['public_failure_state'],'PUBLIC_CLOSED_BACK_INSIDE_BEFORE_EXIT')
            self.assertFalse(result['stop_inside_original_seed'])

    def test_stop_not_reproduced_is_unknown_not_wider_stop(self):
        row=fixture();row['pattern']['stop_price']='99.2'
        with self.assertRaisesRegex(ValueError,'not_reproduced'):measure(row)

    def test_no_future_seed_pivot_confirmation(self):
        row=fixture();row['causal_pre_bars'][11]['low']='98'
        row['pattern']['stop_price']='98'
        result=measure(row)
        self.assertNotEqual(result['latest_confirmed_opposite_pivot']['pivot_close'],row['pattern']['decision_time'])

    def test_incomplete_exit_bar_not_failure_evidence(self):
        row=fixture();signal=row['pattern']['signal_close_time']
        row['closed_at']=datetime.fromtimestamp((signal+1000)/1000,tz=timezone.utc).isoformat()
        self.assertEqual(measure(row)['public_failure_state'],'EXIT_BEFORE_NEXT_COMPLETE_5M')

    def test_post_grid_gap_not_inferred(self):
        row=fixture();row['public_post_bars']=[]
        self.assertEqual(measure(row)['public_failure_state'],'POST_SOURCE_GAP')

    def test_holdout_without_post_data_preserves_anchor(self):
        row=fixture();del row['public_post_bars']
        self.assertEqual(measure(row)['public_failure_state'],'POST_EXIT_WINDOW_NOT_AVAILABLE')

if __name__=='__main__':unittest.main()
