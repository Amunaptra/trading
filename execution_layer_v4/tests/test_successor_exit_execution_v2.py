import copy
import unittest

from execution_layer_v4.src.successor_exit_execution_v2 import exit_progress, target_request


def fixture(side='BUY'):
    entry=dict(symbol='ETHUSDT',side=side,executedQty='10',avgPrice='100',orderId=1)
    position=dict(symbol='ETHUSDT',positionSide='BOTH',positionAmt='10' if side=='BUY' else '-10',entryPrice='100')
    def order(identity, qty, status='FILLED', orig=None):
        return dict(orderId=identity,symbol='ETHUSDT',positionSide='BOTH',side='SELL' if side=='BUY' else 'BUY',
            reduceOnly=True,executedQty=str(qty),origQty=str(qty if orig is None else orig),status=status,updateTime=2000)
    return entry,position,order


class ExitExecutionTests(unittest.TestCase):
    def test_duplicate_client_id_is_not_a_protection_proof(self):
        from execution_layer_v4.protect_position_once import submit_protection_order
        from unittest.mock import Mock
        client=Mock();client.submit_algo_order.return_value=dict(ok=False,error=dict(code=-4116))
        result=submit_protection_order(client,dict(type='STOP_MARKET',stopPrice='100',reduceOnly=True))
        self.assertFalse(result['ok']);self.assertTrue(result['requires_reconcile'])
        client.submit_algo_order.assert_called_once();client.submit_order.assert_not_called()

    def test_actual_v4_transport_carries_limit_price_and_leaves_market_stop_unchanged(self):
        from execution_layer_v4.protect_position_once import algo_request,standard_conditional_request
        base=dict(symbol='ETHUSDT',side='BUY',reduceOnly=True,stopPrice='100.01',quantity='2',
            workingType='MARK_PRICE',newClientOrderId='v4tp1_ETHUSDT_abcdef')
        request=target_request(base,order_type='TAKE_PROFIT')
        for convert in (algo_request,standard_conditional_request):
            out=convert(request)
            self.assertEqual(out['price'],'100.01');self.assertEqual(out['timeInForce'],'GTC')
            self.assertEqual(out['reduceOnly'],'true');self.assertEqual(out['positionSide'],'BOTH')
            stop=convert(dict(base,type='STOP_MARKET',price='1',timeInForce='IOC'))
            self.assertNotIn('price',stop);self.assertNotIn('timeInForce',stop)

    def test_price_bound_preserves_original_request_for_both_sides(self):
        for side in ('BUY','SELL'):
            original=dict(type='TAKE_PROFIT_MARKET',side=side,reduceOnly=True,stopPrice='123.450',quantity='2')
            out=target_request(original,order_type='TAKE_PROFIT')
            self.assertEqual(out['price'],original['stopPrice']);self.assertEqual(out['timeInForce'],'GTC')
            self.assertEqual(original['type'],'TAKE_PROFIT_MARKET')
            self.assertEqual(target_request(out)['type'],'TAKE_PROFIT_MARKET')
            self.assertNotIn('price',target_request(out))

    def test_invalid_type_reduce_only_and_price_rejected(self):
        for changed in ({'type':'STOP_MARKET'},{'reduceOnly':False},{'closePosition':True},{'stopPrice':'NaN'},{'stopPrice':'0'}):
            original=dict(reduceOnly=True,stopPrice='100')
            original.update(changed)
            with self.assertRaises(ValueError):
                target_request(original,order_type=changed.get('type','TAKE_PROFIT'))

    def test_nonfill_does_not_release_position(self):
        for side in ('BUY','SELL'):
            e,p,o=fixture(side)
            out=exit_progress(entry=e,position=p,exits=[o(2,0,'NEW',10)],owned_order_ids={2},submitted_at_ms=1000)
            self.assertFalse(out['closure_ready']);self.assertEqual(out['remaining_quantity'],'10')

    def test_partial_exit_remaining_and_partial_then_stop_close(self):
        for side in ('BUY','SELL'):
            e,p,o=fixture(side);p['positionAmt']='6' if side=='BUY' else '-6'
            tp=o(2,4,'PARTIALLY_FILLED',10)
            out=exit_progress(entry=e,position=p,exits=[tp],owned_order_ids={2},submitted_at_ms=1000)
            self.assertTrue(out['partial_exit']);self.assertEqual(out['remaining_quantity'],'6')
            p['positionAmt']='0';tp['status']='CANCELED'
            out=exit_progress(entry=e,position=p,exits=[tp,o(3,6)],owned_order_ids={2,3},submitted_at_ms=1000)
            self.assertTrue(out['closure_ready']);self.assertEqual(out['exited_quantity'],'10')

    def test_flat_but_resting_child_not_closure_ready(self):
        e,p,o=fixture();p['positionAmt']='0'
        out=exit_progress(entry=e,position=p,exits=[o(2,4,'PARTIALLY_FILLED',10),o(3,6)],owned_order_ids={2,3},submitted_at_ms=1000)
        self.assertFalse(out['closure_ready']);self.assertEqual(out['pending_child_order_ids'],[2])

    def test_missing_duplicate_manual_reversal_overfill_and_entry_mismatch_fail_closed(self):
        e,p,o=fixture()
        good=o(2,4,'PARTIALLY_FILLED',10);p['positionAmt']='6'
        for kind in ('missing','duplicate','manual','reverse','overfill','entry','side','time','not_reduce'):
            pos=copy.deepcopy(p);orders=[copy.deepcopy(good)];owned={2}
            if kind=='missing':orders=[]
            elif kind=='duplicate':orders.append(copy.deepcopy(good))
            elif kind=='manual':owned={3}
            elif kind=='reverse':pos['positionAmt']='-6'
            elif kind=='overfill':orders[0]['executedQty']='11'
            elif kind=='entry':pos['entryPrice']='100.1'
            elif kind=='side':orders[0]['side']='BUY'
            elif kind=='time':orders[0]['updateTime']=999
            else:orders[0]['reduceOnly']=False
            with self.assertRaises(ValueError,msg=kind):
                exit_progress(entry=e,position=pos,exits=orders,owned_order_ids=owned,submitted_at_ms=1000)

    def test_restart_reconstructs_identical_progress_from_durable_evidence(self):
        e,p,o=fixture();p['positionAmt']='6';orders=[o(2,4,'PARTIALLY_FILLED',10)]
        args=dict(entry=e,position=p,exits=orders,owned_order_ids={2},submitted_at_ms=1000)
        self.assertEqual(exit_progress(**args),exit_progress(**copy.deepcopy(args)))


if __name__=='__main__':unittest.main()
