import asyncio
import copy
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from research_lab.cpc_successor_v1.coverage_resources_v2 import (
    CoverageResources, OwnedPools, ReservedAuditQueue, coverage_membership)
from research_lab.cpc_successor_v1.coverage_cohort_v2 import CoverageCohort
from research_lab.cpc_successor_v1.segmented_audit_v2 import SegmentedAuditWriter
from research_lab.cpc_successor_v1.tests.test_entry_admission_v2 import prepared
from research_lab.cpc_successor_v1.entry_admission_v2 import evaluate_closed_work
from research_lab.cpc_successor_v1.tests.test_entry_market_join_v2 import inputs

SYMBOLS = tuple('T%03dUSDT' % i for i in range(32))


def universe():
    names = sorted(['BTCUSDT', 'ETHUSDT']+['T%03dUSDT' % i for i in range(523)])
    return dict(schema_version='SharedPublicUniverseV1', market_environment='binance_usdm_public',
        received_at_ms=1000, symbols=names, raw_payload=dict(rateLimits=[dict(
            rateLimitType='REQUEST_WEIGHT', interval='MINUTE', intervalNum=1, limit=2400)]))


class CoverageTests(unittest.TestCase):
    def test_separate_inert_config_exact_fields_and_authority(self):
        path = Path(__file__).resolve().parents[2]/'config/cpc_successor_coverage_resources_v2.json'
        config = json.loads(path.read_text())
        self.assertEqual(CoverageResources.from_policy(config), CoverageResources())
        with self.assertRaises(ValueError):
            CoverageResources.from_policy(dict(config, extra=True))
        config.pop('orders_enabled')
        with self.assertRaises(ValueError):
            CoverageResources.from_policy(config)

    def test_exact_version_does_not_allow_gate_or_resource_tuning(self):
        for values in (dict(symbols=33), dict(orders_enabled=True), dict(queue_rows=True),
                       dict(max_close_delay_ms=30000), dict(max_market_pairs_per_minute=7),
                       dict(network_workers=3), dict(execution_authority='V4')):
            with self.assertRaises(ValueError):
                CoverageResources(**values)

    def test_deterministic_nested_membership_not_winner_selected(self):
        retained = ('BTCUSDT', 'ETHUSDT', *SYMBOLS[:10])
        first = coverage_membership(universe(), retained, 2000)
        self.assertEqual(first, coverage_membership(universe(), tuple(reversed(retained)), 2000))
        self.assertEqual(len(first['symbols']), 32)
        self.assertTrue(set(retained).issubset(first['symbols']))
        self.assertEqual(len(first['added_symbols']), 20)
        self.assertFalse(first['eligible_for_execution'])

    def test_missing_retained_symbol_cannot_be_silently_replaced(self):
        with self.assertRaisesRegex(ValueError, 'not_current_public'):
            coverage_membership(universe(), ('MISSINGUSDT', *SYMBOLS[:11]), 2000)

    def test_stale_universe_and_duplicate_retained_fail(self):
        with self.assertRaises(ValueError):
            coverage_membership(universe(), SYMBOLS[:12], 90000000)
        with self.assertRaises(ValueError):
            coverage_membership(universe(), (SYMBOLS[0],)*12, 2000)

    def test_32_source_admission_is_bounded_not_default_600(self):
        core = CoverageResources().admission(SYMBOLS)
        self.assertEqual(core.snapshot()['max_cached_bars'], 768)
        self.assertEqual(core.bounds.max_symbols, 32)
        self.assertEqual(core.bounds.batch_size, 4)
        with self.assertRaises(ValueError):
            CoverageResources().admission(SYMBOLS+('EXTRAUSDT',))

    def test_pattern_parity_same_engine_at_32_and_legacy_source(self):
        base, args, live = prepared()
        symbols = ('AAAUSDT', *SYMBOLS[:31])
        core = CoverageResources().admission(symbols)
        # Reuse the validated REST fixture; it never creates a fresh task.
        seed = list(base._bars['AAAUSDT'].values())
        core.seed('AAAUSDT', seed, as_of_ms=seed[-1]['received_at_ms'])
        self.assertFalse(core.take_batch(as_of_ms=args['as_of_ms']))
        base.ingest(live, as_of_ms=args['as_of_ms'])
        core.ingest(live, as_of_ms=args['as_of_ms'])
        kwargs = dict(structures={'long': args['structure']}, barriers={'long': args['barriers']},
                      policy=args['policy'], as_of_ms=args['as_of_ms'], max_close_delay_ms=1000)
        self.assertEqual(evaluate_closed_work(base.take_batch(as_of_ms=args['as_of_ms'])[0], **kwargs),
                         evaluate_closed_work(core.take_batch(as_of_ms=args['as_of_ms'])[0], **kwargs))


class AuditQueueTests(unittest.TestCase):
    def test_context_rows_cannot_consume64_close_reserve(self):
        q = ReservedAuditQueue()
        for i in range(192):
            q.put_nowait(dict(index=i))
        with self.assertRaisesRegex(RuntimeError, 'backpressure'):
            q.put_nowait(dict(index=192))
        for i in range(64):
            q.put_nowait(dict(close=i), closed_event=True)
        self.assertEqual(q.snapshot()['uncommitted_rows'], 256)
        with self.assertRaises(RuntimeError):
            q.put_nowait({}, closed_event=True)

    def test_byte_bound_mutation_and_uncommitted_accounting(self):
        async def run():
            q = ReservedAuditQueue()
            row = dict(value='small')
            q.put_nowait(row, closed_event=True)
            row['value'] = 'changed'
            batch = await q.get_batch()
            self.assertEqual(json.loads(batch[0][0])['value'], 'small')
            self.assertEqual(q.snapshot()['queued_rows'], 0)
            self.assertEqual(q.snapshot()['uncommitted_rows'], 1)
            q.committed(batch)
            await q.queue.join()
            self.assertEqual(q.bytes, 0)
            for i in range(7):
                q.put_nowait(dict(data='x'*990000, i=i))
            with self.assertRaises(RuntimeError):
                q.put_nowait(dict(data='x'*990000))
        asyncio.run(run())

    def test_32coin_receipt_evaluation_burst_drains_in32row_batches(self):
        async def run():
            q = ReservedAuditQueue()
            for symbol in SYMBOLS:
                for kind in ('LIVE_CLOSED_RECEIPT', 'PATTERN_EVALUATION'):
                    q.put_nowait(dict(symbol=symbol, kind=kind), closed_event=True)
            one = await q.get_batch()
            q.committed(one)
            two = await q.get_batch()
            self.assertEqual((len(one), len(two)), (32, 32))
            q.committed(two)
            await q.queue.join()
            self.assertEqual(q.snapshot()['high_water_rows'], 64)
        asyncio.run(run())

    def test_cancelled_batch_acquisition_preserves_rows_and_rejects_double_commit(self):
        async def run():
            q = ReservedAuditQueue()
            q.put_nowait({'value': 'durable_candidate'}, closed_event=True)
            task = asyncio.create_task(q.get_batch())
            await asyncio.sleep(.001)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(q.snapshot()['uncommitted_rows'], 1)
            batch = await q.get_batch()
            self.assertEqual(len(batch), 1)
            q.committed(batch)
            with self.assertRaises(RuntimeError):
                q.committed(batch)
            await q.queue.join()
        asyncio.run(run())


class SegmentTests(unittest.TestCase):
    def row(self, i=0, size=300, time=1790955000000):
        return dict(recorded_at_ms=time, kind='FIXTURE', index=i, data='x'*size)

    def writer(self, root):
        return SegmentedAuditWriter(root, segment_bytes=1024, daily_bytes=16384,
                                    max_row_bytes=1024)

    def test_rotation_hash_chain_and_restart_without_historical_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.writer(tmp) as writer:
                writer.append_batch([self.row(i) for i in range(6)])
                head = dict(writer.head)
            files = list(Path(tmp).glob('date=*/segment=*.jsonl'))
            self.assertGreater(len(files), 1)
            self.assertTrue(all(p.stat().st_size <= 1024 for p in files))
            with self.writer(tmp) as writer:
                self.assertEqual(writer.head, head)
                self.assertEqual(writer.recovered_rows, 0)
                self.assertEqual(writer.append_batch([self.row(i) for i in range(6)])['committed_rows'], 0)

    def test_fsync_finished_batch_checkpoint_crash_recovers_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            writer = self.writer(tmp)
            rows = [self.row(i) for i in range(4)]
            with patch.object(writer, '_save_head', side_effect=OSError('fixture_crash')):
                with self.assertRaises(OSError):
                    writer.append_batch(rows)
            with self.assertRaisesRegex(RuntimeError, 'ambiguous_io_stop'):
                writer.append_batch(rows)
            writer.close()
            with self.writer(tmp) as writer:
                self.assertEqual(writer.recovered_rows, 4)
                self.assertEqual(writer.head['rows'], 4)
                self.assertEqual(writer.append_batch(rows)['committed_rows'], 0)
            with self.writer(tmp) as writer:
                self.assertEqual(writer.recovered_rows, 0)
                self.assertEqual(writer.head['rows'], 4)

    def test_short_write_tail_preserved_and_visible_failure(self):
        import os
        original = os.write
        with tempfile.TemporaryDirectory() as tmp:
            writer = self.writer(tmp)
            with patch('research_lab.cpc_successor_v1.segmented_audit_v2.os.write',
                       side_effect=lambda fd, raw: original(fd, raw[:30])):
                with self.assertRaises(OSError):
                    writer.append_batch([self.row()])
            writer.close()
            p = next(Path(tmp).glob('date=*/segment=*.jsonl'))
            before = p.read_bytes()
            with self.assertRaisesRegex(ValueError, 'incomplete_recovery'):
                self.writer(tmp)
            self.assertEqual(p.read_bytes(), before)

    def test_partial_complete_row_prefix_is_not_claimed_as_complete_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            writer = self.writer(tmp)
            with patch.object(writer, '_save_head', side_effect=OSError('crash')):
                with self.assertRaises(OSError):
                    writer.append_batch([self.row(i) for i in range(3)])
            writer.close()
            files = sorted(Path(tmp).glob('date=*/segment=*.jsonl'))
            # Fault injection in a TEMP fixture only, never live files.
            files[-1].write_bytes(b'')
            with self.assertRaisesRegex(ValueError, 'incomplete_batch'):
                self.writer(tmp)

    def test_committed_anchor_corruption_is_not_healthy(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.writer(tmp) as writer:
                writer.append_batch([self.row()])
            p = next(Path(tmp).glob('date=*/segment=*.jsonl'))
            p.write_bytes(p.read_bytes().replace(b'FIXTURE', b'BROKEN!'))
            with self.assertRaisesRegex(ValueError, 'checkpoint_anchor'):
                self.writer(tmp)

    def test_daily_budget_checked_before_any_write_and_next_day_keeps_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            with SegmentedAuditWriter(tmp, segment_bytes=1024, daily_bytes=1024, max_row_bytes=1024) as writer:
                with self.assertRaises(RuntimeError):
                    writer.append_batch([self.row(i) for i in range(4)])
                self.assertFalse(list(Path(tmp).glob('date=*/segment=*.jsonl')))
                writer.append_batch([self.row(0)])
                previous = writer.head['previous_record_sha256']
                writer.append_batch([self.row(1, time=1791041400000)])
                self.assertEqual(len(list(Path(tmp).glob('date=*'))), 2)
                new = json.loads(next(Path(tmp).glob('date=2026-10-03/*.jsonl')).read_bytes())
                self.assertEqual(new['previous_record_sha256'], previous)

    def test_second_writer_lock_and_chain_ownership(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.writer(tmp) as writer:
                with self.assertRaises(ValueError):
                    self.writer(tmp)
                with self.assertRaises(ValueError):
                    writer.append_batch([dict(self.row(), record_sha256='foreign')])


class CohortTests(unittest.TestCase):
    def make(self):
        clock = [1790954999999+100]
        mono = [100.]
        return CoverageCohort(SYMBOLS, clock=lambda: clock[0], monotonic=lambda: mono[0]), clock, mono

    def test_parallelism_and6pair_budget_not_a_position_limit(self):
        ledger, clock, mono = self.make()
        close = clock[0]-100
        for symbol in SYMBOLS:
            ledger.offer(symbol, close)
        a, b = ledger.take(), ledger.take()
        self.assertNotEqual(a['symbol'], b['symbol'])
        self.assertEqual(ledger.take()['status'], 'RESOURCE_DEFERRED')
        ledger.complete(a['symbol'], close)
        ledger.complete(b['symbol'], close)
        for _ in range(4):
            item = ledger.take()
            ledger.complete(item['symbol'], close)
        deferred = ledger.take()
        self.assertEqual(deferred['status'], 'RESOURCE_DEFERRED')
        self.assertFalse(deferred['strategy_rejection'])
        self.assertEqual(ledger.snapshot()['counters']['MARKET_PAIR_STARTED'], 6)

    def test_rotating_fairness_and_duplicate_both_sides_share_job(self):
        ledger, clock, _ = self.make()
        close = clock[0]-100
        for symbol in reversed(SYMBOLS):
            ledger.offer(symbol, close)
        self.assertEqual(ledger.offer(SYMBOLS[0], close), 'DUPLICATE')
        first = ledger.take()
        self.assertEqual(first['symbol'], SYMBOLS[(close//300000) % 32])

    def test_expiry_new_cohort_and_pressure_never_renew_deadline(self):
        ledger, clock, _ = self.make()
        close = clock[0]-100
        ledger.offer(SYMBOLS[0], close)
        self.assertEqual(ledger.take(source_budget_available=False)['status'], 'RESOURCE_DEFERRED')
        clock[0] += 15001
        self.assertEqual(ledger.take()['status'], 'NO_PENDING_CURRENT_COHORT')
        self.assertEqual(ledger.offer(SYMBOLS[0], close), 'EXPIRED')
        clock[0] = close+300100
        ledger.offer(SYMBOLS[1], close+300000)
        item = ledger.take()
        self.assertEqual(item['original_deadline_ms'], close+315000)

    def test_complete_identity_is_checked(self):
        ledger, clock, _ = self.make()
        ledger.offer(SYMBOLS[0], clock[0]-100)
        ledger.take()
        with self.assertRaises(ValueError):
            ledger.complete(SYMBOLS[0], clock[0])


class PoolTests(unittest.TestCase):
    def test_cancellation_does_not_release_context_slot_while_thread_runs(self):
        async def run():
            pools = OwnedPools()
            started, release = threading.Event(), threading.Event()
            def blocking():
                started.set()
                release.wait(2)
            task = asyncio.create_task(pools.call('context', blocking))
            try:
                for _ in range(100):
                    if started.is_set():
                        break
                    await asyncio.sleep(.001)
                self.assertTrue(started.is_set())
                task.cancel()
                await asyncio.sleep(.001)
                self.assertTrue(pools.slots['context'].locked())
                release.set()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertFalse(pools.slots['context'].locked())
            finally:
                release.set()
                pools.close()
        asyncio.run(run())

    def test_history_declined_when_market_waiting_and_context_lane_separate(self):
        async def run():
            pools = OwnedPools()
            try:
                result = await pools.history(lambda symbol: symbol, 'AAA', market_waiting=lambda: True)
                self.assertEqual(result, (False, None))
                result = await pools.call('context', lambda: threading.current_thread().name)
                self.assertTrue(result.startswith('coverage-context'))
                result = await pools.history(lambda symbol: symbol, 'AAA', market_waiting=lambda: False)
                self.assertEqual(result, (True, 'AAA'))
            finally:
                pools.close()
        asyncio.run(run())


class ComponentProbeTests(unittest.TestCase):
    def test_integrated32_fixture_probe_is_not_market_evidence(self):
        from tools.probe_coverage_components_v2 import probe
        result = asyncio.run(probe())
        self.assertEqual(result['loaded_symbols'], 32)
        self.assertEqual(result['pattern_states']['long_ENTRY_WINDOW_OBSERVED'], 32)
        self.assertEqual(result['mock_market_states']['ENTRY_MARKET_WINDOW_OBSERVED'], 6)
        self.assertEqual(result['cohort']['counters']['EXPIRED'], 26)
        self.assertEqual(result['durable_rows'], 70)
        self.assertEqual(result['audit']['uncommitted_bytes'], 0)
        self.assertEqual(result['exchange_requests'], 0)
        self.assertFalse(result['source_cache']['transport_installed'])


if __name__ == '__main__':
    unittest.main()
