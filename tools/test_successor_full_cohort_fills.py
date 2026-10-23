import copy
import unittest
from tools.audit_successor_full_cohort_fills import compare


class FillTests(unittest.TestCase):
    def fixture(self):
        entry=dict(orderId=1,clientOrderId='entry',side='BUY',executedQty='2')
        exit=dict(orderId=2,clientOrderId='v4stop_exit',side='SELL',executedQty='2')
        owner=dict(entry_order=entry,exit_orders=[exit])
        row=dict(successor_candidate_id='candidate',symbol='TESTUSDT',side='long',outcome='stop',
                 realized_pnl_usdt='-1',commission_usdt='.02',net_pnl_usdt='-1.02')
        responses={}
        for order in (entry,exit):
            oid=order['orderId']
            responses[str(oid)]=dict(order=dict(order,symbol='TESTUSDT',status='FILLED',positionSide='BOTH',reduceOnly=oid==2),
                trades=[dict(orderId=oid,symbol='TESTUSDT',side=order['side'],positionSide='BOTH',id=oid,
                             qty='2',commissionAsset='USDT',commission='.01',realizedPnl='-1' if oid==2 else '0')])
        return row,owner,responses

    def test_full_owned_stop_and_real_zero_fee(self):
        r,o,x=self.fixture();self.assertTrue(compare(r,o,x)['passed'])
        for pair in x.values():pair['trades'][0]['commission']='0'
        r.update(commission_usdt='0',net_pnl_usdt='-1')
        self.assertTrue(compare(r,o,x)['passed'])

    def test_wrong_order_or_hedge_side_rejected(self):
        for field,value in (('clientOrderId','manual_exit'),('positionSide','LONG'),('reduceOnly',False)):
            r,o,x=self.fixture();x['2']['order'][field]=value
            self.assertFalse(compare(r,o,x)['passed'])

    def test_partial_duplicate_and_fee_mismatch_rejected(self):
        r,o,x=self.fixture();x['2']['trades'][0]['qty']='1'
        self.assertFalse(compare(r,o,x)['passed'])
        r,o,x=self.fixture();x['2']['trades'].append(copy.deepcopy(x['2']['trades'][0]))
        self.assertFalse(compare(r,o,x)['passed'])
        r,o,x=self.fixture();r['commission_usdt']='0'
        self.assertFalse(compare(r,o,x)['passed'])

    def test_missing_response_is_unknown_not_proven_loss(self):
        r,o,x=self.fixture();x['2']['order']=None
        self.assertFalse(compare(r,o,x)['passed'])
        self.assertIn('exact_response_unavailable:2',compare(r,o,x)['errors'])


if __name__=='__main__':unittest.main()
