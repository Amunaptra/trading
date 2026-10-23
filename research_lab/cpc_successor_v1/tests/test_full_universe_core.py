"""Capacity is a resource claim, not a strategy or economic-success claim."""
import asyncio
from dataclasses import asdict
import copy
import json
import tempfile
import time
import unittest
from unittest.mock import patch, MagicMock
import pandas as pd

from research_lab.cpc_successor_v1.coverage_resources_v2 import CoverageResourcesFull, resource_profile
from research_lab.cpc_successor_v1.full_universe_contract_v2 import (
    full_universe_membership, validate_full_universe, current_public_universe,
    FULL_OUTBOX_PLANS, FULL_OUTBOX_BYTES, digest)
from research_lab.cpc_successor_v1.run_coverage_feed_v2 import CoverageWorker, FEED, canonical, publish_status
from research_lab.cpc_successor_v1.causal_structure import (
    build_causal_structure, build_causal_structures, _closed_4h, _validated_1h)
from research_lab.cpc_successor_v1.tests.test_causal_structure import bars
from research_lab.cpc_successor_v1.tests.test_coverage_worker_v2 import (
    fixture_rows, context, market, release, eventually, FakeSocket)
from research_lab.cpc_successor_v1.tests.test_entry_market_join_v2 import inputs
from research_lab.cpc_successor_v1.signal_outbox_v2 import read_current
from research_lab.cpc_successor_v1.entry_market_join_v2 import join_entry_market
from research_lab.cpc_successor_v1.tests.test_source_bridge import observations
from research_lab.cpc_successor_v1.source_bridge import build_structure_from_public_observations
from research_lab.cpc_successor_v1.entry_context_v2 import capture_closed_context
from tools.probe_coverage_components_v2 import relabel

MARKET = dict(schema_version='CPCSuccessorMarketSchedulerPolicyV2FullUniverse',
    runtime_authority='NONE', execution_authority='NONE', orders_enabled=False,
    eligible_for_execution=False, max_inflight=4, max_pending=1024,
    max_captures_per_minute=64, diagnostic_notional_usdt=100.)


def universe(count, at):
    return dict(schema_version='SharedPublicUniverseV1', market_environment='binance_usdm_public',
        received_at_ms=at, symbols=['P%04dUSDT' % i for i in range(count)],
        raw_payload={'rateLimits':[dict(rateLimitType='REQUEST_WEIGHT', interval='MINUTE',
                                      intervalNum=1, limit=2400)]})


class FullUniverseTests(unittest.IsolatedAsyncioTestCase):
    def test_rich522_ui_actual_disk_size_atomic_projection_preserves_fields(self):
        at=inputs()['as_of_ms']
        scope=universe(522,at)
        with tempfile.TemporaryDirectory() as root:
            w=CoverageWorker(root,CoverageResourcesFull(symbols=522),FEED,inputs()['policy'],MARKET,
                full_universe_membership(scope,at),clock=lambda:at,market_capture=lambda s:market(s,at))
            try:
                joined=join_entry_market(**inputs())
                close=joined['source']['latest_close_time']
                for index,symbol in enumerate(w.symbols):
                    sides={}
                    for side in ('long','short'):
                        entry=relabel(joined['entry'],symbol)
                        entry.update(side=side,work_close_time=close)
                        sides[side]=entry
                    w.last_results[symbol]=dict(close_time=close,evaluated_at_ms=at,
                        close_to_evaluation_ms=200,results=sides,market_admission='PENDING_CURRENT_COHORT')
                    # Market observations persist across cohorts: eventually
                    # every member may have one, not just current64 captures.
                    w.market_latest[symbol]=dict(symbol=symbol,close_time=close,completed_at_ms=at,
                        job_id='a'*64,status='CURRENT_MARKET_EVALUATED',reason_codes=['current_market_join_completed'],
                        joins={'long':relabel(joined,symbol)},close_to_join_ms=200)
                original=copy.deepcopy(w.snapshot())
                projection=w.ui_snapshot(original)
                path=w.runtime/'status_ui.json'
                publish_status(path,projection,1048576,True)
                self.assertLess(path.stat().st_size,1048576)
                self.assertEqual(json.loads(path.read_text()),json.loads(json.dumps(projection)))
                self.assertEqual(original,w.snapshot())
                self.assertEqual(len(projection['latest_results']),522)
                entry=projection['latest_results'][w.symbols[0]]['results']['long']
                for key in ('symbol','side','work_close_time','runtime_authority','execution_authority',
                            'eligible_for_execution','status','reason_codes','regime_context'):
                    self.assertIn(key,entry)
                observation=projection['market_scheduler']['latest_results'][w.symbols[0]]['joins']['long']
                for key in ('entry_vwap','stop_price','target_price','entry_extension_r','remaining_target_space_r'):
                    self.assertEqual(observation['current_geometry'][key],joined['current_geometry'][key])
                for key in ('symbol','side','runtime_authority','execution_authority','eligible_for_execution',
                            'estimated_cost_r','cost_adjusted_target_r'):
                    self.assertEqual(observation['cost'][key],joined['cost'][key] if key!='symbol' else w.symbols[0])
            finally:
                release(w)

    def test_status_bound_measures_written_bytes_and_preserves_previous_on_failure(self):
        with tempfile.TemporaryDirectory() as root:
            path=__import__('pathlib').Path(root)/'status_ui.json'
            publish_status(path,dict(state='before'),1048576,True)
            before=path.read_bytes()
            # Indentation is material with many scalar rows: previous canonical
            # admission wrongly permitted the larger physical file.
            value={'rows':[{'item':'x'*10} for _ in range(40000)]}
            self.assertLess(len(canonical(value)),1048576)
            self.assertGreater(len((json.dumps(value,indent=2)+'\n').encode()),1048576)
            with self.assertRaisesRegex(RuntimeError,'byte_bound'):
                publish_status(path,value)
            self.assertEqual(path.read_bytes(),before)
            publish_status(path,value,1048576,True)
            self.assertLess(path.stat().st_size,1048576)
            with self.assertRaisesRegex(RuntimeError,'byte_bound'):
                publish_status(path,dict(payload='x'*1048576),1048576,True)

    async def test_full_ws_shards_ack_all_and_preserves_pre_ack_receipt_time(self):
        at = [inputs()['as_of_ms']]
        scope = universe(1024,at[0])
        with tempfile.TemporaryDirectory() as root:
            w=CoverageWorker(root,CoverageResourcesFull(),FEED,inputs()['policy'],MARKET,
                full_universe_membership(scope,at[0]),clock=lambda:at[0],market_capture=lambda s:market(s,at[0]))
            class Socket:
                def __init__(self):
                    self.queue=asyncio.Queue()
                    self.sent=[]
                    self.times=[]
                async def __aenter__(self):
                    return self
                async def __aexit__(self,*_):
                    return False
                async def send(self,raw):
                    message=json.loads(raw)
                    self.sent.append(message)
                    self.times.append(time.monotonic())
                    if self is sockets[0]:
                        await self.queue.put(FakeSocket.frame(w.symbols[0]))
                    else:
                        await self.queue.put(json.dumps(dict(id=message['id'],result=None)))
                async def recv(self):
                    return await self.queue.get()
            sockets=[]
            def factory(*args,**kwargs):
                socket=Socket()
                sockets.append(socket)
                return socket
            w.connect_factory=factory
            task=asyncio.create_task(w.websocket_loop())
            try:
                await eventually(lambda:len(sockets)==35 and w.symbols[0] in w.last_frames)
                self.assertFalse(w.acked)
                self.assertEqual(w.counts['closed_events'],0)
                at[0]+=123
                await sockets[0].queue.put(json.dumps(dict(id=1,result=None)))
                await eventually(lambda:w.acked,seconds=5)
                messages=[message for socket in sockets for message in socket.sent]
                self.assertEqual(len(messages),35)
                self.assertTrue(all(len(m['params'])<=30 for m in messages))
                self.assertEqual(sum(len(m['params']) for m in messages),1024)
                params=[param for message in messages for param in message['params']]
                self.assertEqual(len(set(params)),1024)
                receipt=next(iter(w.core._bars[w.symbols[0]].values()))
                self.assertEqual(receipt['received_at_ms'],at[0]-123)
                self.assertEqual(w.counts['closed_events'],1)
            finally:
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
                release(w)

    async def test_full_ws_unknown_ack_never_confirms_and_reconnects(self):
        at=inputs()['as_of_ms']
        scope=universe(522,at)
        with tempfile.TemporaryDirectory() as root:
            w=CoverageWorker(root,CoverageResourcesFull(symbols=522),FEED,inputs()['policy'],MARKET,
                full_universe_membership(scope,at),clock=lambda:at,market_capture=lambda s:market(s,at))
            class Socket:
                async def __aenter__(self):return self
                async def __aexit__(self,*_):return False
                async def send(self,raw):pass
                async def recv(self):
                    await asyncio.sleep(.01)
                    return json.dumps(dict(id=999,result=None))
            w.connect_factory=lambda *a,**k:Socket()
            task=asyncio.create_task(w.websocket_loop())
            try:
                await eventually(lambda:w.counts['ws_reconnects']>=1)
                self.assertFalse(w.acked)
                self.assertEqual(w.last_error,'coverage_full_subscription_ack_invalid')
                await eventually(lambda:w.counts['ws_connection_attempts']>18,seconds=3)
                self.assertFalse(w.acked)
            finally:
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
                release(w)

    def test_exact_entire_universe_no_demo_or_history_filter(self):
        raw = universe(522, 1000)
        manifest = full_universe_membership(raw, 1001)
        self.assertEqual(validate_full_universe(manifest), tuple(raw['symbols']))
        self.assertEqual(manifest['retained_symbols'], [])
        self.assertEqual(resource_profile(asdict(CoverageResourcesFull(symbols=522))).symbols, 522)
        invalid = copy.deepcopy(manifest)
        invalid['symbols'].pop()
        with self.assertRaises(ValueError):
            validate_full_universe(invalid)
        with self.assertRaises(ValueError):
            CoverageResourcesFull(symbols=1025)
        with self.assertRaises(ValueError):
            CoverageResourcesFull(network_workers=32)

    def test_raw_public_metadata_cannot_include_settling_or_delivery(self):
        raw = universe(1, 1000)
        raw['raw_payload']['symbols'] = [dict(symbol=raw['symbols'][0], status='SETTLING',
            quoteAsset='USDT', contractType='PERPETUAL')]
        with self.assertRaisesRegex(ValueError, 'not_exact'):
            current_public_universe(raw, 1001)

    def test_exact_canonical_crypto_perpetual_margin_and_declared_stable_exclusions(self):
        raw = universe(1,1000)
        base = dict(status='TRADING', quoteAsset='USDT', marginAsset='USDT',
                    contractType='PERPETUAL', underlyingType='COIN')
        raw['stable_base_exclusions'] = ['USDC']
        raw['raw_payload']['symbols'] = [dict(base,symbol=raw['symbols'][0]),
            dict(base,symbol='ALLUSDT',underlyingType='INDEX'),
            dict(base,symbol='BTCDOMUSDT',underlyingType='INDEX'),
            dict(base,symbol='USDCUSDT'),dict(base,symbol='BADMARGINUSDT',marginAsset='USDC')]
        self.assertEqual(current_public_universe(raw,1001)[0],tuple(raw['symbols']))
        manifest=full_universe_membership(raw,1001)
        self.assertEqual(manifest['symbols'],raw['symbols'])

    def test_shared_directional_computation_identical_and_causal(self):
        for drift in (.0007, -.0007):
            data = bars(drift=drift)
            decision = data[-1]['close_time']
            both = build_causal_structures(symbol='BTCUSDT', decision_time=decision, closed_1h_bars=data)
            for side in ('long', 'short'):
                original = build_causal_structure(symbol='BTCUSDT', side=side,
                    decision_time=decision, closed_1h_bars=data)
                self.assertEqual(both[side], original)
            future = build_causal_structures(symbol='BTCUSDT', decision_time=decision-3600000,
                                             closed_1h_bars=data)
            self.assertTrue(all(v['status'] == 'UNAVAILABLE' for v in future.values()))

    def test_vector_four_hour_exact_legacy_aggregation_all_utc_offsets(self):
        for offset in range(4):
            rows = bars()
            for row in rows:
                row['open_time'] += offset*3600000
                row['close_time'] += offset*3600000
                row['quote_volume'] += .017 + (row['open_time'] % 31)*.003
            frame = _validated_1h(rows,rows[-1]['close_time'])
            expected = []
            for _, group in frame.assign(bucket=frame['open_time']//14400000).groupby('bucket',sort=True):
                group=group.sort_values('open_time')
                if len(group)!=4:
                    continue
                expected.append(dict(open_time=int(group.iloc[0]['open_time']),
                    close_time=int(group.iloc[-1]['close_time']), open=float(group.iloc[0]['open']),
                    high=float(group['high'].max()), low=float(group['low'].min()),
                    close=float(group.iloc[-1]['close']), quote_volume=float(group['quote_volume'].sum())))
            pd.testing.assert_frame_equal(_closed_4h(frame),pd.DataFrame(expected),check_exact=True)

    def test_context_reader_matches_existing_canonical_bridge(self):
        rows = observations()
        decision = rows[-1]['close_time']
        at = rows[-1]['received_at_ms']
        store = MagicMock()
        store.__enter__.return_value = store
        store.db.execute.return_value = [(json.dumps(r),) for r in rows]
        with patch('research_lab.cpc_successor_v1.entry_context_v2.SharedPublicStore', return_value=store):
            result, _ = capture_closed_context('.', 'BTCUSDT', decision, at)
        for side in ('long', 'short'):
            old = build_structure_from_public_observations(symbol='BTCUSDT', side=side,
                decision_time=decision, as_of_ms=at, observations=rows)
            self.assertEqual(result[side],old)

    async def test_522_actual_close_evaluation_64_simultaneous_candidates_original_ttl(self):
        initial = inputs()['as_of_ms']
        started = time.monotonic()
        clock = lambda: initial + int((time.monotonic()-started)*1000)
        scope = universe(522, initial)
        membership = full_universe_membership(scope, initial)
        with tempfile.TemporaryDirectory() as root:
            w = CoverageWorker(root, CoverageResourcesFull(symbols=522), FEED, inputs()['policy'],
                MARKET, membership, clock=clock, market_capture=lambda s: market(s,clock()),
                source_budget=lambda:True)
            tasks = []
            try:
                for symbol in w.symbols:
                    seed, live = fixture_rows(symbol)
                    w.core.seed(symbol, seed, as_of_ms=seed[-1]['received_at_ms'])
                    w.seeded.add(symbol)
                    args = relabel(inputs(), symbol)
                    w.contexts[(symbol,args['structure']['decision_time'])] = context(symbol)
                    w.process_closed(live)
                w.repairs.clear()
                tasks.append(asyncio.create_task(w.pattern_loop()))
                tasks.append(asyncio.create_task(w.audit_loop()))
                await eventually(lambda: len(w.last_results) == 522, seconds=10)
                self.assertLess(max(r['close_to_evaluation_ms'] for r in w.last_results.values()), 15000)
                for _ in range(16):
                    await asyncio.gather(*(w.consume_market() for _ in range(4)))
                self.assertEqual(w.counts['market_capture_pairs_started'], 64)
                plans = read_current(w.runtime/'signal_plans.json',
                    membership_sha256=membership['membership_sha256'], entry_policy_sha256=w.entry_policy_hash,
                    now_ms=clock(), max_plans=FULL_OUTBOX_PLANS, max_bytes=FULL_OUTBOX_BYTES)
                self.assertEqual(len(plans), 64)
                self.assertTrue(all(p['expires_at_ms'] == p['close_time']+15000 for p in plans))
                self.assertTrue(all(p['stop_price'] == plans[0]['stop_price'] and
                                    p['target_price'] == plans[0]['target_price'] for p in plans))
                self.assertLess(time.monotonic()-started, 15)
                self.assertEqual(w.cohort.take()['status'], 'RESOURCE_DEFERRED')
                snapshot = w.snapshot()
                self.assertLess(len(canonical(w.ui_snapshot(snapshot))), 1048576)
                publish_status(w.runtime/'status.json', snapshot, 8388608)
                changed = copy.deepcopy(scope)
                changed['symbols'].pop(0)
                w.reconcile_public_membership(changed)
                self.assertIn(scope['symbols'][0],w.inactive_symbols)
                self.assertEqual(w.membership['membership_sha256'], membership['membership_sha256'])
                self.assertNotIn(scope['symbols'][0], w.repairs)
                self.assertNotIn(scope['symbols'][0], w.jobs)
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                release(w)

    async def test_1024_missing_context_isolation_and_status_bounds(self):
        at = inputs()['as_of_ms']
        scope = universe(1024, at)
        with tempfile.TemporaryDirectory() as root:
            w = CoverageWorker(root,CoverageResourcesFull(),FEED,inputs()['policy'],MARKET,
                full_universe_membership(scope,at),clock=lambda:at,
                market_capture=lambda s:market(s,at), source_budget=lambda:True)
            task = None
            try:
                for symbol in w.symbols:
                    seed, live = fixture_rows(symbol)
                    w.core.seed(symbol,seed,as_of_ms=seed[-1]['received_at_ms'])
                    w.process_closed(live)
                task = asyncio.create_task(w.pattern_loop())
                await eventually(lambda:len(w.last_results)==1024,seconds=10)
                self.assertEqual(w.counts['market_capture_pairs_started'],0)
                self.assertEqual(len(w.snapshot()['missing_context_symbols']),1024)
                self.assertLess(len(canonical(w.ui_snapshot(w.snapshot()))),1048576)
                self.assertEqual(w.core.snapshot()['max_cached_bars'],24576)
            finally:
                if task:
                    task.cancel()
                    await asyncio.gather(task,return_exceptions=True)
                release(w)
