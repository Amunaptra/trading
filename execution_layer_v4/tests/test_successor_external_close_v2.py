from copy import deepcopy
import unittest
from execution_layer_v4.src.successor_external_close_v2 import validate_external_close

def fixture(side='long'):
    candidate='a'*64;entry_side='BUY' if side=='long' else 'SELL'
    e=dict(symbol='TESTUSDT',orderId=1,clientOrderId='csv2_'+candidate[:30],status='FILLED',
        executedQty='10',avgPrice='2',side=entry_side,positionSide='BOTH',time=1000,updateTime=1001)
    x=dict(symbol='TESTUSDT',orderId=2,clientOrderId='external123',status='FILLED',
        executedQty='10',side='SELL' if side=='long' else 'BUY',positionSide='BOTH',reduceOnly=True,updateTime=2000)
    r=dict(candidate_id=candidate,symbol='TESTUSDT',plan_hash='plan',entry_order=deepcopy(e),
        intent=dict(entry_order_id=1,side=side,quantity='10',plan_hash='plan'),
        recovery_failure=dict(stage='VERIFY_CONSERVED_OWNED_EXITS',reason='successor_exit_quantity_not_conserved'))
    return dict(reservation=r,state='FILLED',entry=e,exit_order=x,
        position=dict(symbol='TESTUSDT',positionSide='BOTH',positionAmt='0'),
        trades=[dict(id=i,orderId=o['orderId'],symbol='TESTUSDT',side=o['side'],positionSide='BOTH',qty='10',time=t)
                for i,o,t in [(1,e,1001),(2,x,2000)]],normal_orders=[],algo_orders=[],owned_exit_ids=[],
        observed_at_ms=3000,now_ms=3001,window_start_ms=1000,window_end_ms=3000)

class ExternalCloseTests(unittest.TestCase):
    def test_both_sides_external_never_natural_or_manual_claim(self):
        for side in ['long','short']:
            out=validate_external_close(**fixture(side))
            self.assertFalse(out['owned_exit']);self.assertFalse(out['strategy_evaluation_eligible'])
            self.assertFalse(out['operator_manual_action_confirmed'])

    def test_wrong_owner_incident_or_state_rejected(self):
        for mode in ['state','incident','plan','entry']:
            a=fixture()
            if mode=='state':a['state']='CLOSED'
            elif mode=='incident':a['reservation']['recovery_failure']={}
            elif mode=='plan':a['reservation']['plan_hash']='other'
            else:a['reservation']['intent']['entry_order_id']=99
            with self.subTest(mode=mode),self.assertRaises(ValueError):validate_external_close(**a)

    def test_stale_or_unbounded_window_rejected(self):
        for key,value in [('now_ms',13001),('now_ms',2999),('window_start_ms',999),('window_end_ms',3001)]:
            a=fixture();a[key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):validate_external_close(**a)

    def test_entry_mismatch_rejected(self):
        for key,value in [('orderId',99),('avgPrice','3'),('executedQty','9'),('side','SELL'),('positionSide','LONG')]:
            a=fixture();a['entry'][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):validate_external_close(**a)

    def test_owned_or_unsafe_exit_rejected(self):
        for key,value in [('clientOrderId','v4pl_123'),('clientOrderId',''),('reduceOnly',False),
                          ('executedQty','9'),('side','BUY'),('status','PARTIALLY_FILLED'),('updateTime',999)]:
            a=fixture();a['exit_order'][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):validate_external_close(**a)
        a=fixture();a['owned_exit_ids']=[2]
        with self.assertRaises(ValueError):validate_external_close(**a)

    def test_nonflat_or_resting_order_rejected(self):
        for kind in ['position','normal_orders','algo_orders']:
            a=fixture()
            if kind=='position':a[kind]['positionAmt']='1'
            else:a[kind]=[dict(orderId=99)]
            with self.subTest(kind=kind),self.assertRaises(ValueError):validate_external_close(**a)

    def test_missing_duplicate_foreign_or_future_trade_rejected(self):
        for kind in ['missing','duplicate','foreign','future','bound']:
            a=fixture()
            if kind=='missing':a['trades'].pop()
            elif kind=='duplicate':a['trades'].append(deepcopy(a['trades'][0]))
            elif kind=='foreign':a['trades'].append(dict(a['trades'][0],id=99,orderId=99))
            elif kind=='future':a['trades'][1]['time']=3001
            else:a['trades']*=500
            with self.subTest(kind=kind),self.assertRaises(ValueError):validate_external_close(**a)

    def test_partial_fills_aggregate_without_claiming_partial_closure(self):
        a=fixture();a['trades'][1]['qty']='4'
        a['trades'].append(dict(a['trades'][1],id=3,qty='6'))
        self.assertEqual(validate_external_close(**a)['quantity'],'10')

    def test_nonfinite_quantities_rejected(self):
        for key in ['position','entry','exit_order']:
            a=fixture();a[key]['positionAmt' if key=='position' else 'executedQty']='NaN'
            with self.subTest(key=key),self.assertRaises(ValueError):validate_external_close(**a)

if __name__=='__main__':unittest.main()
