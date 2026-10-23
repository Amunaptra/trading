import unittest
from copy import deepcopy
from tools.compare_successor_market_components import compare

class CompareTests(unittest.TestCase):
    def fixture(self):
        row=dict(candidate='a',symbol='A',side='long',outcome='stop',net='-1',paths={
            'fixed120m':dict(quality='COMPLETE_CLOSED_PUBLIC_PATH',signed_own_fraction='-.1',
                            signed_btc_component_fraction='-.02',descriptive_remainder_fraction='-.08')})
        a=dict(rows=[row]);b=deepcopy(a);b['rows'][0]['paths']['fixed120m'].update(
            signed_peer_component_fraction='-.03',descriptive_remainder_fraction='-.07')
        return a,b

    def test_matched_population_and_units(self):
        a,b=self.fixture();r=compare(a,b)[0]
        self.assertEqual(r['common_complete'],1);self.assertEqual(r['means']['peer_remainder'],'-0.07')
        self.assertEqual(r['means']['btc_remainder'],'-0.08')

    def test_unknown_cannot_change_denominator(self):
        a,b=self.fixture();b['rows'][0]['paths']['fixed120m']={'quality':'UNKNOWN'}
        r=compare(a,b)[0];self.assertEqual(r['denominator'],1);self.assertEqual(r['common_complete'],0)
        self.assertTrue(all(v is None for v in r['means'].values()))

    def test_identity_and_same_own_path_required(self):
        a,b=self.fixture();b['rows'][0]['paths']['fixed120m']['signed_own_fraction']='-.11'
        with self.assertRaisesRegex(ValueError,'own_path_changed'):compare(a,b)
        a,b=self.fixture();b['rows'][0]['outcome']='tp1'
        with self.assertRaisesRegex(ValueError,'identity_changed'):compare(a,b)
        a,b=self.fixture();b['rows']=[]
        with self.assertRaisesRegex(ValueError,'identity_mismatch'):compare(a,b)

if __name__=='__main__':unittest.main()
