from copy import deepcopy
import json
import os
from pathlib import Path
import unittest
from tools.collect_successor_same_second_public import validate
from tools.analyze_successor_same_second_public import analyze


class EndpointTests(unittest.TestCase):
    def trade(self,identity=1,time=1000,price='100'):
        return dict(a=identity,T=time,p=price,q='1')

    def test_empty_is_unknown_not_zero_price(self):
        self.assertEqual(validate([],1000),'EMPTY_UNKNOWN')

    def test_saturated_bucket_not_silently_complete(self):
        self.assertEqual(validate([self.trade(i) for i in range(1000)],1000),'SATURATED_UNKNOWN')

    def test_duplicate_ids_rejected(self):
        with self.assertRaisesRegex(ValueError,'aggregate_order_unique'):
            validate([self.trade(),self.trade()],1000)

    def test_future_and_zero_price_rejected(self):
        with self.assertRaisesRegex(ValueError,'aggregate_clock_identity'):
            validate([self.trade(time=2000)],1000)
        with self.assertRaisesRegex(ValueError,'aggregate_positive_finite'):
            validate([self.trade(price='0')],1000)


class WholeSecondCohortTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base=Path(__file__).resolve().parents[1]
        folder=Path(os.environ.get('SUCCESSOR_CLOCK_DATA',str(base/'data_lake/research/successor_same_clock_public_20261016_local')))
        reports=Path(os.environ.get('SUCCESSOR_CLOCK_REPORTS',str(base/'research_lab/reports')))
        cls.seconds=json.loads((folder/'seconds_observations_v1.json').read_bytes())
        cls.minutes=json.loads((folder/'observations_v1.json').read_bytes())
        cls.snapshot=json.loads((reports/'successor_current_loss_delta_20261016T1350_v1.json').read_bytes())
        cls.cohort=json.loads((reports/'successor_fresh_closure_attribution_20261016T1350_v2.json').read_bytes())

    def test_unknown_cases_not_removed(self):
        result=analyze(self.seconds,self.minutes,self.snapshot,self.cohort)
        self.assertEqual(len(result['rows']),28)
        self.assertEqual(result['groups']['ALL']['known']+result['groups']['ALL']['unknown'],28)
        self.assertTrue(any(r['quality']=='UNKNOWN_ENDPOINT_PRICE' for r in result['rows']))

    def test_missing_endpoint_cannot_become_a_trade(self):
        seconds=deepcopy(self.seconds);seconds['rows'].pop();seconds['expected_endpoints']-=1
        with self.assertRaisesRegex(ValueError,'missing_declared_endpoint'):
            analyze(seconds,self.minutes,self.snapshot,self.cohort)
