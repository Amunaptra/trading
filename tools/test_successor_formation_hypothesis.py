import copy
import unittest
from tools.test_successor_formation_cohort import initial,fixture,CONTRACTS,module
from tools.analyze_successor_formation_hypothesis import analyze,label


class FormationHypothesisTests(unittest.TestCase):
    def test_natural_meaning_not_unknown_or_equality_gate(self):
        self.assertEqual(label({'formation_tr_over_prior':.9,'signal_volume_over_formation':1.1}),'COMPRESSED_VOLUME_EXPANDED')
        self.assertEqual(label({'formation_tr_over_prior':None,'signal_volume_over_formation':1.1}),'UNKNOWN_TR_OR_VOLUME')
        self.assertTrue(label({'formation_tr_over_prior':1,'signal_volume_over_formation':1}).startswith('EQUALITY'))

    def test_short_followup_censored_not_zero_loss(self):
        cohort,source=initial();next_=fixture()
        result=analyze(cohort,[source,next_]);self.assertEqual(result['comparables'],0)
        self.assertEqual(result['unavailable'][0]['reason'],'less_than_three_observed_bars')

    def test_equal_horizon_not_revised_by_fourth_bar(self):
        cohort,source=initial();next_=fixture();rows=next_['histories']['TESTUSDT'];base=rows[-1]
        for i in (11,12):
            end=(i+1)*module.FIVE-1
            rows.append(dict(base,open_time=i*module.FIVE,close_time=end,open=100,high=102,low=99,close=101,
                received_at_ms=end+100,event_time_ms=end+1))
        result=analyze(cohort,[source,next_]);self.assertEqual(result['comparables'],1)
        rows[-1].update(high=999,close=900)
        self.assertEqual(result,analyze(cohort,[source,next_]))
        self.assertEqual(result['rows'][0]['horizon_bars'],3);self.assertFalse(result['economic_validation'])

    def test_conflicting_forward_price_not_silent_winner(self):
        cohort,source=initial();next_=fixture();other=copy.deepcopy(next_)
        other['histories']['TESTUSDT'][9]['close']=106.1
        result=analyze(cohort,[next_,other])
        self.assertEqual(result['comparables'],0)
        self.assertEqual(result['unavailable'][0]['reason'],'forward_price_conflict')

if __name__=='__main__':unittest.main()
