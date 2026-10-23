"""Bounded GET scheduling with unchanged financial attribution/publication."""
from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from threading import Barrier, Lock
import time
import unittest
from unittest.mock import Mock, patch

from execution_layer_v4 import sync_closed_trades_once as m


class ReadClient:
    def __init__(self, delay=0, barrier=None):
        self.delay = delay
        self.barrier = barrier
        self.calls = []
        self.lock = Lock()
        self.active = self.peak = 0
        self.failed = set()
        self.raised = set()
        self.open_symbols = set()
        self.partial_symbols = set()
        self.extra_trades = {}

    def read(self, path, symbol):
        with self.lock:
            self.calls.append((path, symbol))
            self.active += 1
            self.peak = max(self.peak, self.active)
        try:
            if self.barrier and path == 'trades':
                self.barrier.wait(timeout=3)
            time.sleep(self.delay)
            if symbol in self.raised:
                raise OSError('test-only failure')
            if symbol in self.failed:
                return dict(ok=False, http_status=503)
            if path == 'trades':
                rows = [dict(side='BUY', price='100', qty='1', commission='.04',
                             realizedPnl='0', time=1791280800000, orderId=1)]
                if symbol not in self.open_symbols:
                    rows.append(dict(side='SELL', price='105',
                        qty='.5' if symbol in self.partial_symbols else '1',
                        commission='.04', realizedPnl='5', time=1791280900000, orderId=2))
                return dict(ok=True, data=rows + self.extra_trades.get(symbol, []))
            if path == 'algos':
                return dict(ok=True, data=[])
            return dict(ok=True, data=dict(clientOrderId='v4tp1_fixture', type='MARKET'))
        finally:
            with self.lock:
                self.active -= 1

    def user_trades(self, symbol, limit):
        assert limit == 100
        return self.read('trades', symbol)

    def all_algo_orders(self, symbol, limit):
        assert limit == 100
        return self.read('algos', symbol)

    def signed_get(self, path, params):
        assert path == '/fapi/v1/order'
        return self.read('order', params['symbol'])


def intents(count=8):
    return [dict(symbol=f'C{i}USDT', side='long', engine='cpc_successor_entry_v2',
        plan_hash=f'{i:064x}', created_at='2026-10-06T10:00:00+00:00',
        source_plan=dict(entry='100', original_entry='100', stop='95', tp1='105'))
        for i in range(count)]


class ClosedParallelTests(unittest.TestCase):
    def test_transient_dns_read_recovers_once_without_final_failure(self):
        client = Mock(); client.user_trades.side_effect = [
            dict(ok=False, http_status=None, error='<urlopen error [Errno -3] Temporary failure in name resolution>'),
            dict(ok=True, data=[])]
        reader = m.ClosedProjectionReader(client)
        self.assertTrue(reader.user_trades('XRPUSDT', 100)['ok'])
        self.assertEqual(reader.calls, 2)
        self.assertEqual(reader.failures, [])
        self.assertEqual(len(reader.recoveries), 1)

    def test_transport_retry_is_bounded_to_one(self):
        client = Mock(); client.user_trades.return_value = dict(ok=False, http_status=None, error='timed out')
        reader = m.ClosedProjectionReader(client)
        self.assertFalse(reader.user_trades('XRPUSDT', 100)['ok'])
        self.assertEqual(reader.calls, 2)
        self.assertEqual(len(reader.failures), 1)

    def test_no_transport_retry_after_shared_deadline(self):
        client = Mock(); client.user_trades.return_value = dict(ok=False, http_status=None, error='timed out')
        reader = m.ClosedProjectionReader(client, time.monotonic()-1)
        reader.user_trades('XRPUSDT', 100)
        self.assertEqual(reader.calls, 1)

    def test_no_extra_retry_for_credentials_http_failure_or_unknown_error(self):
        for status, error in ((None, 'missing_binance_api_credentials'), (429, 'rate limited'),
                              (401, 'unauthorized'), (None, 'unknown')):
            client = Mock(); client.user_trades.return_value = dict(ok=False, http_status=status, error=error)
            reader = m.ClosedProjectionReader(client)
            reader.user_trades('XRPUSDT', 100)
            self.assertEqual(reader.calls, 1)

    def run_projection(self, client, records=None, workers=4, known=(), **settings):
        metrics = {}
        with ExitStack() as stack:
            stack.enter_context(patch.object(m, 'read_jsonl_tail', return_value=records or intents()))
            stack.enter_context(patch.object(m, 'load_cpc_runtime_intents', return_value=[]))
            stack.enter_context(patch.object(m, 'actual_submit_bounds', return_value={}))
            stack.enter_context(patch.object(m, 'BinanceClient', return_value=client))
            stack.enter_context(patch.object(m, 'utc_now', return_value='fixed'))
            shadow = stack.enter_context(patch.object(m, 'load_shadow_research_index', side_effect=AssertionError('cold history')))
            rows = m.build_closed_rows(dict(runtime_dir=str(Path('/unused')),
                closed_sync_read_workers=workers, **settings),
                known_closed_plan_hashes=set(known), prioritize_new_successor_closes=True,
                successor_only=True, read_metrics=metrics)
            shadow.assert_not_called()
        return rows, metrics

    def test_eight_closes_equal_serial_financial_rows_and_exact_get_multiset(self):
        serial, parallel = ReadClient(), ReadClient(barrier=Barrier(4))
        old, _ = self.run_projection(serial, workers=1)
        new, metrics = self.run_projection(parallel)
        self.assertEqual(old, new)
        self.assertEqual(len(new), 8)
        self.assertEqual(Counter(serial.calls), Counter(parallel.calls))
        self.assertEqual(metrics['get_calls'], 24)
        self.assertEqual(metrics['quality'], 'OK')
        self.assertEqual(parallel.peak, 4)

    def test_closed_read_workers_hard_bounded_and_validated(self):
        for value in (0, 5, True, '4', 4.0, None):
            with self.assertRaises(ValueError):
                self.run_projection(ReadClient(), workers=value)

    def test_symbol_budget_remains_shared_not_per_worker(self):
        client = ReadClient()
        rows, metrics = self.run_projection(client, closed_sync_symbol_limit=3)
        self.assertEqual(len(rows), 3)
        self.assertEqual(len({symbol for _, symbol in client.calls}), 3)
        self.assertEqual(metrics['scheduled_symbols'], 3)

    def test_known_rows_skip_before_any_network_work(self):
        client = ReadClient()
        rows, _ = self.run_projection(client, known=(f'{0:064x}', f'{1:064x}'))
        self.assertEqual(len(rows), 6)
        self.assertFalse({'C0USDT', 'C1USDT'} & {symbol for _, symbol in client.calls})

    def test_open_and_partial_positions_do_not_speculatively_query_algos(self):
        client = ReadClient(); client.open_symbols = {'C0USDT'}; client.partial_symbols = {'C1USDT'}
        rows, _ = self.run_projection(client)
        self.assertEqual(len(rows), 6)
        self.assertEqual([path for path, symbol in client.calls if symbol == 'C0USDT'], ['trades'])
        self.assertEqual([path for path, symbol in client.calls if symbol == 'C1USDT'], ['trades'])

    def test_failed_get_is_degraded_and_other_verified_closes_survive(self):
        client = ReadClient(); client.failed = {'C0USDT'}
        rows, metrics = self.run_projection(client)
        self.assertEqual(len(rows), 7)
        self.assertEqual(metrics['quality'], 'DEGRADED')
        self.assertEqual(metrics['read_failures'], [dict(symbol='C0USDT', path='/fapi/v1/userTrades', http_status=503)])

    def test_worker_exception_does_not_erase_other_verified_closes(self):
        client = ReadClient(); client.raised = {'C0USDT'}
        rows, metrics = self.run_projection(client)
        self.assertEqual(len(rows), 7)
        self.assertEqual(metrics['quality'], 'DEGRADED')
        self.assertEqual(metrics['worker_failures'], ['OSError'])

    def test_full_attribution_bounds_include_later_cold_and_known_intents(self):
        records = intents(1)
        cold = deepcopy(records[0]); cold.update(engine='legacy', plan_hash='z'*64,
            created_at='2026-10-06T10:03:00+00:00')
        records.append(cold)
        client = ReadClient(); client.extra_trades['C0USDT'] = [
            dict(side='BUY', price='500', qty='20', commission='99', realizedPnl='0', time=1791281100000),
            dict(side='SELL', price='10', qty='20', commission='99', realizedPnl='-9800', time=1791281200000)]
        rows, _ = self.run_projection(client, records=records, known=('z'*64,))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['entry_price'], '100')
        self.assertEqual(rows[0]['qty'], '1')
        self.assertEqual(rows[0]['net_pnl_usdt'], '4.92')

    def test_same_symbol_intents_use_one_trade_and_algo_cache(self):
        records = intents(1); second = deepcopy(records[0])
        second.update(plan_hash='q'*64, created_at='2026-10-06T10:03:00+00:00')
        records.append(second)
        client = ReadClient(); client.extra_trades['C0USDT'] = [
            dict(side='BUY', price='100', qty='1', commission='.04', realizedPnl='0', time=1791281100000, orderId=3),
            dict(side='SELL', price='105', qty='1', commission='.04', realizedPnl='5', time=1791281200000, orderId=4)]
        rows, _ = self.run_projection(client, records=records)
        self.assertEqual(len(rows), 2)
        self.assertEqual(Counter(client.calls)[('trades', 'C0USDT')], 1)
        self.assertEqual(Counter(client.calls)[('algos', 'C0USDT')], 1)

    def test_read_capability_has_no_exchange_write_methods(self):
        reader = m.ClosedProjectionReader(ReadClient())
        for name in ('signed_post', 'signed_delete', 'submit_order', 'submit_algo_order'):
            self.assertFalse(hasattr(reader, name))
        with self.assertRaises(ValueError):
            reader.signed_get('/fapi/v2/account', dict(symbol='C0USDT'))

    def test_queued_symbols_start_no_get_after_common_deadline(self):
        client = ReadClient(delay=.6)
        rows, metrics = self.run_projection(client, records=intents(10), closed_sync_budget_seconds=1)
        self.assertEqual(rows, [])
        self.assertLessEqual(len({symbol for _, symbol in client.calls}), 4)
        self.assertTrue(metrics['budget_exhausted'])
        self.assertEqual(metrics['quality'], 'DEGRADED')

    def test_controlled_latency_reduced_without_additional_gets(self):
        serial, parallel = ReadClient(delay=.03), ReadClient(delay=.03)
        old, old_metrics = self.run_projection(serial, workers=1)
        new, new_metrics = self.run_projection(parallel)
        self.assertEqual(old, new)
        self.assertEqual(Counter(serial.calls), Counter(parallel.calls))
        self.assertLess(new_metrics['elapsed_seconds'], old_metrics['elapsed_seconds'] * .7)


if __name__ == '__main__':
    unittest.main()
