import copy
import unittest
from tools.deploy_exit_full_response_20261018 import protected_reload_boundary


class ReloadBoundaryTests(unittest.TestCase):
    def fixture(self):
        legs=[dict(algoId=i,clientAlgoId=str(i),symbol='ETHUSDT',algoStatus='NEW',reduceOnly=True,
            positionSide='BOTH',workingType='MARK_PRICE',side='SELL',quantity='2',triggerPrice=str(price),orderType=kind)
            for i,price,kind in ((1,90,'STOP_MARKET'),(2,120,'TAKE_PROFIT_MARKET'))]
        owner=dict(symbol='ETHUSDT',entry_order=dict(orderId=3,side='BUY',executedQty='2',avgPrice='100'),
                   verified_protection=copy.deepcopy(legs))
        snapshot=dict(read_complete=True,health=dict(position_risk=True,open_orders=True,open_algo_orders=True),
            positions=[dict(symbol='ETHUSDT',positionSide='BOTH',positionAmt='2',entryPrice='100')],open_orders=legs)
        return [('cid','FILLED',owner)],snapshot

    def test_flat_and_protected_preserved(self):
        rows,snap=self.fixture();self.assertEqual(protected_reload_boundary(rows,snap)[0]['algo_ids'],[1,2])
        snap.update(positions=[],open_orders=[]);self.assertEqual(protected_reload_boundary([],snap),[])

    def test_uncertain_send_or_stop_move_rejected(self):
        for state in ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN'):
            rows,snap=self.fixture()
            with self.assertRaises(ValueError):protected_reload_boundary([('cid',state,rows[0][2])],snap)
        rows,snap=self.fixture();rows[0][2]['pending_stop_move']={'state':'SUBMITTING'}
        with self.assertRaises(ValueError):protected_reload_boundary(rows,snap)

    def test_missing_foreign_or_changed_protection_rejected(self):
        for mode in ('missing','foreign','quantity','trigger','incomplete','position'):
            rows,snap=self.fixture()
            if mode=='missing':snap['open_orders'].pop()
            if mode=='foreign':snap['open_orders'][0]['clientAlgoId']='external'
            if mode=='quantity':snap['open_orders'][0]['quantity']='1'
            if mode=='trigger':snap['open_orders'][0]['triggerPrice']='89'
            if mode=='incomplete':snap['health']['position_risk']=False
            if mode=='position':snap['positions'][0]['positionAmt']='1'
            with self.assertRaises(ValueError):protected_reload_boundary(rows,snap)


if __name__=='__main__':unittest.main()
