import copy
import unittest
from tools.analyze_successor_seed_boundaries import measure
from research_lab.cpc_successor_v1.setup_lifecycle_v3 import FIVE


def fixture(side='long'):
    rows=[dict(open_time=i*FIVE,close_time=(i+1)*FIVE-1,open=100,high=102,low=98,close=100)
        for i in range(20)]
    rows[10]['high']=105;rows[12]['low']=95
    return dict(candidate='test',symbol='AAAUSDT',side=side,outcome='stop',net='-1',
        pattern=dict(decision_time=rows[-1]['close_time'],route='CLOSED_5M_BREAKOUT',
            frozen_breakout_level=105 if side=='long' else 95),causal_pre_bars=rows,conflicting_close_times=[])


class SeedBoundaryTests(unittest.TestCase):
    def test_confirmed_original_boundaries_both_sides(self):
        for side in ('long','short'):
            data=measure(fixture(side))
            self.assertTrue(data['chosen_boundary_confirmed'])
            self.assertTrue(data['both_boundaries_confirmed'])

    def test_hour_final_new_extreme_is_not_confirmed(self):
        for side in ('long','short'):
            row=fixture(side);bar=row['causal_pre_bars'][-1]
            key,value=('high',110) if side=='long' else ('low',90)
            bar[key]=value;row['pattern']['frozen_breakout_level']=value
            data=measure(row)
            self.assertFalse(data['chosen_boundary_confirmed'])
            self.assertEqual(0,data['chosen_extreme_age_bars'])

    def test_post_seed_bars_cannot_confirm_boundary(self):
        row=fixture();row['causal_pre_bars'][-1]['high']=110
        row['pattern']['frozen_breakout_level']=110
        before=measure(row)
        for i in (20,21):
            row['causal_pre_bars'].append(dict(open_time=i*FIVE,close_time=(i+1)*FIVE-1,
                open=100,high=102,low=98,close=100))
        self.assertEqual(before,measure(row))

    def test_identity_mismatch_conflict_and_gap_do_not_silently_qualify(self):
        row=fixture();row['pattern']['frozen_breakout_level']=106
        with self.assertRaisesRegex(ValueError,'level_mismatch'):measure(row)
        row=fixture();row['conflicting_close_times']=[row['pattern']['decision_time']]
        with self.assertRaisesRegex(ValueError,'price_conflict'):measure(row)
        row=fixture();row['causal_pre_bars'].pop(3)
        with self.assertRaisesRegex(ValueError,'gap'):measure(row)


if __name__=='__main__':unittest.main()
