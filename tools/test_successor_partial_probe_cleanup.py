"""Test-tool cleanup contract; mocks are not actual partial-fill acceptance."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from tools.test_successor_full_universe_demo import cleanup_owned_test


class PartialCleanupTests(unittest.TestCase):
    def case(self, amount='6'):
        row = dict(candidate_id='test', state='FILLED', symbol='ETHUSDT',
                   signal_plan=dict(synthetic_test=True),
                   entry_order=dict(executedQty='10'), verified_protection=[dict(algoId=1)])
        position = dict(symbol='ETHUSDT', positionAmt=amount)
        flat = dict(position, positionAmt='0')
        ledger = Mock()
        ledger.active.return_value = [row]
        ledger.save_exit_progress.return_value = row
        gateway = Mock()
        gateway.position.side_effect = [position, flat]
        witness = dict(orders=[dict(orderId=91)], owned_order_ids=[91])
        gateway.owned_exit_evidence.return_value = witness
        gateway.emergency_close.return_value = dict(verified=True)
        gateway.cleanup_owned_protection.return_value = dict(orders=[dict(orderId=91), dict(orderId=92)])
        instance = SimpleNamespace(full_test_plan=dict(candidate_id='test'), ledger=ledger, gateway=gateway)
        return instance, row, witness

    def test_partial_close_supplies_owned_evidence_and_aggregated_cleanup(self):
        instance, row, witness = self.case()
        result = cleanup_owned_test(instance)
        self.assertEqual(result['status'], 'OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED')
        self.assertTrue(result['partial_exit_recovery'])
        self.assertIs(instance.gateway.emergency_close.call_args.kwargs['exit_evidence'], witness)
        self.assertTrue(instance.ledger.save_closure.call_args.kwargs['exit_evidence']['cleanup_verified'])
        instance.gateway.client.cancel_algo_order.assert_not_called()

    def test_already_flat_partial_closure_sends_no_market_exit(self):
        instance, row, witness = self.case('0')
        row['exit_progress'] = dict(partial_exit=True)
        cleanup_owned_test(instance)
        instance.gateway.emergency_close.assert_not_called()
        instance.gateway.cleanup_owned_protection.assert_called_once_with(row)

    def test_ordinary_full_flat_close_keeps_existing_path(self):
        instance, row, witness = self.case('0')
        instance.gateway.find_exit.return_value = dict(orderId=92, status='FILLED')
        instance.gateway.client.open_algo_orders.return_value = dict(ok=True, data=[])
        result = cleanup_owned_test(instance)
        self.assertEqual(result['status'], 'OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED')
        instance.gateway.owned_exit_evidence.assert_not_called()
        instance.gateway.emergency_close.assert_not_called()

    def test_manual_or_missing_quantity_conservation_never_reaches_exit(self):
        instance, row, witness = self.case()
        instance.ledger.save_exit_progress.side_effect = ValueError('quantity_not_conserved')
        with self.assertRaises(ValueError):
            cleanup_owned_test(instance)
        instance.gateway.emergency_close.assert_not_called()
        instance.ledger.save_closure.assert_not_called()

    def test_natural_owner_cannot_enter_partial_test_cleanup(self):
        instance, row, witness = self.case()
        row['signal_plan']['synthetic_test'] = False
        with self.assertRaisesRegex(ValueError, 'exact_partial_engineering'):
            cleanup_owned_test(instance)
        instance.gateway.owned_exit_evidence.assert_not_called()

    def test_unverified_remainder_is_not_retried_or_released(self):
        instance, row, witness = self.case()
        instance.gateway.emergency_close.return_value = dict(verified=False)
        result = cleanup_owned_test(instance)
        self.assertEqual(result['status'], 'OWNED_PARTIAL_EXIT_UNVERIFIED_NO_RETRY')
        instance.gateway.emergency_close.assert_called_once()
        instance.ledger.save_closure.assert_not_called()

    def test_cleanup_race_failure_preserves_reservation(self):
        instance, row, witness = self.case()
        instance.gateway.cleanup_owned_protection.side_effect = ValueError('late_child_unknown')
        with self.assertRaises(ValueError):
            cleanup_owned_test(instance)
        instance.ledger.save_closure.assert_not_called()


if __name__ == '__main__':
    unittest.main()
