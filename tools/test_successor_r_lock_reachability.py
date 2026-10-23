import unittest
from tools.analyze_successor_r_lock_reachability import measure


def fixture(side='long',high='101',low='99.5',entry=0,exit=119999):
    bar=lambda t:dict(open_time=t,close_time=t+59999,open='100',high=high,low=low,close='100')
    return dict(candidate='a',symbol='TESTUSDT',side=side,outcome='stop',ok=True,complete_grid=True,
        interval_ms=60000,expected_bars=2,bars=[bar(0),bar(60000)],entry_ms=entry,exit_ms=exit,
        actual_entry='100',original_stop='99' if side=='long' else '101')

class ReachTests(unittest.TestCase):
    def test_upper_bound_excludes_activation_both_sides(self):
        for side in ('long','short'):
            self.assertEqual(measure(fixture(side))['state'],'DEFINITELY_UNREACHABLE_BEFORE_ACTUAL_EXIT')
    def test_full_bar_reached(self):
        self.assertEqual(measure(fixture(high='101.2'))['state'],'REACHED_IN_FULLY_IN_TRADE_MARK_BAR')
    def test_partial_bars_not_precise_trade_reach(self):
        self.assertEqual(measure(fixture(high='101.2',entry=1,exit=119998))['state'],'PARTIAL_ENTRY_EXIT_BAR_AMBIGUOUS')
    def test_bad_grid_not_inferred(self):
        row=fixture();row['bars'][1]['open_time']=60001
        with self.assertRaisesRegex(ValueError,'discontinuity'):measure(row)

if __name__=='__main__':unittest.main()
