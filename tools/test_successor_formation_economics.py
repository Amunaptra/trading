import copy
import importlib
import unittest
from tools.test_successor_geometry_owner_chain import name
from tools.test_successor_event_range import states,stream
module=importlib.import_module(name+'.formation_economics_v3')


def fixture(side='long'):
    rows=[dict(b,symbol='TESTUSDT',received_at_ms=b['close_time']+100,
        volume=100,volume_quality='OK',volume_observed_at_ms=b['close_time']+100) for b in stream(side)]
    r=states(rows[:9])[-1].active
    return r,rows,rows[8]['received_at_ms']


class FormationEconomicsTests(unittest.TestCase):
    def test_both_sides_geometry_without_stop_normalized_freshness(self):
        a,rows,at=fixture();b,other,t=fixture('short')
        x=module.measure(a,rows,as_of_ms=at);y=module.measure(b,other,as_of_ms=t)
        for key in ('range_width','formation_bars','formation_tr_over_prior','signal_tr_over_formation',
                    'signal_extension_over_range','signal_favorable_close_location','signal_adverse_wick_fraction'):
            self.assertAlmostEqual(x[key],y[key])
        self.assertFalse(x['eligible_for_execution']);self.assertFalse(x['economic_validation'])

    def test_future_price_or_volume_does_not_change_entry_features(self):
        r,rows,at=fixture();before=module.measure(r,rows,as_of_ms=at)
        rows[-1].update(high=999,volume=999999,close=900)
        self.assertEqual(before,module.measure(r,rows,as_of_ms=at))

    def test_volume_missing_and_late_never_imputed(self):
        r,rows,at=fixture();rows[2].pop('volume')
        out=module.measure(r,rows,as_of_ms=at)
        self.assertIsNone(out['signal_volume_over_formation'])
        self.assertEqual(out['formation_volume']['quality'],'UNAVAILABLE')
        r,rows,at=fixture();rows[2]['volume_observed_at_ms']=at+1
        out=module.measure(r,rows,as_of_ms=at)
        self.assertIn('NOT_YET_VISIBLE',out['formation_volume']['quality_counts'])
        self.assertIsNone(out['signal_volume_over_formation'])

    def test_zero_volume_does_not_become_ratio_or_fake_liquidity(self):
        r,rows,at=fixture()
        for b in rows:b['volume']=0
        out=module.measure(r,rows,as_of_ms=at)
        self.assertIsNone(out['signal_volume_over_formation'])
        self.assertEqual(out['formation_volume']['quality'],'COMPLETE')
        self.assertEqual(out['formation_volume']['median'],0)

    def test_grid_missing_formation_is_rejected(self):
        r,rows,at=fixture();rows.pop(4)
        with self.assertRaisesRegex(ValueError,'grid'):module.measure(r,rows,as_of_ms=at)
        r,rows,at=fixture()
        with self.assertRaisesRegex(ValueError,'history'):module.measure(r,rows[4:],as_of_ms=at)

    def test_followup_separate_censored_not_target_success(self):
        r,rows,at=fixture();features=module.measure(r,rows,as_of_ms=at)
        signal=module.Bar.parse(rows[8]);out=module.followup(r,signal,rows[9:])
        self.assertEqual(out['observed_followup_bars'],2)
        self.assertEqual(out['first_closed_return_inside'],rows[10]['close_time'])
        self.assertFalse(out['followup_complete']);self.assertFalse(out['economic_validation'])
        self.assertEqual(features,module.measure(r,rows,as_of_ms=at))

if __name__=='__main__':unittest.main()
