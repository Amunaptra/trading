"""Deterministic exchange-race model using the installed gateway implementation.

No network: these tests prove code paths, not Binance execution acceptance.
Stop fills are injected between authenticated position read and reduceOnly POST.
"""
from copy import deepcopy
from decimal import Decimal
import unittest
from unittest.mock import Mock

from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
from execution_layer_v4.src.successor_exit_execution_v2 import exit_progress


class ExitRaceTests(unittest.TestCase):
    def case(self, side):
        sign=1 if side=='BUY' else -1
        entry=dict(symbol='ETHUSDT',positionSide='BOTH',side=side,executedQty='10',
                   avgPrice='100',orderId=1,time=1000)
        live=dict(symbol='ETHUSDT',positionSide='BOTH',positionAmt=str(sign*6),entryPrice='100')
        gateway=DemoGateway.__new__(DemoGateway)
        gateway.client=Mock()
        gateway.position=lambda symbol:deepcopy(live)
        gateway.lookup=Mock(return_value=dict(status='NOT_FOUND'))
        claim=Mock(return_value=True)
        def order(oid,qty,status='FILLED',original=None):
            return dict(orderId=oid,clientOrderId='sv2exit_1' if oid==3 else 'owned-stop',
                symbol='ETHUSDT',positionSide='BOTH',side='SELL' if sign==1 else 'BUY',
                reduceOnly=True,status=status,executedQty=str(qty),
                origQty=str(qty if original is None else original),updateTime=2000)
        prior=order(2,4)
        witness=dict(orders=[prior],owned_order_ids=[2])
        return gateway,entry,live,witness,claim,order

    def test_stop_wins_before_authentication_no_claim_or_exit(self):
        for side in ('BUY','SELL'):
            gateway,entry,live,witness,claim,order=self.case(side)
            live['positionAmt']='0'
            result=gateway.emergency_close(entry,live,claim_submit=claim)
            self.assertFalse(result['verified'])
            claim.assert_not_called();gateway.client.submit_order.assert_not_called()

    def test_stop_wins_between_authentication_and_submit_no_second_attempt(self):
        for side in ('BUY','SELL'):
            gateway,entry,live,witness,claim,order=self.case(side)
            def submit(request):
                self.assertEqual(request['quantity'],'6')
                self.assertEqual(request['reduceOnly'],'true')
                self.assertEqual(request['newClientOrderId'],'sv2exit_1')
                live['positionAmt']='0'
                return dict(ok=False,error=dict(code=-2022))
            gateway.client.submit_order.side_effect=submit
            result=gateway.emergency_close(entry,live,exit_evidence=witness,claim_submit=claim)
            self.assertFalse(result['verified'])
            # Next recovery observes flatness; a rejection is never a retry grant.
            again=gateway.emergency_close(entry,live,claim_submit=claim)
            self.assertFalse(again['verified'])
            self.assertEqual(gateway.client.submit_order.call_count,1)
            self.assertEqual(claim.call_count,1)
            fresh=dict(orders=witness['orders']+[order(4,6)],owned_order_ids=[2,4])
            self.assertTrue(exit_progress(entry=entry,position=live,exits=fresh['orders'],
                owned_order_ids=fresh['owned_order_ids'],submitted_at_ms=1000)['closure_ready'])

    def test_stop_partial_then_market_remainder_requires_fresh_full_evidence(self):
        for side in ('BUY','SELL'):
            gateway,entry,live,witness,claim,order=self.case(side)
            short_exit=order(3,3,'EXPIRED',6)
            responses=iter([dict(status='NOT_FOUND'),dict(status='FOUND',order=short_exit)])
            gateway.lookup.side_effect=lambda request:next(responses)
            def submit(request):
                # Stop consumed3after the read. reduceOnly limits the remaining
                # fill; a terminal partial market order is NOT FILLED proof.
                self.assertEqual(request['quantity'],'6')
                self.assertEqual(request['reduceOnly'],'true')
                live['positionAmt']='0'
                return dict(ok=True,data=short_exit)
            gateway.client.submit_order.side_effect=submit
            result=gateway.emergency_close(entry,live,exit_evidence=witness,claim_submit=claim)
            self.assertFalse(result['verified'])
            with self.assertRaisesRegex(ValueError,'quantity_not_conserved'):
                exit_progress(entry=entry,position=live,exits=witness['orders']+[short_exit],
                              owned_order_ids=[2,3],submitted_at_ms=1000)
            full=witness['orders']+[order(4,3),short_exit]
            self.assertTrue(exit_progress(entry=entry,position=live,exits=full,
                owned_order_ids=[2,3,4],submitted_at_ms=1000)['closure_ready'])
            gateway.emergency_close(entry,live,claim_submit=claim)
            self.assertEqual(gateway.client.submit_order.call_count,1)

    def test_lost_exit_ack_does_not_authorize_another_post_when_flat(self):
        for side in ('BUY','SELL'):
            gateway,entry,live,witness,claim,order=self.case(side)
            def committed_without_ack(request):
                self.assertEqual(request['reduceOnly'],'true')
                live['positionAmt']='0'
                raise OSError('injected_ack_loss')
            gateway.client.submit_order.side_effect=committed_without_ack
            result=gateway.emergency_close(entry,live,exit_evidence=witness,claim_submit=claim)
            self.assertFalse(result['verified'])
            self.assertTrue(result['attempted'])
            self.assertEqual(result['submit_response']['http_status'],None)
            gateway.emergency_close(entry,live,claim_submit=claim)
            self.assertEqual(gateway.client.submit_order.call_count,1)
            self.assertEqual(claim.call_count,1)

    def test_stale_partial_witness_cannot_authorize_exit_write(self):
        for side in ('BUY','SELL'):
            gateway,entry,live,witness,claim,order=self.case(side)
            live['positionAmt']=str(Decimal(live['positionAmt'])/2)
            with self.assertRaisesRegex(ValueError,'quantity_not_conserved'):
                gateway.emergency_close(entry,live,exit_evidence=witness,claim_submit=claim)
            claim.assert_not_called();gateway.client.submit_order.assert_not_called()


if __name__=='__main__':
    unittest.main()
