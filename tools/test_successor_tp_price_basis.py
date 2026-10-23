import unittest
from copy import deepcopy
from tools.audit_successor_tp_price_basis import verify


class ExactTPTests(unittest.TestCase):
    def fixture(self):
        a=dict(algoId=1,clientAlgoId='tp',symbol='X',side='SELL',orderType='TAKE_PROFIT_MARKET',workingType='MARK_PRICE',triggerPrice='120',quantity='2')
        e=dict(orderId=2,clientOrderId='tp',symbol='X',side='SELL',status='FILLED',type='MARKET',reduceOnly=True,avgPrice='111',executedQty='2',updateTime=200)
        actual=dict(a,actualOrderId='2',triggerTime=100)
        t=[dict(id=3,orderId=2,symbol='X',side='SELL',qty='2',price='111')]
        return a,e,actual,deepcopy(e),t

    def test_exact_link_and_price(self):
        r=verify(*self.fixture());self.assertTrue(r['passed']);self.assertTrue(r['actual_algo_exit_link_proven']);self.assertEqual(r['trigger_to_order_update_ms'],100)

    def test_wrong_link_not_accepted(self):
        x=self.fixture();x[2]['actualOrderId']='99'
        self.assertIn('algo_exit_link_mismatch',verify(*x)['errors'])

    def test_missing_link_not_invented(self):
        x=self.fixture();x[2]['actualOrderId']=''
        self.assertFalse(verify(*x)['actual_algo_exit_link_proven'])

    def test_missing_fill_not_full_exit(self):
        x=self.fixture();x[4][0]['qty']='1'
        self.assertIn('full_exit_fills_missing',verify(*x)['errors'])

    def test_changed_trigger_fails(self):
        x=self.fixture();x[2]['triggerPrice']='119'
        self.assertIn('algo_triggerPrice_mismatch',verify(*x)['errors'])

    def test_duplicate_fills_fail(self):
        x=self.fixture();x[4].append(deepcopy(x[4][0]))
        self.assertIn('duplicate_trade_id',verify(*x)['errors'])


if __name__=='__main__':unittest.main()
