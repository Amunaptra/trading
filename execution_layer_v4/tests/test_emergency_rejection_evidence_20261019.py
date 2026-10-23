"""Regressions for the two defects reproduced before this repair; no network."""
import unittest
from unittest.mock import Mock
from execution_layer_v4.tests import test_successor_exit_race_v2 as race_fixtures


class EmergencyRejectionEvidenceTests(unittest.TestCase):
    def test_market_stop_open_list_absence_never_reposts_known_triggering_algo(self):
        from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
        from execution_layer_v4.tests.test_successor_v4_intent_v2 import verified_fixture
        from execution_layer_v4.src.successor_v4_intent_v2 import build_verified_fill_intent
        from execution_layer_v4.protect_position_once import protection_plan, algo_request
        args = verified_fixture()
        intent = build_verified_fill_intent(**args)['intent']
        plan = protection_plan(intent, {})
        target = dict(plan['take_profit_1'], quantity=intent['quantity'], workingType='MARK_PRICE')
        target = dict(algo_request(target), algoId=2, orderType=target['type'], algoStatus='NEW')
        gateway = DemoGateway.__new__(DemoGateway)
        gateway.settings = {}; gateway.symbol_ticks = {intent['symbol']:'0.01'}
        gateway.client = Mock()
        gateway.client.open_algo_orders.return_value = dict(ok=True, data=[target])
        gateway.client.submit_algo_order.return_value = dict(ok=False, http_status=400,
            error=dict(code=-2021, msg='Order would immediately trigger.'))
        # The original stop is queryable but no longer appears in open lists.
        gateway.client.demo_get.return_value = dict(ok=True, data=dict(algoStatus='TRIGGERING',
            symbol=intent['symbol'],actualOrderId='', clientAlgoId=plan['stop_loss']['newClientOrderId']))
        result = gateway.ensure_protection(intent, args['position'])
        self.assertFalse(result['verified'])
        self.assertEqual(result['missing_leg'], 'STOP_MARKET')
        gateway.client.submit_algo_order.assert_not_called()
        gateway.client.demo_get.assert_called_once()
        self.assertEqual(result['original_algo_state'],'TRIGGERING')

    def test_definitive_rejection_response_retained_and_claim_stays_consumed(self):
        for side in ('BUY', 'SELL'):
            gateway, entry, live, witness, _, _ = race_fixtures.ExitRaceTests().case(side)
            claim = Mock(side_effect=[True, False])
            gateway.client.submit_order.return_value = dict(ok=False, http_status=400,
                error=dict(code=-2022, msg='ReduceOnly Order is rejected.'))
            first = gateway.emergency_close(entry, live, exit_evidence=witness, claim_submit=claim)
            second = gateway.emergency_close(entry, live, exit_evidence=witness, claim_submit=claim)
            self.assertFalse(first['verified']);self.assertFalse(second['verified'])
            self.assertEqual(first['submit_response']['error']['code'],-2022)
            self.assertTrue(first['attempted'])
            self.assertNotIn('attempted',second)
            self.assertEqual(gateway.client.submit_order.call_count, 1)
            # No claim reset or second POST is proposed; a genuine unknown ACK
            # must never be treated as a definitive rejected order.


if __name__ == '__main__':
    import sys
    def deny_network(event, args):
        if event in ('socket.connect', 'socket.getaddrinfo'):
            raise RuntimeError('diagnostic_test_network_denied')
    sys.addaudithook(deny_network)
    unittest.main()
