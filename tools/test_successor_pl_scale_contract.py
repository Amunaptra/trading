from pathlib import Path
import os
import unittest
from tools.probe_successor_pl_scale_contract import load_functions, probe


class NativeScaleTests(unittest.TestCase):
    def test_fixed_notional_symmetric_r_geometry(self):
        source=Path(os.environ.get('SUCCESSOR_PL_TEST_SOURCE') or Path(__file__).resolve().parents[1]/'tmp/successor_exit_fee_contract/profit_lock_mirror_once.py')
        ns=load_functions(source)
        cfg={'usdt_profit_lock':{'enabled':True,'primary':True,'require_min_unrealized_r':False}}
        rows=probe(ns,{'profit_lock_mirror':cfg})
        self.assertEqual(len(rows),8)
        for row in rows:
            self.assertEqual(row['notional_usdt'],'100')
            self.assertEqual(row['hard_locked_r'],'0.75')
        for i in range(4):
            self.assertEqual(rows[i]['usdt_locked_r'],rows[i+4]['usdt_locked_r'])
        self.assertEqual([r['usdt_locked_r'] for r in rows[:4]],[None,'0.75','0.625','0.50'])

if __name__=='__main__':unittest.main()
