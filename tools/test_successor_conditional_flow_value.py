import copy
from datetime import datetime, timezone
import unittest

from tools.diagnose_successor_conditional_flow_value import analyze, fit, vector, label, DAY


def fixture():
    rows = []
    for month in (4, 5, 6):
        start = int(datetime(2025, month, 1, tzinfo=timezone.utc).timestamp()*1000)
        for side in ('long', 'short'):
            for i in range(3):
                end = start + (i+2)*DAY-1
                rows.append(dict(symbol='TEST', side=side, decision_time=end-300000,
                    signal_close_time=end, reference=100, stop=99 if side=='long' else 101,
                    flow_features=dict(previous12_quote_balance=str((i-1)*.5),
                                       signal_quote_balance=str(i*.2)),
                    capped=dict(r='2', state='TARGET_FIRST', exit_close_time=end+DAY)))
    return rows


class ConditionalFlowTests(unittest.TestCase):
    def test_population_immutable_training_and_test_separated(self):
        rows = fixture()
        frozen = copy.deepcopy(rows)
        result = analyze(rows)
        self.assertEqual(rows, frozen)
        self.assertEqual(len(result['predictions']), len(rows))
        self.assertFalse(result['economic_validation'])
        for model in result['models']:
            if model['training_count']:
                self.assertLessEqual(model['latest_training_signal'], model['prediction_start_ms']-DAY)
                self.assertLess(model['latest_training_label'], model['prediction_start_ms'])
        for prediction in result['predictions']:
            if prediction['month'] in ('2025-04', '2025-05'):
                self.assertEqual(prediction['decision'], 'TRAINING_ONLY')

    def test_future_test_outcomes_cannot_change_models_or_decisions(self):
        rows = fixture()
        before = analyze(rows)
        for row in rows:
            if datetime.fromtimestamp(row['signal_close_time']/1000, timezone.utc).month == 6:
                row['capped'].update(r='-1', state='STOP_FIRST')
        after = analyze(rows)
        self.assertEqual(before['models'], after['models'])
        self.assertEqual([(r['identity'], r['decision'], r['predicted_stress_bp'])
                         for r in before['predictions']],
                         [(r['identity'], r['decision'], r['predicted_stress_bp'])
                         for r in after['predictions']])

    def test_unknown_label_and_feature_retained(self):
        rows = fixture()
        rows[-1]['capped'].update(r=None, state='AMBIGUOUS', exit_close_time=None)
        rows[-2]['flow_features']['signal_quote_balance'] = None
        result = analyze(rows)
        mapped = {tuple(r['identity']): r for r in result['predictions']}
        missing_label = mapped[(rows[-1]['signal_close_time'], 'TEST', 'short', rows[-1]['decision_time'])]
        self.assertIsNone(missing_label['observed_stress_bp'])
        self.assertEqual(missing_label['decision'], 'HYPOTHETICAL_ADMIT')
        missing_feature = mapped[(rows[-2]['signal_close_time'], 'TEST', 'short', rows[-2]['decision_time'])]
        self.assertEqual(missing_feature['decision'], 'UNAVAILABLE')
        self.assertEqual(len(result['predictions']), len(rows))

    def test_unobserved_prior_label_is_not_training_input(self):
        rows = fixture()
        june_start = int(datetime(2025, 6, 1, tzinfo=timezone.utc).timestamp()*1000)
        rows[0]['signal_close_time'] = june_start-DAY
        rows[0]['decision_time'] = june_start-DAY-300000
        rows[0]['capped']['exit_close_time'] = june_start
        result = analyze(rows)
        june = next(r for r in result['models'] if r['month']=='2025-06' and r['side']=='long')
        self.assertEqual(june['training_count'], 5)

    def test_constant_label_intercept_and_fixed_cost_units(self):
        rows = fixture()
        coeff = fit(rows)
        self.assertAlmostEqual(coeff[0], 190)
        for value in coeff[1:]:
            self.assertAlmostEqual(value, 0)
        self.assertAlmostEqual(label(rows[0]), 190)

    def test_bad_features_duplicate_identity_fail(self):
        for value in ('NaN', 'Infinity', '1.1', True):
            row = fixture()[0]
            row['flow_features']['signal_quote_balance'] = value
            with self.assertRaises(ValueError):
                vector(row)
        rows = fixture()
        rows.append(copy.deepcopy(rows[0]))
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            analyze(rows)

    def test_known_label_requires_valid_bounded_observation_clock(self):
        for end in (None, True, 1, 10**15):
            rows = fixture()
            rows[0]['capped']['exit_close_time'] = end
            with self.assertRaisesRegex(ValueError, 'label_observation_clock'):
                analyze(rows)


if __name__ == '__main__':
    unittest.main()
