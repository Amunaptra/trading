import unittest
from tools.measure_weekly_relative_strength_official import leg_components,basket_components,formation_source_ready


class FactorAccountingTests(unittest.TestCase):
    def test_long_short_price_symmetry(self):
        self.assertAlmostEqual(leg_components('long',100,110,[])['gross'],.1)
        self.assertAlmostEqual(leg_components('short',100,110,[])['gross'],-.1)

    def test_funding_sign_and_price_ratio(self):
        self.assertAlmostEqual(leg_components('long',100,110,[(105,.01)])['funding_proxy'],-.0105)
        self.assertAlmostEqual(leg_components('short',100,110,[(105,.01)])['funding_proxy'],.0105)

    def test_missing_funding_not_zero(self):
        self.assertIsNone(leg_components('long',100,100,None)['funding_proxy'])

    def test_exit_notional_charged(self):
        self.assertEqual(leg_components('long',100,150,[])['roundtrip_notional'],2.5)

    def test_invalid_prices_rejected(self):
        with self.assertRaises(ValueError):leg_components('long',0,150,[])

    def test_equal_long_short_cash_and_turnover(self):
        legs=[leg_components(side,100,110,[(105,.01)]) for side in ['long']*5+['short']*5]
        result=basket_components(legs)
        self.assertAlmostEqual(result['gross'],0)
        self.assertAlmostEqual(result['funding_proxy'],0)
        self.assertAlmostEqual(result['net_proxy']['5'],-.00105)

    def test_missing_price_does_not_renormalize_survivors(self):
        legs=[leg_components('long',100,110,[])]*9+[None]
        self.assertEqual(basket_components(legs),dict(gross=None,funding_proxy=None,net_proxy={}))

    def test_missing_funding_preserves_gross_but_not_net(self):
        legs=[leg_components('long',100,110,[])]*9+[leg_components('short',100,110,None)]
        result=basket_components(legs)
        self.assertIsNotNone(result['gross'])
        self.assertIsNone(result['funding_proxy'])
        self.assertEqual(result['net_proxy'],{})

    def test_short_basket_not_silently_resized(self):
        self.assertIsNone(basket_components([leg_components('long',100,110,[])]*9)['gross'])

    def test_official_outcome_repairs_do_not_change_formation_contract(self):
        proof=dict(mismatching_points=21,mismatching_formation_points=0,
                   missing_parquet_formation_points=0,missing_official_formation_points=0)
        self.assertTrue(formation_source_ready(proof))
        proof['mismatching_formation_points']=1
        self.assertFalse(formation_source_ready(proof))
        proof['formation_repair_selection_equal']=True
        self.assertTrue(formation_source_ready(proof))
        proof['missing_official_formation_points']=1
        self.assertFalse(formation_source_ready(proof))


if __name__=='__main__':unittest.main()
