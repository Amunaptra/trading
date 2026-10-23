import copy
import unittest

import numpy as np
import pandas as pd

from research_lab.alpha_program_v1.cpc_derivative_features import build_derivative_features
from research_lab.alpha_program_v1.cpc_source_adapter import GRID_MS
from research_lab.alpha_program_v1.tests.test_cpc_source_adapter import oi, funding, T
from research_lab.validation_harness.alpha_discovery_v1.feature_panel import _native_oi_features, _native_funding_features


def sources(count=55):
    o = [oi(T-(count-1-i)*GRID_MS, T+100, str(100+i*i+3*i)) for i in range(count)]
    f = [funding(T-(30-i)*8*3600000, T+100, str(0.00001*(i % 5))) for i in range(31)]
    # T is only 25h; place the entire fixture later to keep all times positive.
    shift = 400*3600000
    for row in o:
        row['period_end_ms'] += shift; row['received_at_ms'] += shift
    for row in f:
        row['timestamp'] += shift; row['received_at_ms'] += shift
    return o, f, T+shift


class DerivativeFeatureTests(unittest.TestCase):
    def test_matches_frozen_complete_data_functions(self):
        o, f, t = sources()
        result = build_derivative_features(o, f, decision_time=t, as_of_ms=t+100)['rows'][0]
        expected_oi = _native_oi_features(pd.DataFrame([
            {'timestamp': r['period_end_ms'], 'open_interest': float(r['sum_open_interest'])} for r in o])).iloc[-1]
        expected_funding = _native_funding_features(pd.DataFrame([
            {'timestamp': r['timestamp'], 'funding_rate': float(r['funding_rate'])} for r in f])).iloc[-1]
        self.assertAlmostEqual(result['oi_change_6h'], expected_oi['oi_change_6h'], places=12)
        self.assertAlmostEqual(result['oi_change_6h_z30'], expected_oi['oi_change_6h_z30'], places=10)
        self.assertAlmostEqual(result['funding_z30'], expected_funding['funding_z30'], places=12)
        self.assertEqual(result['funding_quality'], 'DEFINED')
        self.assertEqual(result['funding_prior_defined_count'], 30)
        self.assertTrue(result['oi_regular_6h'])
        self.assertEqual(result['source_refs']['open_interest']['knowledge_time_ms'], t+100)

    def test_minimum_45_oi_observations_and_zero_variation(self):
        for n in (44, 45):
            o, f, t = sources(n)
            value = build_derivative_features(o, f, decision_time=t, as_of_ms=t+100)['rows'][0]['oi_change_6h_z30']
            self.assertEqual(value is None, n == 44)
        o, f, t = sources()
        for row in f:
            row['funding_rate'] = '0'
        row = build_derivative_features(o, f, decision_time=t, as_of_ms=t+100)['rows'][0]
        self.assertIsNone(row['funding_z30'])
        self.assertEqual(row['funding_rate_current'], 0)
        self.assertEqual(row['funding_quality'], 'NO_VARIATION')

    def test_insufficient_funding_history_is_not_no_variation(self):
        o, f, t = sources()
        row = build_derivative_features(o, f[-20:], decision_time=t,
                                        as_of_ms=t+100)['rows'][0]
        self.assertIsNone(row['funding_z30'])
        self.assertEqual(row['funding_quality'], 'INSUFFICIENT_HISTORY')
        self.assertEqual(row['funding_prior_defined_count'], 19)

    def test_changed_current_value_after_flat_baseline_fails_closed(self):
        o, f, t = sources()
        for row in f:
            row['funding_rate'] = '0.00005'
        f[-1]['funding_rate'] = '0.0001'
        row = build_derivative_features(o, f, decision_time=t,
                                        as_of_ms=t+100)['rows'][0]
        self.assertIsNone(row['funding_z30'])
        self.assertEqual(row['funding_quality'], 'ZERO_VARIANCE_BREAK')

    def test_exact_gap_does_not_become_different_horizon(self):
        o, f, t = sources()
        o = [row for row in o if row['period_end_ms'] != t-24*GRID_MS]
        result = build_derivative_features(o, f, decision_time=t, as_of_ms=t+100)['rows'][0]
        self.assertIsNone(result['oi_change_6h'])
        self.assertFalse(result['oi_regular_6h'])

    def test_late_conflict_and_permutation_do_not_rewrite_asof(self):
        o, f, t = sources()
        original = copy.deepcopy(o)
        before = build_derivative_features(o, f, decision_time=t, as_of_ms=t+100)
        correction = dict(o[-1], received_at_ms=t+200, sum_open_interest='1')
        after = build_derivative_features([correction, *reversed(o)], list(reversed(f)), decision_time=t, as_of_ms=t+100)
        self.assertEqual(before['rows'], after['rows'])
        self.assertEqual(o, original)

    def test_latest_visible_conflicts_do_not_fall_back(self):
        o, f, t = sources()
        o.append(dict(o[-1], sum_open_interest='1'))
        f.append(dict(f[-1], funding_rate='0.5'))
        row = build_derivative_features(o, f, decision_time=t, as_of_ms=t+100)['rows'][0]
        self.assertIsNone(row['oi_change_6h'])
        self.assertIsNone(row['funding_z30'])
        self.assertFalse(row['oi_regular_6h'])
        self.assertEqual(row['source_refs'], {})
        self.assertIn('OI_LATEST_REJECTED', row['quality_codes'])
        self.assertIn('FUNDING_LATEST_REJECTED', row['quality_codes'])
        self.assertEqual(row['funding_quality'], 'LATEST_REJECTED')

    def test_invalid_only_latest_and_rejected_only_symbol(self):
        o, f, t = sources()
        o[-1]['sum_open_interest'] = True
        f[-1]['funding_rate'] = 'NaN'
        o.append(oi(t, t+100, None, 'ETHUSDT'))
        rows = build_derivative_features(o, f, decision_time=t, as_of_ms=t+100)['rows']
        self.assertEqual([row['symbol'] for row in rows], ['BTCUSDT', 'ETHUSDT'])
        for row in rows:
            self.assertIsNone(row['oi_change_6h_z30'])
            self.assertIsNone(row['oi_prior_defined_count'])
            self.assertIn('OI_LATEST_REJECTED', row['quality_codes'])
        self.assertIn('FUNDING_LATEST_REJECTED', rows[0]['quality_codes'])

    def test_old_rejections_do_not_veto_latest(self):
        o, f, t = sources()
        o.append(dict(o[0], sum_open_interest='1'))
        f.append(dict(f[0], funding_rate='0.5'))
        row = build_derivative_features(o, f, decision_time=t, as_of_ms=t+100)['rows'][0]
        self.assertIsNotNone(row['oi_change_6h_z30'])
        self.assertIsNotNone(row['funding_z30'])
        self.assertTrue(row['oi_regular_6h'])

    def test_ignored_keys_do_not_veto_latest(self):
        o, f, t = sources()
        baseline = build_derivative_features(o, f, decision_time=t, as_of_ms=t+100)['rows']
        o.extend([oi(t, t+200, True), oi(t+GRID_MS, t+100, True),
                  oi(t-300000, None, True)])
        f.extend([funding(t, t+200, True), funding(t+GRID_MS, t+100, True)])
        self.assertEqual(build_derivative_features(o, f, decision_time=t, as_of_ms=t+100)['rows'], baseline)

    def test_funding_only_has_stable_oi_fields(self):
        _, f, t = sources()
        row = build_derivative_features([], f, decision_time=t, as_of_ms=t+100)['rows'][0]
        self.assertIsNone(row['oi_prior_defined_count'])


if __name__ == '__main__':
    unittest.main()
