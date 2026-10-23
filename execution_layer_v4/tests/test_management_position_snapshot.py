"""Authenticated shared GET preparation, never shared write-time authority."""
import copy
from unittest import TestCase
from unittest.mock import Mock, patch, call
from execution_layer_v4 import profit_lock_mirror_once as m


class ManagementPositionSnapshotTests(TestCase):
    def rows(self, count=10):
        return [{'symbol': f'TEST{i}USDT', 'position': {'positionAmt': '2'},
                 'plan_snapshot': {'symbol': f'TEST{i}USDT'}} for i in range(count)]

    def snapshot(self, count=10):
        return {'ok': True, 'http_status': 200, 'data': [
            {'symbol': f'TEST{i}USDT', 'positionSide': 'BOTH',
             'positionAmt': '2', 'markPrice': str(100+i)} for i in range(count)]}

    def prepare(self, snapshot, count=10):
        client = Mock(); client.position_risk.return_value = snapshot
        client.all_algo_orders.return_value = {'ok': True, 'data': []}
        def mirror(row, *_):
            return dict(status='mirrored', symbol=row['symbol'],
                markPrice=row['position']['markPrice'], effective_stop_breach='0',
                profit_lock={}, lifecycle={})
        rows = self.rows(count); original = copy.deepcopy(rows)
        with patch.object(m, 'BinanceClient', return_value=client), \
                patch.object(m, 'mirror_row', side_effect=mirror):
            result = m.prepare_management_rows({}, rows, {})
        self.assertEqual(rows, original)
        client.submit_order.assert_not_called(); client.submit_algo_order.assert_not_called()
        return result, client

    def test_ten_positions_use_one_account_read_and_exact_prices(self):
        (prepared, actions, errors), client = self.prepare(self.snapshot())
        client.position_risk.assert_called_once_with()
        self.assertEqual(client.all_algo_orders.call_count, 10)
        self.assertEqual([r['markPrice'] for r in prepared], [str(100+i) for i in range(10)])
        self.assertEqual((actions, errors), ([], []))

    def test_failed_account_snapshot_blocks_without_history_or_writes(self):
        (prepared, actions, errors), client = self.prepare(
            {'ok': False, 'http_status': 503, 'error': {'code': -1000}})
        self.assertEqual((prepared, actions), ([], []))
        self.assertEqual(len(errors), 10)
        self.assertTrue(all(e['http_status'] == 503 and e['exchange_code'] == -1000 for e in errors))
        client.all_algo_orders.assert_not_called()

    def test_next_cycle_recovers_using_new_snapshot_not_cached_failure(self):
        client = Mock()
        client.position_risk.side_effect = [{'ok': False, 'http_status': None}, self.snapshot()]
        client.all_algo_orders.return_value = {'ok': True, 'data': []}
        mirror = {'status': 'mirrored', 'profit_lock': {}, 'lifecycle': {}}
        with patch.object(m, 'BinanceClient', return_value=client), \
                patch.object(m, 'mirror_row', return_value=mirror):
            first = m.prepare_management_rows({}, self.rows(), {})
            prepared, _, errors = m.prepare_management_rows({}, self.rows(), {})
        self.assertEqual((first[0], first[1], len(first[2])), ([], [], 10))
        self.assertEqual((len(prepared), errors), (10, []))
        self.assertEqual(client.position_risk.call_args_list, [call(), call()])
        client.submit_order.assert_not_called(); client.submit_algo_order.assert_not_called()

    def test_missing_symbol_is_not_replaced_by_another_position(self):
        (prepared, _, errors), client = self.prepare(self.snapshot(1), count=2)
        self.assertEqual([r['symbol'] for r in prepared], ['TEST0USDT'])
        self.assertEqual(errors, [])
        self.assertEqual(client.all_algo_orders.call_count, 1)

    def test_side_change_is_rejected(self):
        snapshot = self.snapshot(1); snapshot['data'][0]['positionAmt'] = '-2'
        (prepared, actions, errors), client = self.prepare(snapshot, count=1)
        self.assertEqual((prepared, actions), ([], []))
        self.assertEqual(errors[0]['reason'], 'live_position_side_mismatch')
        client.all_algo_orders.assert_not_called()

    def test_duplicate_and_hedge_rows_are_rejected(self):
        snapshot = self.snapshot(1); snapshot['data'] *= 2
        self.assertEqual(m.management_position_response(snapshot, 'TEST0USDT')['error']['code'],
                         'AMBIGUOUS_POSITION_SNAPSHOT')
        snapshot = self.snapshot(1); snapshot['data'][0]['positionSide'] = 'LONG'
        self.assertFalse(m.management_position_response(snapshot, 'TEST0USDT')['ok'])

    def test_malformed_or_oversized_snapshot_is_rejected(self):
        for data in ({}, [None], [{}], self.snapshot(1)['data']*2049):
            self.assertFalse(m.management_position_response({'ok': True, 'data': data}, 'TEST0USDT')['ok'])

    def test_apply_context_still_reads_live_position(self):
        client = Mock(); client.position_risk.return_value = self.snapshot(1)
        result = m.live_position_context(client, 'TEST0USDT', 'long')
        self.assertTrue(result['ok'])
        client.position_risk.assert_called_once_with('TEST0USDT')

    def test_empty_input_does_not_call_exchange(self):
        client = Mock()
        with patch.object(m, 'BinanceClient', return_value=client):
            self.assertEqual(m.prepare_management_rows({}, [], {}), ([], [], []))
        client.position_risk.assert_not_called(); client.all_algo_orders.assert_not_called()
