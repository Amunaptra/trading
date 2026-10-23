import copy
import json
from pathlib import Path
import unittest
from tools.analyze_successor_native_volume import analyze, measure


class NativeVolumeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source=json.loads((Path(__file__).resolve().parents[1]/'research_lab/reports/successor_remaining_entry_sources_20261010_v1.json').read_bytes())
        cls.row=next(r for r in source['rows'] if measure(r)['quality']=='MEASURED')

    def fixture(self):
        r=copy.deepcopy(self.row)
        for b in r['causal_pre_bars']:
            b.update(volume=10,volume_quality='OK',volume_observed_at_ms=b['received_at_ms'])
        return r

    def test_constant_volume(self):
        self.assertTrue(all(v=='1' for v in measure(self.fixture())['features'].values()))

    def test_missing_not_zero(self):
        r=self.fixture();r['causal_pre_bars'][-1].pop('volume')
        self.assertEqual(measure(r)['reasons'],{'MISSING':1})

    def test_future_volume_unknown(self):
        r=self.fixture();r['causal_pre_bars'][-1]['volume_observed_at_ms']=r['pattern']['as_of_ms']+1
        self.assertEqual(measure(r)['reasons'],{'NOT_YET_VISIBLE':1})

    def test_conflict_unknown(self):
        r=self.fixture();r['causal_pre_bars'][-1]['volume_quality']='CONFLICT'
        self.assertEqual(measure(r)['reasons'],{'CONFLICT':1})

    def test_invalid_unknown(self):
        r=self.fixture();r['causal_pre_bars'][-1]['volume']=-1
        self.assertEqual(measure(r)['reasons'],{'INVALID':1})

    def test_zero_denominator_undefined(self):
        r=self.fixture()
        for b in r['causal_pre_bars']:b['volume']=0
        result=measure(r)
        self.assertEqual(result['quality'],'MEASURED')
        self.assertTrue(all(v is None for v in result['features'].values()))

    def test_duplicate_candidate_rejected(self):
        with self.assertRaisesRegex(ValueError,'duplicate_candidate'):
            analyze([{'rows':[self.row,self.row]}])

    def test_outcome_not_used_for_feature(self):
        r=self.fixture();a=measure(r)['features'];r['outcome']='stop'
        self.assertEqual(a,measure(r)['features'])


if __name__=='__main__':unittest.main()
