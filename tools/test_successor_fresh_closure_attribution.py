from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import unittest
from tools.analyze_successor_fresh_closure_attribution import attribute


class FreshAttributionTests(unittest.TestCase):
    def setUp(self):
        stage=Path('/tmp/successor_impulse_origin_20261010')
        folder=stage if stage.exists() else Path(__file__).resolve().parents[1]/'research_lab/reports'
        def read(n):return json.loads((folder/n).read_bytes())
        self.s=read('successor_current_loss_delta_20261012T0248_v1.json')
        self.b=read('successor_same_asof_risk_204_20261011_v2.json')
        self.p=read('successor_current_loss_delta_20261012T0105_v1.json')

    def test_six_all_sides_and_money_identity(self):
        r=attribute(self.s,self.b,self.p)
        self.assertEqual((r['fresh_count'],r['total_count']),(6,218))
        self.assertEqual(r['fresh_net'],'0.73023221')
        self.assertEqual(r['total_net'],'-39.86340121')
        self.assertEqual({x['side'] for x in r['rows']},{'long','short'})

    def test_prior_money_mutation_rejected(self):
        s=deepcopy(self.s)
        s['new_rows'][0]['net_pnl_usdt']='1'
        with self.assertRaises(ValueError):attribute(s,self.b,self.p)

    def test_exit_equivalent_not_claimed_authenticated(self):
        r=attribute(self.s,self.b,self.p)
        self.assertFalse(r['exchange_audited'])
        self.assertTrue(r['cash_implied_price_is_not_exchange_fill_evidence'])
        lsk=next(x for x in r['rows'] if x['symbol']=='LSKUSDT')
        self.assertEqual(Decimal(lsk['gross_r']),Decimal('-1'))

    def test_saved_exit_quantity_or_price_mismatch_rejected(self):
        cid='8f2985ebf66ea3e95c7478e435b0e2c44e824c1dc5c634cf4cb4f4667c1dbcd0'
        for key,value in (('executedQty','1'),('avgPrice','1')):
            s=deepcopy(self.s);s['new_owners'][cid]['exit_progress']['exit_orders'][0][key]=value
            with self.assertRaisesRegex(ValueError,'exit_'):attribute(s,self.b,self.p)


if __name__=='__main__':unittest.main()
