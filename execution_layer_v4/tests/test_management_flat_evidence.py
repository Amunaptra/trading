"""Execute real management branches with authenticated reads/faults; no network."""
from decimal import Decimal
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch
from execution_layer_v4 import profit_lock_mirror_once as m


class FlatEvidenceTests(TestCase):
    def live(self, data=None, ok=True):
        response = {'ok': ok, 'http_status': 200 if ok else 503,
                    'data': data if data is not None else []}
        return m.live_position_context(Mock(), 'TESTUSDT', 'long', response=response)

    def test_authenticated_empty_or_explicit_zero_is_flat(self):
        for data in ([], [{'symbol': 'TESTUSDT', 'positionSide': 'BOTH', 'positionAmt': '0'}]):
            self.assertTrue(m.position_confirmed_flat(self.live(data)))

    def test_failed_missing_or_nonfinite_verification_is_never_flat(self):
        self.assertFalse(m.position_confirmed_flat(self.live(ok=False)))
        for amount in (None, 'NaN', 'Infinity', 'invalid'):
            self.assertFalse(m.position_confirmed_flat(self.live([{'symbol': 'TESTUSDT', 'positionAmt': amount}])))
        self.assertFalse(m.position_confirmed_flat({'ok': False,
            'reason': 'position_closed_before_stop_update', 'positionAmt': '0'}))

    def test_wrong_symbol_hedge_duplicate_or_side_change_is_not_flat(self):
        for data in ([{'symbol': 'OTHERUSDT', 'positionAmt': '0'}],
                     [{'symbol': 'TESTUSDT', 'positionSide': 'SHORT', 'positionAmt': '0'}],
                     [{'symbol': 'TESTUSDT', 'positionAmt': '0'}]*2,
                     [{'symbol': 'TESTUSDT', 'positionAmt': '-2'}]):
            self.assertFalse(m.position_confirmed_flat(self.live(data)))

    def test_malformed_success_data_is_not_flat(self):
        for data in ({}, [None], [{'symbol': 'TESTUSDT'}]):
            self.assertFalse(m.position_confirmed_flat(self.live(data)))

    def branch(self, kind, verification):
        settings = {'apply_stop_update_enabled': True,
                    'profit_lock_mirror': {'apply_stop_update': True,
                        'tp2_capture': {'enabled': kind == 'tp2'}}}
        row = dict(symbol='TESTUSDT', side='long', markPrice='100', positionAmt='2',
            current_stop='90', effective_stop_breach='90', profit_lock={}, lifecycle={})
        if kind == 'tp2': row['lifecycle']['tp2_hit'] = True
        if kind == 'invalidation': row['llm_invalidation_guard'] = {'active': True}
        if kind == 'breach': row['effective_stop_breach'] = '101'
        opened = self.live([{'symbol': 'TESTUSDT', 'positionSide': 'BOTH',
                           'positionAmt': '2', 'markPrice': '100', 'entryPrice': '100'}])
        # tp2 reads before/after; other branches also check rejected algo recovery.
        reads = [opened, verification] if kind == 'tp2' else [opened, opened, verification]
        client = Mock(); client.has_credentials.return_value = True
        client.submit_order.return_value = {'ok': True, 'data': {'status': 'NEW'}}
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(m, 'ROOT', Path(folder)), \
                patch.object(m, 'BinanceClient', return_value=client), \
                patch.object(m, 'live_position_context', side_effect=reads), \
                patch.object(m, 'recover_rejected_managed_algos', return_value=[]), \
                patch.object(m, 'remember_market_close'):
            result = m.apply_recommended_stop_updates(settings, [row], {'TESTUSDT': {'tick_size': Decimal('.01')}})
        client.submit_order.assert_called_once()
        self.assertEqual(client.submit_order.call_args.args[0]['reduceOnly'], 'true')
        self.assertEqual(client.submit_order.call_args.args[0]['quantity'], '2')
        return result[0]

    def test_all_three_close_branches_do_not_claim_flat_on_read_failure(self):
        for kind in ('tp2', 'invalidation', 'breach'):
            with self.subTest(branch=kind):
                result = self.branch(kind, self.live(ok=False))
                self.assertFalse(result['position_closed'])
                self.assertFalse(result['applied'])

    def test_all_three_close_branches_claim_only_confirmed_flat(self):
        for kind in ('tp2', 'invalidation', 'breach'):
            with self.subTest(branch=kind):
                result = self.branch(kind, self.live())
                self.assertTrue(result['position_closed'])
                self.assertTrue(result['applied'])

    def test_all_three_close_branches_do_not_claim_flat_on_side_change(self):
        changed = self.live([{'symbol': 'TESTUSDT', 'positionAmt': '-2'}])
        for kind in ('tp2', 'invalidation', 'breach'):
            self.assertFalse(self.branch(kind, changed)['position_closed'])

    def test_confirmed_closed_sibling_does_not_block_healthy_action(self):
        rows = [{'symbol': s, 'position': {'positionAmt': '2'}, 'plan_snapshot': {'symbol': s}}
                for s in ('TESTUSDT', 'CLOSEDUSDT')]
        client = Mock(); client.position_risk.return_value = {'ok': True, 'http_status': 200,
            'data': [{'symbol': 'TESTUSDT', 'positionAmt': '2', 'markPrice': '100'}]}
        client.all_algo_orders.return_value = {'ok': True, 'data': []}
        mirror = dict(status='mirrored', symbol='TESTUSDT', profit_lock={'recommended_stop_update': {'new_stop': '95'}})
        with patch.object(m, 'BinanceClient', return_value=client), patch.object(m, 'mirror_row', return_value=mirror):
            prepared, actions, errors = m.prepare_management_rows({}, rows, {})
        self.assertEqual(prepared, [mirror]); self.assertEqual(actions, [mirror]); self.assertEqual(errors, [])
        client.all_algo_orders.assert_called_once_with('TESTUSDT', 100)
        client.submit_order.assert_not_called(); client.submit_algo_order.assert_not_called()

    def test_forged_closed_label_without_authenticated_zero_remains_error(self):
        rows = [{'symbol': 'TESTUSDT', 'position': {'positionAmt': '2'}}]
        with patch.object(m, 'BinanceClient', return_value=Mock()), \
                patch.object(m, 'live_position_context', return_value={'ok': False,
                    'reason': 'position_closed_before_stop_update', 'positionAmt': '0'}):
            prepared, actions, errors = m.prepare_management_rows({}, rows, {})
        self.assertEqual((prepared, actions, len(errors)), ([], [], 1))
