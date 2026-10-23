import asyncio
import copy
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from research_lab.cpc_successor_v1.run_coverage_feed_v2 import (
    CoverageWorker, FEED, digest, publish_status, validate_membership, validate_contracts)
from research_lab.cpc_successor_v1.coverage_resources_v2 import CoverageResources, coverage_membership
from research_lab.cpc_successor_v1.segmented_audit_v2 import SegmentedAuditWriter
from research_lab.cpc_successor_v1.entry_market_capture_v2 import MarketReadFailure
from research_lab.cpc_successor_v1.tests.test_entry_admission_v2 import prepared
from research_lab.cpc_successor_v1.tests.test_entry_market_join_v2 import inputs
from tools.probe_coverage_components_v2 import relabel

MARKET = json.loads((Path(__file__).resolve().parents[2]/'config/cpc_successor_market_scheduler_v2.json').read_text())
SYMBOLS = tuple('P%03dUSDT' % i for i in range(32))


def membership(at):
    universe = dict(schema_version='SharedPublicUniverseV1', market_environment='binance_usdm_public',
        received_at_ms=at, symbols=list(SYMBOLS), raw_payload={'rateLimits': [dict(
            rateLimitType='REQUEST_WEIGHT', interval='MINUTE', intervalNum=1, limit=2400)]})
    return coverage_membership(universe, SYMBOLS[:12], at)


def fixture_rows(symbol, side='long'):
    core, args, live = prepared(side)
    return relabel(list(core._bars['AAAUSDT'].values()), symbol), relabel(live, symbol)


def context(symbol):
    values = {side: relabel(inputs(side), symbol) for side in ('long', 'short')}
    return ({side: args['structure'] for side, args in values.items()},
            {side: args['barriers'] for side, args in values.items()})


def market(symbol, at):
    args = relabel(inputs(), symbol)
    for key in ('quote', 'depth', 'commission'):
        args[key]['observed_at_ms'] = at
    return {**{key: args[key] for key in ('quote', 'depth', 'commission')},
        'request_counts': dict(public_depth_get_attempts=1, demo_commission_get_attempts=1)}


def make_worker(root, *, side='long', **kwargs):
    at = [inputs()['as_of_ms']]
    w = CoverageWorker(root, CoverageResources(), FEED, inputs()['policy'], MARKET, membership(at[0]),
        clock=lambda: at[0], market_capture=lambda s: market(s, at[0]), source_budget=lambda: True, **kwargs)
    for symbol in SYMBOLS:
        seed, _ = fixture_rows(symbol, side)
        w.core.seed(symbol, seed, as_of_ms=seed[-1]['received_at_ms'])
        w.seeded.add(symbol)
    w.repairs.clear()
    return w, at


async def eventually(predicate, seconds=3):
    deadline = asyncio.get_running_loop().time()+seconds
    while not predicate():
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError('coverage_fixture_did_not_finish')
        await asyncio.sleep(.001)


async def evaluate(w, symbols=SYMBOLS, side='long'):
    for symbol in symbols:
        args = relabel(inputs(side), symbol)
        w.contexts[(symbol, args['structure']['decision_time'])] = context(symbol)
        w.process_closed(fixture_rows(symbol, side)[1])
    task = asyncio.create_task(w.pattern_loop())
    await eventually(lambda: len(w.last_results) == len(symbols))
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


def release(w):
    w.writer.close()
    w.pools.close()


class FakeSocket:
    def __init__(self, worker):
        self.worker = worker
        self.sent = []
        self.frames = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def send(self, raw):
        self.sent.append(json.loads(raw))

    async def recv(self):
        if self.frames is None:
            self.frames = iter([self.frame(s) for s in SYMBOLS])
            return json.dumps({'id': 1, 'result': None})
        await eventually(lambda: len(self.worker.contexts) == 32 and len(self.worker.seeded) == 32)
        try:
            return next(self.frames)
        except StopIteration:
            await asyncio.Event().wait()

    @staticmethod
    def frame(symbol, closed=True):
        row = fixture_rows(symbol)[1]
        return json.dumps(dict(e='kline', s=symbol, E=row['event_time_ms'], k=dict(
            s=symbol, i='5m', x=closed, t=row['open_time'], T=row['close_time'],
            o=row['open'], h=row['high'], l=row['low'], c=row['close'])))


async def full_loop_probe(root, *, disconnect=False):
    threads = set()
    w, at = make_worker(root)
    last = SYMBOLS[-1]
    w.seeded.remove(last)
    w.repairs[last] = 'STARTUP_HISTORY'

    def capture_context(_root, symbol, decision, cutoff):
        threads.add(threading.current_thread().name)
        return context(symbol)

    def history(symbol):
        threads.add(threading.current_thread().name)
        # Current REST observation includes the current closed candle; it still
        # cannot trigger evaluation until its actual WS receipt is observed.
        seed, live = fixture_rows(symbol)
        rows = [dict(row, receipt_origin='REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT',
            received_at_ms=at[0], event_time_ms=at[0]) for row in (*seed, live)]
        return dict(receipts=rows, host_weight_used=1)

    def capture(symbol):
        threads.add(threading.current_thread().name)
        return market(symbol, at[0])

    w.context_reader, w.history_reader, w.capture = capture_context, history, capture
    socket = FakeSocket(w)
    connects = []

    def factory(url, **options):
        connects.append(dict(url=url, options=options))
        if disconnect and len(connects) == 1:
            raise OSError('fixture_disconnect')
        return socket

    w.connect_factory = factory
    with patch('urllib.request.urlopen', side_effect=AssertionError('full_loop_must_not_use_real_network')):
        runner = asyncio.create_task(w.run())
        try:
            await eventually(lambda: len(w.last_results) == 32 and w.counts['market_CURRENT_MARKET_EVALUATED'] == 6,
                seconds=4 if disconnect else 3)
            at[0] = fixture_rows(last)[1]['close_time']+15001
            await eventually(lambda: not w.cohort.pending and not w.jobs)
        finally:
            w.stop.set()
            await asyncio.wait_for(runner, 4)
    status = json.loads((w.runtime/'status.json').read_text())
    with SegmentedAuditWriter(w.lake) as recovered:
        assert recovered.head['rows'] == status['durable_rows']
        assert recovered.recovered_rows == 0
    return dict(status=status, subscribed=socket.sent[0]['params'], connections=len(connects),
        io_thread_names=sorted(threads), real_exchange_requests=0, simulated_clock=True)


class CoverageWorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_loop_source_context_history_pattern_market_audit_status_stop_restart(self):
        with tempfile.TemporaryDirectory() as root:
            proof = await full_loop_probe(root)
        status = proof['status']
        self.assertEqual(len(proof['subscribed']), 32)
        self.assertEqual(status['counters']['closed_events'], 32)
        self.assertEqual(status['counters']['closed_work_evaluated'], 32)
        self.assertEqual(status['counters']['pattern_batches'], 8)
        self.assertEqual(status['counters']['contexts_captured'], 32)
        self.assertEqual(status['counters']['public_history_get_attempts'], 1)
        self.assertEqual(status['counters']['market_CURRENT_MARKET_EVALUATED'], 6)
        self.assertEqual(status['counters']['market_EXPIRED'], 26)
        self.assertEqual(status['unflushed_audit_rows'], 0)
        self.assertEqual(status['audit']['uncommitted_bytes'], 0)
        self.assertGreater(status['durable_rows'], 100)
        self.assertFalse(status['orders_enabled'])
        self.assertLess(len(json.dumps(status)), 1048576)
        self.assertTrue(any(name.startswith('coverage-context') for name in proof['io_thread_names']))
        self.assertTrue(any(name.startswith('coverage-network') for name in proof['io_thread_names']))

    async def test_disconnect_recovers_without_restart_or_fabricated_closes(self):
        with tempfile.TemporaryDirectory() as root:
            proof = await full_loop_probe(root, disconnect=True)
        self.assertEqual(proof['connections'], 2)
        self.assertEqual(proof['status']['counters']['ws_reconnects'], 1)
        self.assertEqual(proof['status']['counters']['closed_events'], 32)

    async def test_long_and_short_pattern_parity_without_hourly_regime_rejection(self):
        for side in ('long', 'short'):
            with tempfile.TemporaryDirectory() as root:
                w, at = make_worker(root, side=side)
                try:
                    from research_lab.cpc_successor_v1.run_entry_feed_v2 import EntryFeedPilot
                    pilot_policy = json.loads((Path(__file__).resolve().parents[2]/
                        'config/cpc_successor_entry_feed_pilot_v2.json').read_text())
                    legacy = EntryFeedPilot(Path(root)/'legacy_fixture', dict(pilot_policy, market_reads_enabled=False),
                        inputs()['policy'], SYMBOLS[:12], 2400, clock=lambda: at[0])
                    for symbol in SYMBOLS[:12]:
                        seed, live = fixture_rows(symbol, side)
                        legacy.core.seed(symbol, seed, as_of_ms=seed[-1]['received_at_ms'])
                        legacy.contexts[(symbol, inputs()['structure']['decision_time'])] = context(symbol)
                        legacy.process_closed(live)
                    await evaluate(w, SYMBOLS[:12], side)
                    for symbol, row in w.last_results.items():
                        self.assertEqual(row['results'], legacy.last_results[symbol]['results'])
                        self.assertEqual(row['results'][side]['status'], 'ENTRY_WINDOW_OBSERVED')
                        self.assertEqual(row['results'][side]['regime_context']['confidence'], .2)
                finally:
                    release(w)

    async def test_missing_current_context_does_not_reuse_previous_hour(self):
        with tempfile.TemporaryDirectory() as root:
            w, at = make_worker(root)
            try:
                symbol = SYMBOLS[0]
                decision = inputs()['structure']['decision_time']
                w.contexts[(symbol, decision-3600000)] = context(symbol)
                w.process_closed(fixture_rows(symbol)[1])
                task = asyncio.create_task(w.pattern_loop())
                await eventually(lambda: bool(w.last_results))
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                self.assertEqual(w.last_results[symbol]['results']['long']['status'], 'WAIT_CONTEXT')
                self.assertFalse(w.jobs)
            finally:
                release(w)

    async def test_source_budget_deferral_not_rejection_and_original_deadline_expiry(self):
        with tempfile.TemporaryDirectory() as root:
            w, at = make_worker(root)
            try:
                await evaluate(w, SYMBOLS[:1])
                w.source_budget = lambda: False
                for _ in range(20):
                    self.assertFalse(await w.consume_market())
                self.assertEqual(w.counts['market_RESOURCE_DEFERRED'], 1)
                self.assertEqual(w.counts['market_capture_pairs_started'], 0)
                at[0] = fixture_rows(SYMBOLS[0])[1]['close_time']+15001
                self.assertFalse(await w.consume_market())
                self.assertEqual(w.market_latest[SYMBOLS[0]]['status'], 'EXPIRED')
                self.assertFalse(w.jobs)
            finally:
                release(w)

    async def test_capture_passing_deadline_is_not_admitted_or_retried(self):
        with tempfile.TemporaryDirectory() as root:
            w, at = make_worker(root)
            try:
                await evaluate(w, SYMBOLS[:1])
                def delayed(symbol):
                    result = market(symbol, at[0])
                    at[0] += 15000
                    return result
                w.capture = delayed
                self.assertTrue(await w.consume_market())
                self.assertEqual(w.market_latest[SYMBOLS[0]]['status'], 'EXPIRED')
                self.assertFalse(await w.consume_market())
                self.assertFalse(w.cohort.inflight)
            finally:
                release(w)

    async def test_error_http_weight_and_backoff_propagate_to_history_without_sensitive_payload(self):
        with tempfile.TemporaryDirectory() as root:
            w, at = make_worker(root)
            try:
                await evaluate(w, SYMBOLS[:1])
                def failed(symbol):
                    error = MarketReadFailure('demo_commission_http_429', 123,
                        details=[dict(source='demo_commission', http_status=429, exchange_code=-1003)])
                    error.request_counts = dict(demo_commission_get_attempts=1, demo_host_weight_used=1800)
                    raise error
                w.capture = failed
                await w.consume_market()
                self.assertGreaterEqual(w.market_backoff_until-w.monotonic(), 122)
                self.assertGreater(w.rest_retry_until-w.monotonic(), 59)
                self.assertEqual(w.counts['demo_commission_get_attempts'], 1)
                self.assertEqual(w.market_latest[SYMBOLS[0]]['status'], 'UNAVAILABLE')
                self.assertFalse(w.cohort.inflight)
            finally:
                release(w)

    async def test_writer_failure_stops_and_reports_held_not_silently_committed(self):
        with tempfile.TemporaryDirectory() as root:
            w, at = make_worker(root)
            async def idle():
                await asyncio.Event().wait()
            w.contexts_loop = w.history_loop = w.websocket_loop = idle
            w.writer.append_batch = lambda rows: (_ for _ in ()).throw(OSError('fixture_disk_failure'))
            with self.assertRaises(OSError):
                await asyncio.wait_for(w.run(), 3)
            status = json.loads((w.runtime/'status.json').read_text())
            self.assertGreater(status['unflushed_audit_rows'], 0)
            self.assertEqual(status['durable_rows'], 0)
            self.assertEqual(status['shutdown_reason'], 'OSError')

    async def test_forming_frame_and_bootstrap_do_not_create_decisions(self):
        with tempfile.TemporaryDirectory() as root:
            w, at = make_worker(root)
            try:
                from research_lab.cpc_successor_v1.public_5m_feed_v2 import closed_ws_receipt
                self.assertIsNone(closed_ws_receipt(json.loads(FakeSocket.frame(SYMBOLS[0], False)),
                    symbol=SYMBOLS[0], received_at_ms=at[0]))
                self.assertEqual(w.core.take_batch(as_of_ms=at[0]), [])
                self.assertEqual(w.counts['closed_work_evaluated'], 0)
            finally:
                release(w)

    async def test_queue_overflow_and_large_status_visible_resource_stop(self):
        with tempfile.TemporaryDirectory() as root:
            w, at = make_worker(root)
            try:
                for i in range(192):
                    w.audit('BACKGROUND', i=i)
                with self.assertRaisesRegex(RuntimeError, 'backpressure'):
                    w.audit('BACKGROUND', i=193)
                w.process_closed(fixture_rows(SYMBOLS[0])[1])
                self.assertEqual(w.audit_queue.rows, 193)
                with self.assertRaisesRegex(RuntimeError, 'status_byte_bound'):
                    publish_status(w.runtime/'status.json', dict(data='x'*1048576))
                self.assertFalse((w.runtime/'status.json').exists())
            finally:
                release(w)

    async def test_network_capacity_wait_rechecks_deadline_before_actual_capture(self):
        with tempfile.TemporaryDirectory() as root:
            w, at = make_worker(root)
            try:
                await evaluate(w, SYMBOLS[:1])
                await w.pools.slots['network'].acquire()
                await w.pools.slots['network'].acquire()
                calls = []
                w.capture = lambda symbol: calls.append(symbol)
                task = asyncio.create_task(w.consume_market())
                await eventually(lambda: bool(w.cohort.inflight))
                at[0] = fixture_rows(SYMBOLS[0])[1]['close_time']+15001
                w.pools.slots['network'].release()
                w.pools.slots['network'].release()
                await task
                self.assertEqual(calls, [])
                self.assertIn('original_close_expired_before_capture', w.market_latest[SYMBOLS[0]]['reason_codes'])
            finally:
                release(w)

    async def test_two_network_owners_only_and_cancel_waits_for_underlying_capture(self):
        with tempfile.TemporaryDirectory() as root:
            w, at = make_worker(root)
            gate = threading.Event()
            calls = []
            def blocked(symbol):
                calls.append(symbol)
                gate.wait(2)
                return market(symbol, at[0])
            try:
                await evaluate(w, SYMBOLS[:3])
                w.capture = blocked
                tasks = [asyncio.create_task(w.consume_market()) for _ in range(3)]
                await eventually(lambda: len(calls) == 2)
                self.assertEqual(len(w.cohort.inflight), 2)
                self.assertFalse(await tasks[2])
                tasks[0].cancel()
                await asyncio.sleep(.01)
                self.assertFalse(tasks[0].done())
                gate.set()
                outcomes = await asyncio.gather(*tasks, return_exceptions=True)
                self.assertIsInstance(outcomes[0], asyncio.CancelledError)
                self.assertFalse(w.cohort.inflight)
            finally:
                gate.set()
                release(w)

    async def test_history_failure_counted_and_pending_market_has_priority(self):
        with tempfile.TemporaryDirectory() as root:
            w, at = make_worker(root)
            try:
                await evaluate(w, SYMBOLS[:1])
                w.repairs[SYMBOLS[1]] = 'GAP'
                calls = []
                def failed(symbol):
                    calls.append(symbol)
                    raise ValueError('fixture_history_unavailable')
                w.history_reader = failed
                task = asyncio.create_task(w.history_loop())
                await asyncio.sleep(.02)
                self.assertFalse(calls)
                w.jobs.clear()
                w.cohort.pending.clear()
                await eventually(lambda: bool(w.rest_error))
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                self.assertEqual(w.counts['public_history_get_attempts'], 1)
                self.assertIn(SYMBOLS[1], w.repairs)
            finally:
                release(w)

    async def test_context_failure_then_retry_and_hour_rollover_is_bounded(self):
        with tempfile.TemporaryDirectory() as root:
            w, at = make_worker(root)
            calls = []
            def reader(root, symbol, decision, cutoff):
                calls.append((symbol, decision))
                if len(calls) == 1:
                    raise ValueError('fixture_context_missing')
                return context(symbol)
            w.context_reader = reader
            try:
                task = asyncio.create_task(w.contexts_loop())
                await eventually(lambda: len(w.contexts) == 31)
                self.assertIn(SYMBOLS[0], w.context_errors)
                at[0] += 6000
                await eventually(lambda: len(w.contexts) == 32, seconds=2)
                self.assertFalse(w.context_errors)
                at[0] += 3600000
                await eventually(lambda: len(w.contexts) == 64, seconds=2)
                at[0] += 3600000
                await eventually(lambda: w.counts['contexts_captured'] >= 96, seconds=2)
                self.assertLessEqual(len(w.contexts), 64)
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            finally:
                release(w)

    async def test_policy_membership_authority_tampering_and_legacy_namespace_untouched(self):
        with tempfile.TemporaryDirectory() as root:
            at = inputs()['as_of_ms']
            sealed = membership(at)
            for key, value in (('orders_enabled', True), ('execution_authority', 'V4'),
                               ('symbols', list(SYMBOLS[:12]))):
                edited = copy.deepcopy(sealed)
                edited[key] = value
                edited['membership_sha256'] = digest({k: v for k, v in edited.items() if k != 'membership_sha256'})
                with self.assertRaises(ValueError):
                    validate_membership(edited, CoverageResources(), at_ms=at)
            with self.assertRaisesRegex(ValueError, 'age_invalid'):
                validate_membership(sealed, CoverageResources(), at_ms=at-1)
            self.assertEqual(validate_membership(sealed, CoverageResources(), at_ms=at+86400001), SYMBOLS)
            with self.assertRaisesRegex(ValueError, 'policy_version'):
                CoverageWorker(root, CoverageResources(), dict(FEED, orders_enabled=True),
                    inputs()['policy'], MARKET, sealed, clock=lambda: at, market_capture=lambda s: None)
            for scope in ('runtime_authority', 'execution_authority'):
                with self.assertRaisesRegex(ValueError, 'entry_authority'):
                    validate_contracts(FEED, dict(inputs()['policy'], **{scope: 'V4'}), MARKET)
                with self.assertRaisesRegex(ValueError, 'market_policy_authority'):
                    validate_contracts(FEED, inputs()['policy'], dict(MARKET, **{scope: 'V4'}))
            w, _ = make_worker(root)
            release(w)
            self.assertFalse((Path(root)/'research_lab/runtime/entry_v2_pilot').exists())
            self.assertFalse((Path(root)/'data_lake/cpc_successor/entry_v2_pilot').exists())
