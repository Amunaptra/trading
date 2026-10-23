from copy import deepcopy
import unittest
from tools.model_successor_context_expectancy import fit,predict


def rows():
    return [dict(symbol='X',side='long' if i%2 else 'short',signal_close=i*3600000,
        features=[float((i+k)%7) for k in range(12)],operational_liquidity_eligible=True,
        realized_gross_r=2. if i%3==0 else -1.,path=dict(exit_close=(i+1)*3600000)) for i in range(100)]


class ExpectancyModelTests(unittest.TestCase):
    def test_future_label_and_feature_mutation_leave_training_unchanged(self):
        a=rows();b=deepcopy(a);cutoff=80*3600000
        for r in b:
            if r['signal_close']>=cutoff-86400000:r.update(features=[999.]*12,realized_gross_r=100.)
        self.assertEqual(fit(a,cutoff),fit(b,cutoff))
        self.assertLess(fit(a,cutoff)['max_train_signal'],cutoff-86400000)

    def test_unknown_label_not_zero_and_ineligible_not_training(self):
        a=rows();a[0]['realized_gross_r']=None;a[1]['operational_liquidity_eligible']=False
        model=fit(a,80*3600000)
        self.assertEqual(model['n'],54)

    def test_cost_is_risk_normalized_not_constant_r(self):
        model=dict(mean=[0.]*12,scale=[1.]*12,coefficients=[.2]+[0.]*12)
        self.assertFalse(predict(model,[0.]*12,25)['proposed_entry'])
        self.assertTrue(predict(model,[0.]*12,100)['proposed_entry'])
        with self.assertRaises(ValueError):predict(model,[0.]*12,0)

    def test_bad_label_clock_nonfinite_and_bad_payoff_rejected(self):
        a=rows();a[0]['path']['exit_close']=a[0]['signal_close']
        with self.assertRaisesRegex(ValueError,'label_clock'):fit(a,80*3600000)
        a=rows();a[0]['features'][0]=float('nan')
        with self.assertRaisesRegex(ValueError,'features'):fit(a,80*3600000)
        a=rows();a[0]['realized_gross_r']=3.
        with self.assertRaisesRegex(ValueError,'geometry'):fit(a,80*3600000)


if __name__=='__main__':unittest.main()
