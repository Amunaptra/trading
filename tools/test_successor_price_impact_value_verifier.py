import copy
import json
from pathlib import Path
import unittest
from tools.verify_successor_price_impact_value import compare


class ValueVerifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stage=Path('/tmp/successor_impulse_origin_20261010')
        base=stage if stage.exists() else Path(__file__).resolve().parents[1]/'research_lab/reports'
        cls.result=json.loads((base/'successor_price_impact_value_20261012_v1.json').read_bytes())

    def test_every_leaf_compared(self):
        r=compare(self.result,self.result)
        self.assertEqual(r['opportunities'],6401)
        self.assertEqual(r['nonidentical_float_values'],0)

    def test_decision_change_never_tolerated(self):
        r=dict(self.result,predictions=list(self.result['predictions']))
        r['predictions'][0]=dict(r['predictions'][0],decision='CHANGED')
        with self.assertRaisesRegex(ValueError,'exact:'):compare(self.result,r)

    def test_identity_and_numeric_corruption_rejected(self):
        r=dict(self.result,models=list(self.result['models']))
        r['models'][0]=copy.deepcopy(r['models'][0]);r['models'][0]['training_keys']=[['changed']]
        with self.assertRaises(ValueError):compare(self.result,r)
        r=dict(self.result,groups=list(self.result['groups']))
        r['groups'][0]=dict(r['groups'][0],stress_price_event_bp_mean=r['groups'][0]['stress_price_event_bp_mean']+1)
        with self.assertRaisesRegex(ValueError,'float:'):compare(self.result,r)


if __name__=='__main__':unittest.main()
