import unittest
from copy import deepcopy
from tools.audit_successor_remaining_signal_origin import semantic_row


class SemanticTests(unittest.TestCase):
    def fixture(self):
        row=dict(candidate='a',symbol='X',side='long',cohort='later',outcome='stop',net='-1',
            conflicting_context=False,pattern=dict(decision_time=10,signal_close_time=20,
                as_of_ms=30,signal_reference=100,stop_price=99,entry_extension_r=.2,
                remaining_target_space_r=3,route='CLOSED_5M_BREAKOUT',
                regime_context=dict(dmi14_1h=1,dmi14_4h=-1)),
            context=dict(receipt_cutoff_ms=29,structures=dict(long=dict(decision_time=10,
                source_1h_close=10,signal_reference=98,movement=dict(risk_distance=4,
                impulse_age_bars=7,pre_entry_extension_r=2,remaining_target_space_r=1)))))
        risk=dict(candidate='a',symbol='X',side='long',cohort='later',outcome='stop',
                  net='-1',net_r='-1',initial_risk='1')
        return row,risk

    def test_distinct_clock_preserved_not_normalized_into_one_r(self):
        row,risk=self.fixture();result=semantic_row(row,risk)
        self.assertEqual(result['hourly_to_native_risk_ratio'],4)
        self.assertEqual(result['hourly_extension_r'],2)
        self.assertEqual(result['native_extension_r'],.2)

    def test_wrong_owner_rejected(self):
        row,risk=self.fixture();risk['candidate']='b'
        with self.assertRaisesRegex(ValueError,'risk_owner'):semantic_row(row,risk)

    def test_future_or_conflicting_context_rejected(self):
        row,risk=self.fixture();row['context']['receipt_cutoff_ms']=31
        with self.assertRaisesRegex(ValueError,'late_context'):semantic_row(row,risk)
        row['context']['receipt_cutoff_ms']=29;row['conflicting_context']=True
        with self.assertRaisesRegex(ValueError,'causal_context'):semantic_row(row,risk)

    def test_outcome_not_used_to_create_context_features(self):
        row,risk=self.fixture();before=semantic_row(row,risk)
        changed=deepcopy(row);changed.update(outcome='tp1',net='2')
        after=semantic_row(changed,dict(risk,outcome='tp1',net='2',net_r='2'))
        for key in ('hourly_reference','native_reference','hourly_impulse_age',
                    'hourly_extension_r','native_extension_r','context_archetype'):
            self.assertEqual(before[key],after[key])


if __name__=='__main__':unittest.main()
