import copy
import json
from pathlib import Path
import unittest
from tools.verify_successor_price_impact import verify


class ImpactVerifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stage=Path('/tmp/successor_impulse_origin_20261010')
        base=stage if stage.exists() else Path(__file__).resolve().parents[1]/'research_lab/reports'
        cls.result=json.loads((base/'successor_price_impact_20261012_v1.json').read_bytes())
        cls.flow=json.loads((base/'successor_historical_aggressor_flow_20261011_v1.json').read_bytes())

    def test_full_population_precision(self):
        r=verify(self.result,self.flow)
        self.assertEqual(r['rows'],6401)
        self.assertLessEqual(r['max_absolute_difference'],1e-11)

    def changed(self):
        r=dict(self.result,rows=list(self.result['rows']))
        r['rows'][0]=copy.deepcopy(r['rows'][0])
        return r

    def test_actual_numeric_corruption_rejected(self):
        r=self.changed();r['rows'][0]['features']['signed_signal_residual_bp']+=1e-6
        with self.assertRaisesRegex(ValueError,'arithmetic_replay'):verify(r,self.flow)

    def test_future_clock_rejected(self):
        r=self.changed();r['rows'][0]['features']['fit_last_return_close']+=300000
        with self.assertRaisesRegex(ValueError,'causal_clock'):verify(r,self.flow)

    def test_member_loss_or_duplicate_rejected(self):
        r=self.changed();r['rows'].pop()
        with self.assertRaisesRegex(ValueError,'missing_population'):verify(r,self.flow)
        r=self.changed();r['rows'][1]=r['rows'][0]
        with self.assertRaisesRegex(ValueError,'membership'):verify(r,self.flow)


if __name__=='__main__':unittest.main()
