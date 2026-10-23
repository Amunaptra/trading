from copy import deepcopy
import json
from pathlib import Path
import unittest
from tools.reconcile_successor_fresh_mark_algo import analyze


class FreshMarkAlgoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stage=Path('/tmp/successor_impulse_origin_20261010');base=stage if stage.exists() else Path(__file__).resolve().parents[1]/'research_lab/reports'
        def read(n):return json.loads((base/n).read_bytes())
        cls.p=read('successor_fresh_public_path_20261012_v3.json');cls.m=read('successor_fresh_demo_mark_20261012_v1.json')
        cls.a=read('successor_fresh_algo_audit_20261012_v1.json');cls.c=read('successor_fresh_six_cohort_20261012_v1.json')

    def test_initial_stops_and_profit_lock_not_conflated(self):
        r=analyze(self.p,self.m,self.a,self.c)
        self.assertEqual(r['denominator'],6)
        for x in r['rows']:
            self.assertEqual(x['closing_stop_was_original'],x['outcome']=='stop')
            self.assertTrue(x['trigger_minute_ohlc_compatible'])
            self.assertTrue(x['mark_tick_price_at_trigger_unavailable'])

    def test_wrong_child_qty_or_price_basis_rejected(self):
        for key,value in (('actualOrderId','wrong'),('actualQty','1'),('workingType','CONTRACT_PRICE')):
            a=deepcopy(self.a);a['rows'][0]['algo'][key]=value
            with self.assertRaises(ValueError):analyze(self.p,self.m,a,self.c)

    def test_missing_grid_or_public_variant_not_chosen(self):
        m=deepcopy(self.m);m['rows'][0]['complete_grid']=False
        with self.assertRaises(ValueError):analyze(self.p,m,self.a,self.c)
        p=deepcopy(self.p);row=p['rows'][0];key=next(k for k in row['public_bar_variants'] if row['entry_ms']<int(k)<=row['exit_ms'])
        row['public_bar_variants'][key].append(dict(row['public_bar_variants'][key][0],close='1'))
        with self.assertRaisesRegex(ValueError,'conflict'):analyze(p,self.m,self.a,self.c)
