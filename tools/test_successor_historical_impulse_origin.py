import unittest
from copy import deepcopy
from tools.analyze_successor_historical_impulse_origin import analyze_bars,groups
from tools.test_successor_impulse_origin import bar


class HistoricalOriginTests(unittest.TestCase):
    def fixture(self):
        # A strict high then strict low, each known before the subsequent cross.
        closes=[100,101,104,101,100,99,96,99,100,101,106,107,108]
        return [dict(bar(i,c),open_time=i*300000) for i,c in enumerate(closes)]

    def test_birth_prices_are_causal_when_later_path_changes(self):
        bars=self.fixture();a=analyze_bars('X',bars);changed=deepcopy(bars)
        changed[-1]=dict(bar(12,80),open_time=3600000);b=analyze_bars('X',changed)
        self.assertTrue(a)
        for key in ('event_id','signal_close','reference','stop','target','origin'):
            self.assertEqual(a[0][key],b[0][key])

    def test_visibility_assumption_not_real_receipt(self):
        rows=analyze_bars('X',self.fixture());self.assertTrue(rows)
        self.assertEqual(rows[0]['received_at_ms'],rows[0]['signal_close']+1)
        self.assertEqual(rows[0]['source_receipt_origin'],'HISTORICAL_VISIBLE_AT_CLOSE_ASSUMPTION_NOT_RECEIPT')

    def test_censored_retained_in_denominator(self):
        rows=analyze_bars('X',self.fixture()[:11]);g=groups(rows)[0]
        self.assertTrue(g['n']);self.assertEqual(g['resolved'],0)
        self.assertIsNone(g['ideal_mean_r']);self.assertEqual(g['states'],{'RIGHT_CENSORED':g['n']})

    def test_gap_invalid_not_filled(self):
        bars=self.fixture();del bars[4]
        with self.assertRaisesRegex(ValueError,'gap'):analyze_bars('X',bars)


if __name__=='__main__':unittest.main()
