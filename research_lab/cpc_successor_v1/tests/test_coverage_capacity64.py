"""Capacity contract, original deadline, original geometry and bounded pools."""
import asyncio
from decimal import Decimal
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from research_lab.cpc_successor_v1.coverage_resources_v2 import (CoverageResources,
    CoverageResources64, resource_profile, OwnedPools, ReservedAuditQueue)
from research_lab.cpc_successor_v1.coverage_cohort_v2 import CoverageCohort
from research_lab.cpc_successor_v1.run_coverage_feed_v2 import (CoverageWorker,
    validate_membership, validate_contracts, digest, FEED)
from research_lab.cpc_successor_v1.entry_market_capture_capacity64 import ReadOnlyMarketCapture64
from research_lab.cpc_successor_v1.entry_market_capture_v2 import MarketReadFailure
from research_lab.cpc_successor_v1.tests.test_coverage_worker_v2 import (fixture_rows,
    context, market, evaluate, release)
from research_lab.cpc_successor_v1.tests.test_entry_market_join_v2 import inputs
from research_lab.cpc_successor_v1.entry_market_join_v2 import join_entry_market

CONFIG = Path(__file__).resolve().parents[2]/'config'
MARKET = json.loads((CONFIG/'cpc_successor_market_scheduler_capacity64.json').read_text())
SYMBOLS = tuple('P%03dUSDT' % i for i in range(64))


def membership(at):
    value = dict(schema_version='CPCSuccessorCoverageMembershipV2', symbols=list(SYMBOLS),
        retained_symbols=list(SYMBOLS[:32]), added_symbols=list(SYMBOLS[32:]),
        parent_membership_sha256='f'*64, selected_at_ms=at, source_received_at_ms=at,
        selection='RETAIN_DEPLOYED32_PLUS32_HISTORY_DEMO_ELIGIBLE_LEXICAL_QUANTILES',
        host_weight_limit=2400, runtime_authority='NONE', execution_authority='NONE',
        eligible_for_execution=False, orders_enabled=False)
    value['membership_sha256'] = digest(value)
    return value


class Capacity64Tests(unittest.IsolatedAsyncioTestCase):
    def test_real_source_manifest_consumer_constructor_quiet_start_and_loss_both_profiles(self):
        from execution_layer_v4.successor_demo_consumer_v2 import Consumer
        from research_lab.cpc_successor_v1.signal_outbox_v2 import SignalPlanOutbox
        for name,size in (('cpc_successor_coverage_membership_v2_1.json',32),
                          ('cpc_successor_coverage_membership_capacity64.json',64)):
            with self.subTest(size=size),tempfile.TemporaryDirectory() as folder:
                root=Path(folder);relative='research_lab/config/'+name
                files={relative:json.loads((CONFIG/name).read_text()),
                    'research_lab/config/cpc_successor_operator_limits_v2.json':{},
                    'research_lab/config/cpc_successor_entry_window_v2.json':inputs()['policy'],
                    'execution_layer_v4/config/settings.json':{},
                    'execution_layer_v4/config/successor_demo_activation_v2.json':
                        dict(membership_path=relative,mode='ENTRY_DISABLED',orders_enabled=False)}
                for path,value in files.items():
                    target=root/path;target.parent.mkdir(parents=True,exist_ok=True)
                    target.write_text(json.dumps(value))
                with patch('execution_layer_v4.successor_demo_consumer_v2.DemoGateway') as gateway:
                    gateway.return_value.client.read_metrics.return_value = {}
                    gateway.return_value.quotes.status.return_value = {}
                    consumer=Consumer(root)
                    self.assertEqual(len(consumer.symbols),size)
                    self.assertEqual(consumer.membership,files[relative]['membership_sha256'])
                    activation=root/'execution_layer_v4/config/successor_demo_activation_v2.json'
                    activation.write_text(json.dumps(dict(files['execution_layer_v4/config/successor_demo_activation_v2.json'],
                        orders_enabled=True,mode='ACTIVE_DEMO')))
                    with patch('execution_layer_v4.successor_demo_consumer_v2.validate_activation'):
                        consumer.cycle()
                        self.assertEqual(consumer.handoff_state,'WAITING_FIRST_PUBLISHED_PLAN')
                        self.assertFalse(consumer.outbox_seen)
                        outbox=root/'research_lab/runtime/entry_v2_coverage/signal_plans.json'
                        SignalPlanOutbox(outbox,membership_sha256=consumer.membership,
                            entry_policy_sha256=consumer.entry_policy).publish([])
                        consumer.cycle()
                        self.assertTrue(consumer.outbox_seen)
                        self.assertEqual(consumer.handoff_state,'CURRENT_OUTBOX_VALIDATED')
                        outbox.unlink()
                        with self.assertRaises(FileNotFoundError):consumer.cycle()
                    consumer.gateway.submit_entry.assert_not_called()
                bad=files[relative];bad['symbols'][0]='UNAPPROVEDUSDT'
                (root/relative).write_text(json.dumps(bad))
                with patch('execution_layer_v4.successor_demo_consumer_v2.DemoGateway'),self.assertRaisesRegex(ValueError,'seal_required'):
                    Consumer(root)

    def test_profiles_sealed_and_legacy_unchanged(self):
        self.assertEqual(CoverageResources().symbols,32)
        self.assertEqual(CoverageResources().max_market_pairs_per_minute,6)
        resource = resource_profile(json.loads((CONFIG/'cpc_successor_coverage_resources_capacity64.json').read_text()))
        self.assertEqual(resource.symbols,64)
        for change in ({'symbols':128},{'max_close_delay_ms':16000},{'network_workers':5},{'orders_enabled':True}):
            with self.assertRaises(ValueError):
                CoverageResources64(**change)
        validate_contracts(FEED, inputs()['policy'], MARKET, resource)
        with self.assertRaises(ValueError):
            validate_contracts(FEED, inputs()['policy'], MARKET)

    def test_member_seal_duplicate_and_source_none(self):
        at=inputs()['as_of_ms']; value=membership(at)
        self.assertEqual(len(validate_membership(value,CoverageResources64(),at_ms=at)),64)
        for change in ({'orders_enabled':True},{'symbols':list(SYMBOLS[:-1])+[SYMBOLS[0]]},
                       {'selection':'PERFORMANCE_WINNERS'}):
            mutated={**value,**change}
            mutated['membership_sha256']=digest({k:v for k,v in mutated.items() if k!='membership_sha256'})
            with self.assertRaises(ValueError):
                validate_membership(mutated,CoverageResources64(),at_ms=at)

    def test_cohort_four_concurrent_sixteen_start_and_no_ttl_renewal(self):
        at=[300001]; mono=[1.]
        c=CoverageCohort(SYMBOLS,clock=lambda:at[0],monotonic=lambda:mono[0],resources=CoverageResources64())
        for symbol in SYMBOLS:
            c.offer(symbol,299999)
        for batch in range(4):
            admitted=[c.take() for _ in range(4)]
            self.assertTrue(all(r['status']=='MARKET_PAIR_ADMITTED' for r in admitted))
            self.assertTrue(all(r['original_deadline_ms']==314999 for r in admitted))
            self.assertEqual(c.take()['status'],'RESOURCE_DEFERRED')
            for row in admitted:
                c.complete(row['symbol'],row['close_time'])
        self.assertEqual(c.take()['status'],'RESOURCE_DEFERRED')
        at[0]=315000
        self.assertEqual(c.take()['status'],'NO_PENDING_CURRENT_COHORT')
        self.assertEqual(c.counts['EXPIRED'],48)

    async def test_64_actual_worker_receipts_geometry_outbox(self):
        at=[inputs()['as_of_ms']]
        with tempfile.TemporaryDirectory() as root:
            w=CoverageWorker(root,CoverageResources64(),FEED,inputs()['policy'],MARKET,membership(at[0]),
                clock=lambda:at[0],monotonic=lambda:1.,market_capture=lambda s:market(s,at[0]),
                source_budget=lambda:True)
            try:
                for symbol in SYMBOLS:
                    seed,_=fixture_rows(symbol)
                    w.core.seed(symbol,seed,as_of_ms=seed[-1]['received_at_ms'])
                    w.seeded.add(symbol)
                w.repairs.clear()
                await evaluate(w,SYMBOLS)
                self.assertEqual(len(w.last_results),64)
                self.assertEqual(w.core.snapshot()['max_cached_bars'],1536)
                # Drain audit before starting market publication. Both share the
                # audit executor; no history becomes a decision input.
                while w.audit_queue.rows:
                    batch=await w.audit_queue.get_batch()
                    w.writer.append_batch([json.loads(raw) for raw,_ in batch])
                    w.audit_queue.committed(batch)
                for _ in range(4):
                    await asyncio.gather(*(w.consume_market() for _ in range(4)))
                self.assertEqual(w.counts['market_capture_pairs_started'],16)
                outbox=json.loads((w.runtime/'signal_plans.json').read_text())
                self.assertEqual(len(outbox['plans']),16)
                self.assertTrue(all(p['expires_at_ms']==p['close_time']+15000 for p in outbox['plans']))
                geometry=join_entry_market(**inputs())['entry']
                self.assertTrue(all(Decimal(p['stop_price'])==Decimal(str(geometry['stop_price'])) for p in outbox['plans']))
                self.assertTrue(all(Decimal(p['target_price'])==Decimal(str(geometry['target_price'])) for p in outbox['plans']))
                self.assertFalse(outbox['orders_enabled'])
            finally:
                release(w)

    async def test_pool_slots_four_and_reserved_audit_128(self):
        pools=OwnedPools(CoverageResources64())
        try:
            self.assertEqual(pools.slots['network']._value,4)
            self.assertEqual(pools.executors['network']._max_workers,4)
        finally:
            pools.close()
        q=ReservedAuditQueue(CoverageResources64())
        for _ in range(384):
            q.put_nowait({'context':'small'})
        with self.assertRaises(RuntimeError):
            q.put_nowait({'context':'overflow'})
        for _ in range(128):
            q.put_nowait({'close':'small'},closed_event=True)
        self.assertEqual(q.rows,512)

    def test_pooled_reader_mainnet_private_and_write_rejected(self):
        from urllib.request import Request
        capture=ReadOnlyMarketCapture64({'base_url':'https://demo-fapi.binance.com'})
        try:
            for request in (Request('https://fapi.binance.com/fapi/v1/order'),
                            Request('https://demo-fapi.binance.com/fapi/v1/order'),
                            Request('https://demo-fapi.binance.com/fapi/v1/commissionRate',method='POST'),
                            Request('http://demo-fapi.binance.com/fapi/v1/commissionRate')):
                with self.assertRaises(MarketReadFailure):
                    capture.read(request,label='fixture')
            self.assertEqual(len(capture.sessions),0)
        finally:
            capture.close()

    def test_pooled_raw_read_decodes_compression_and_reuses_session(self):
        from urllib.request import Request
        capture=ReadOnlyMarketCapture64({'base_url':'https://demo-fapi.binance.com'})
        session=MagicMock();response=MagicMock()
        session.get.return_value.__enter__.return_value=response
        response.status_code=200;response.headers={'X-MBX-USED-WEIGHT-1M':'10'}
        response.raw.read.return_value=b'{"bids":[],"asks":[]}'
        try:
            with patch('requests.Session',return_value=session) as factory:
                for _ in range(2):
                    payload,weight,_=capture.read(Request('https://fapi.binance.com/fapi/v1/depth'),label='fixture')
                    self.assertEqual(weight,10);self.assertIsInstance(payload,dict)
                factory.assert_called_once()
                self.assertTrue(response.raw.decode_content)
                self.assertFalse(session.trust_env)
                self.assertEqual(len(capture.sessions),1)
        finally:
            capture.close()
