import math
import unittest

import pandas as pd

from research_lab.scripts.evaluate_compression_reclaim_v1 import (
    RETURN_CONTRACT, ReplayConfig, _outcome, linear_notional_return_pct,
)


class LinearReturnTests(unittest.TestCase):
    def test_fixed_quantity_cash_identity_both_sides(self):
        for entry, exit_price in ((100,90),(100,110),(1,0.01),(1,10),(0.002,0.003)):
            for side, sign in (("long",1),("short",-1)):
                quantity=7
                expected=sign*(exit_price-entry)*quantity/(entry*quantity)*100
                self.assertAlmostEqual(linear_notional_return_pct(entry,exit_price,side),expected)

    def test_short_gain_and_loss_are_linear_not_inverse(self):
        self.assertEqual(linear_notional_return_pct(100,90,'short'),10)
        self.assertEqual(linear_notional_return_pct(100,110,'short'),-10)

    def test_side_symmetry(self):
        for exit_price in (10,70,100,150,300):
            self.assertEqual(linear_notional_return_pct(100,exit_price,'long'),
                             -linear_notional_return_pct(100,exit_price,'short'))

    def test_invalid_input(self):
        for entry, exit_price, side in ((0,1,'long'),(1,-1,'short'),(True,1,'long'),
                                        (1,math.inf,'short'),(math.nan,1,'long'),(1,1,'bad')):
            with self.assertRaises(ValueError):
                linear_notional_return_pct(entry,exit_price,side)

    def outcome(self,side,high,low,close,stop):
        bars=pd.DataFrame([dict(open=100,high=high,low=low,close=close,
                                close_time=299999,gap_before=False)])
        return _outcome(bars,0,side,100,stop,1,ReplayConfig(outcome_bars_5m=1))

    def test_original_short_target_path_uses_correct_return(self):
        result=self.outcome('short',101,89,90,110)
        self.assertEqual(result['exit_reason'],'target')
        self.assertEqual(result['gross_pct'],10)
        self.assertEqual(result['exit_ref_price'],90)
        self.assertEqual(result['return_contract'],RETURN_CONTRACT)

    def test_original_short_stop_path_uses_correct_return(self):
        result=self.outcome('short',111,99,110,110)
        self.assertEqual(result['exit_reason'],'stop')
        self.assertEqual(result['gross_pct'],-10)

    def test_long_target_and_same_bar_stop_priority_preserved(self):
        target=self.outcome('long',111,99,110,90)
        self.assertEqual((target['exit_reason'],target['gross_pct']),('target',10))
        both=self.outcome('long',111,89,100,90)
        self.assertEqual((both['exit_reason'],both['gross_pct']),('stop',-10))


if __name__=='__main__':unittest.main()
