from copy import deepcopy
from decimal import Decimal as D
from unittest import TestCase
from tools.analyze_successor_matched_rule_controls import analyze


class MatchedRuleControlTests(TestCase):
    def arm(self,symbol,selected,target_first=False,end=899999):
        bars=[dict(close_time=t,open=100,high=102.1 if target_first else 100.5,
            low=99.5 if target_first else 98.9,close=100) for t in range(599999,end+1,300000)]
        return dict(symbol=symbol,side='long',close_time=299999,stratum=[299999,'long','DOWN'],
            source_selected=selected,positive_stop_geometry=True,original_status='ENTRY_WINDOW_OBSERVED' if selected else 'WAIT_BREAKOUT',
            proposal=dict(entry_reference='100',stop_price='99',target_price='102',risk_distance='1',original_close_time=299999),
            future_bars=bars,future_conflicting_clocks=[])

    def fixture(self):return dict(source_selected=1,rows=[self.arm('SOURCE',True),self.arm('CONTROL',False,True)])

    def test_same_clock_control_mean_is_not_an_actual_trade(self):
        source=self.fixture();before=deepcopy(source);out=analyze(source)
        self.assertEqual(source,before);self.assertEqual(out['matched_native'],1)
        self.assertEqual(D(out['component_contrasts']['source_minus_control_upper_r']),D(-3))
        self.assertFalse(out['executable_portfolio_or_causal_alpha']);self.assertFalse(out['control_rule_is_market_admitted'])

    def test_equal_horizon_truncates_longer_observed_member(self):
        source=self.fixture();source['rows'][1]['future_bars']=[];out=analyze(source)
        self.assertEqual(out['strata'][0]['common_future_minutes'],0)
        self.assertFalse(out['strata'][0]['all_price_future_available'])
        self.assertTrue(all(r['diagnostic']['status']=='CENSORED_AT_RETAINED_PREFIX_END' for r in out['rows']))

    def test_nonpositive_control_geometry_retained_as_excluded_not_zero_return(self):
        source=self.fixture();source['rows'][1]['positive_stop_geometry']=False;out=analyze(source)
        self.assertEqual(out['matched_nonpositive_controls'],1);self.assertEqual(out['matched_native'],0)
        self.assertFalse(out['strata'][0]['comparable']);self.assertIsNone(out['strata'][0]['component_contrast'])

    def test_conflicting_control_future_stays_unknown(self):
        source=self.fixture();source['rows'][1]['future_conflicting_clocks']=[599999];out=analyze(source)
        self.assertEqual(out['control_paths'],dict(PUBLIC_PRICE_VARIANT_CONFLICT=1))
        self.assertEqual(D(out['component_contrasts']['source_minus_control_upper_r']),D(0))

    def test_duplicate_arm_and_future_clock_rejected(self):
        source=self.fixture();source['rows'].append(deepcopy(source['rows'][1]))
        with self.assertRaisesRegex(ValueError,'duplicate'):analyze(source)
        source=self.fixture();source['rows'][0]['future_bars'].append(deepcopy(source['rows'][0]['future_bars'][0]))
        with self.assertRaisesRegex(ValueError,'future_clock'):analyze(source)

    def test_missing_native_count_not_silently_reweighted(self):
        source=self.fixture();source['source_selected']=2
        with self.assertRaisesRegex(ValueError,'whole_native'):analyze(source)
