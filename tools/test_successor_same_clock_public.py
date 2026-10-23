from decimal import Decimal as D
from copy import deepcopy
import json
import os
from pathlib import Path
import unittest
from tools.analyze_successor_same_clock_public import gross_bounds,analyze
from tools.collect_successor_same_clock_public import validate


class SameClockTests(unittest.TestCase):
    def bar(self,time=0,low='90',high='110'):
        return [time,'100',high,low,'100','1',time+59999]

    def test_long_bounds_charge_actual_quantity(self):
        entry=self.bar();exit=self.bar(60000,'95','120')
        self.assertEqual(gross_bounds('long','2',entry,[('2',exit)]),(D('-30'),D('60')))

    def test_short_bounds_mirror(self):
        entry=self.bar();exit=self.bar(60000,'95','120')
        self.assertEqual(gross_bounds('short','2',entry,[('2',exit)]),(D('-60'),D('30')))

    def test_same_minute_does_not_invent_a_sequence(self):
        b=self.bar()
        self.assertEqual(gross_bounds('long','2',b,[('2',b)]),(D('-40'),D('40')))

    def test_partial_exits_use_each_quantity(self):
        entry=self.bar();first=self.bar(60000,'95','120');second=self.bar(120000,'100','105')
        self.assertEqual(gross_bounds('long','3',entry,[('1',first),('2',second)]),(D('-35'),D('60')))

    def test_missing_exit_quantity_cannot_appear_flat(self):
        with self.assertRaisesRegex(ValueError,'side_quantity_conservation'):
            gross_bounds('long','2',self.bar(),[('1',self.bar())])

    def test_missing_price_minute_rejected(self):
        with self.assertRaisesRegex(ValueError,'missing_minute_grid'):
            validate([self.bar()],0,119999)

    def test_duplicate_and_nonfinite_prices_rejected(self):
        with self.assertRaisesRegex(ValueError,'minute_clock_unique'):
            validate([self.bar(),self.bar()],0,59999)
        b=self.bar();b[2]='NaN'
        with self.assertRaisesRegex(ValueError,'finite_ohlc'):
            validate([b],0,59999)


class FullCohortTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base=Path(__file__).resolve().parents[1]
        data=Path(os.environ.get('SUCCESSOR_CLOCK_OBSERVATIONS',str(base/'data_lake/research/successor_same_clock_public_20261016_local/observations_v1.json')))
        reports=Path(os.environ.get('SUCCESSOR_CLOCK_REPORTS',str(base/'research_lab/reports')))
        cls.o=json.loads(data.read_bytes())
        cls.s=json.loads((reports/'successor_current_loss_delta_20261016T1350_v1.json').read_bytes())
        cls.c=json.loads((reports/'successor_fresh_closure_attribution_20261016T1350_v2.json').read_bytes())

    def test_all28_no_outcome_dropped(self):
        result=analyze(self.o,self.s,self.c)
        self.assertEqual(result['count'],28)
        self.assertEqual(result['groups']['stop']['n'],16)
        self.assertEqual(result['groups']['ALL']['range_positions'],{'WITHIN_PUBLIC_OUTER_RANGE':27,'ABOVE_PUBLIC_OUTER_RANGE':1})

    def test_mismatched_actual_clock_rejected(self):
        o=deepcopy(self.o);o['rows'][0]['start_ms']-=60000
        with self.assertRaisesRegex(ValueError,'actual_clock_window'):
            analyze(o,self.s,self.c)


if __name__=='__main__':
    unittest.main()
