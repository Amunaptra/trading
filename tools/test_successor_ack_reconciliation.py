"""ACK experiment prerequisites only; no live gateway/transport change.

Exercise the current durable dispatcher with deliberately non-final replies.
Passing is not latency or Binance ACK acceptance evidence.
"""
import unittest

from execution_layer_v4.tests.test_successor_dispatch_v2 import DispatcherTests


class AckReconciliationTests(unittest.TestCase):
    def case(self):
        return DispatcherTests.setup_case(self)

    def ack(self, gateway):
        def send(request):
            gateway.sends += 1
            gateway.found = True
            # No status, quantity or price: ACK must not grant fill authority.
            return dict(ok=True, data=dict(orderId=42))
        gateway.submit_entry = send

    def test_minimal_ack_requires_exact_lookup_and_protection(self):
        _, ledger, owner, gateway, _, dispatcher = self.case()
        self.ack(gateway)
        lookups=[]; original=gateway.lookup
        def lookup(request):
            lookups.append(dict(request)); return original(request)
        gateway.lookup=lookup
        self.assertEqual(dispatcher.dispatch_reserved(owner)['status'], 'PROTECTED_OPEN')
        self.assertEqual(gateway.sends, 1)
        self.assertEqual(len(lookups), 2)
        self.assertTrue(ledger.active()[0]['verified_protection'])

    def test_ack_then_unknown_never_becomes_fill_or_second_post(self):
        _, ledger, owner, gateway, _, dispatcher = self.case()
        def send(request):
            gateway.sends+=1; gateway.unknown=True
            return dict(ok=True, data=dict(orderId=42, executedQty='999'))
        gateway.submit_entry=send
        self.assertEqual(dispatcher.dispatch_reserved(owner)['status'], 'OUTCOME_UNKNOWN_NO_RESUBMIT')
        self.assertEqual(dispatcher.recover(ledger.active()[0])['status'], 'OUTCOME_UNKNOWN_NO_RESUBMIT')
        self.assertEqual(gateway.sends, 1)
        self.assertFalse(ledger.active()[0].get('intent'))

    def test_nonterminal_zero_is_cancelled_and_reconciled_without_protection(self):
        _, ledger, owner, gateway, _, dispatcher = self.case()
        self.ack(gateway); gateway.order.update(status='NEW', executedQty='0')
        def cancel(request):
            gateway.cancelled=True; gateway.order['status']='CANCELED'
        gateway.cancel_entry=cancel
        def protection(*args):
            self.fail('zero fill cannot install protection')
        gateway.ensure_protection=protection
        result=dispatcher.dispatch_reserved(owner)
        self.assertNotEqual(result['status'], 'PROTECTED_OPEN')
        self.assertTrue(gateway.cancelled); self.assertEqual(gateway.sends, 1)
        self.assertFalse(ledger.active())

    def test_nonterminal_partial_ack_protects_only_exact_partial_fill(self):
        _, ledger, owner, gateway, _, dispatcher = self.case()
        self.ack(gateway)
        gateway.order.update(status='PARTIALLY_FILLED', executedQty='0.1')
        gateway.pos['positionAmt']='0.1'
        def cancel(request):
            gateway.cancelled=True; gateway.order['status']='CANCELED'
        gateway.cancel_entry=cancel
        self.assertEqual(dispatcher.dispatch_reserved(owner)['status'], 'PROTECTED_OPEN')
        self.assertTrue(gateway.cancelled); self.assertEqual(gateway.sends, 1)
        self.assertEqual(ledger.active()[0]['intent']['quantity'], '0.1')

    def test_lost_ack_retains_one_post_and_exact_fill_recovery(self):
        _, ledger, owner, gateway, _, dispatcher = self.case()
        gateway.timeout=True
        self.assertEqual(dispatcher.dispatch_reserved(owner)['status'], 'PROTECTED_OPEN')
        self.assertEqual(dispatcher.recover(ledger.active()[0])['status'], 'PROTECTED_OPEN')
        self.assertEqual(gateway.sends, 1)


if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(AckReconciliationTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() and result.testsRun==5 and not result.skipped else 1)
