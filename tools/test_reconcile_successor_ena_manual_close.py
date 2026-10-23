from copy import deepcopy
import unittest
from tools import reconcile_successor_ena_manual_close as fix


def fixture():
    e=dict(orderId=fix.ENTRY,clientOrderId='entry',symbol='ENAUSDT',status='FILLED',side='BUY',
           executedQty='484',avgPrice='0.2058',updateTime=1001,time=1000)
    owner=dict(candidate_id=fix.CANDIDATE,symbol='ENAUSDT',entry_order=deepcopy(e),
               intent=dict(entry_order_id=fix.ENTRY,plan_hash=fix.PLAN+'abc'),execution_incident=dict(reason='external'))
    x=dict(orderId=fix.EXIT,clientOrderId=fix.CLIENT,symbol='ENAUSDT',positionSide='BOTH',
           status='FILLED',side='SELL',reduceOnly=True,executedQty='484',updateTime=2000)
    p=dict(symbol='ENAUSDT',positionSide='BOTH',positionAmt='0')
    t=[dict(orderId=o,side=s,qty='484',symbol='ENAUSDT',positionSide='BOTH',time=tm,id=i)
       for i,(o,s,tm) in enumerate(((fix.ENTRY,'BUY',1001),(fix.EXIT,'SELL',2000)))]
    return owner,e,x,p,t,[],[]


class ManualCloseTests(unittest.TestCase):
    def test_exact_manual_sequence_accepted(self):fix.validate(*fixture())
    def test_wrong_candidate_entry_or_incident_rejected(self):
        for key,value in [('candidate_id','other'),('symbol','BTCUSDT'),('execution_incident',None)]:
            a=fixture();a[0][key]=value
            with self.assertRaises(ValueError):fix.validate(*a)
    def test_wrong_manual_exit_identity_or_qty_rejected(self):
        for key,value in [('orderId',999),('clientOrderId','foreign'),('executedQty','483'),('reduceOnly',False),('side','BUY')]:
            a=fixture();a[2][key]=value
            with self.assertRaises(ValueError):fix.validate(*a)
    def test_nonflat_or_resting_orders_rejected(self):
        for index in (3,5,6):
            a=fixture()
            if index==3:a[3]['positionAmt']='1'
            else:a[index].append(dict(orderId=99))
            with self.assertRaises(ValueError):fix.validate(*a)
    def test_missing_duplicate_or_foreign_fill_rejected(self):
        for change in ('missing','duplicate','foreign'):
            a=fixture()
            if change=='missing':a[4].pop()
            elif change=='duplicate':a[4].append(deepcopy(a[4][0]))
            else:a[4].append(dict(orderId=999,time=3000,id=3))
            with self.assertRaises(ValueError):fix.validate(*a)


if __name__=='__main__':unittest.main()
