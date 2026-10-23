"""Sealed32/64 bounded UI contract: no runtime or exchange authority."""
import importlib.util
import json
import tempfile
import time
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('coverage_ui_app', ROOT/'execution_layer_v4/ui/app.py')
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)
MANIFEST = json.loads((ROOT/'research_lab/config/cpc_successor_coverage_membership_v2_1.json').read_text())


class CoverageUiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.runtime = self.root/'runtime'
        (self.runtime/'entry_v2_coverage').mkdir(parents=True)
        (self.root/'config').mkdir()
        (self.root/'config/cpc_successor_coverage_membership_v2_1.json').write_text(json.dumps(MANIFEST))
        self.path = self.runtime/'entry_v2_coverage/status.json'
        self.now = int(time.time()*1000)
        self.close = self.now-2000
        self.none = dict(runtime_authority='NONE', execution_authority='NONE', eligible_for_execution=False)
        self.source = dict(self.none, schema_version='CPCSuccessorCoverageStatusV2',
            orders_enabled=False, exchange_writes=0, economic_validation=False,
            symbols=MANIFEST['symbols'], membership_sha256=MANIFEST['membership_sha256'],
            generated_at_ms=self.now, started_at_ms=self.now-3600000,
            connected=True, subscription_acknowledged=True, health_state='HEALTHY_SOURCE',
            health_reasons=[], missing_context_symbols=[], counters=dict(closed_work_evaluated=64),
            latest_results={}, market_scheduler=dict(self.none, orders_enabled=False,
                latest_results={}, pending=0, inflight=0))
        self.symbol = MANIFEST['symbols'][0]
        self.entry = dict(self.none, symbol=self.symbol, side='long', work_close_time=self.close,
                          status='ENTRY_WINDOW_OBSERVED', reason_codes=['closed_5m_breakout'],
                          regime_context=dict(direction='UP', confidence=.3))
        self.source['latest_results'][self.symbol] = dict(close_time=self.close,
            close_to_evaluation_ms=500, results=dict(long=self.entry))
        self.cost = dict(self.none, symbol=self.symbol, side='long', estimated_cost_r=.1,
                         cost_adjusted_target_r=1.9)
        self.source['market_scheduler']['latest_results'][self.symbol] = dict(close_time=self.close,
            completed_at_ms=self.now-1000, status='CURRENT_MARKET_EVALUATED', reason_codes=[],
            joins=dict(long=dict(status='ENTRY_MARKET_WINDOW_OBSERVED', reason_codes=[], cost=self.cost,
                current_geometry=dict(entry_vwap=10, stop_price=9, target_price=12))))
        self.patcher = patch.object(APP, 'RESEARCH_RUNTIME', self.runtime)
        self.patcher.start()
        self.real_v4_root=APP.ROOT
        self.root_patcher=patch.object(APP,'ROOT',self.root/'v4')
        self.root_patcher.start()
        self.write()

    def write(self):
        self.path.write_text(json.dumps(self.source), encoding='utf-8')

    def tearDown(self):
        self.patcher.stop()
        self.root_patcher.stop()
        self.temp.cleanup()

    def test_capacity64_approved_manifest_projection_and_seal(self):
        from research_lab.cpc_successor_v1.tests.test_coverage_capacity64 import membership
        manifest=membership(self.now)
        path=self.root/'config/cpc_successor_coverage_membership_capacity64.json'
        path.write_text(json.dumps(manifest))
        v4=self.root/'v4';(v4/'config').mkdir(parents=True)
        policy=dict(membership_path='research_lab/config/cpc_successor_coverage_membership_capacity64.json',
                    membership_sha256=manifest['membership_sha256'])
        (v4/'config/successor_demo_activation_v2.json').write_text(json.dumps(policy))
        self.source.update(symbols=manifest['symbols'],membership_sha256=manifest['membership_sha256'],
                           latest_results={},market_scheduler=dict(self.none,orders_enabled=False,
                           latest_results={},pending=0,inflight=0))
        self.write()
        with patch.object(APP,'ROOT',v4):
            result=APP.coverage_overview_payload()
            self.assertTrue(result['source_available'],result)
            self.assertEqual(result['symbol_count'],64)
            self.assertEqual(len(result['rows']),128)
            self.assertEqual(result['context_ready_count'],64)
            self.source['membership_sha256']='wrong';self.write()
            self.assertFalse(APP.coverage_overview_payload()['source_available'])

    def test_survivors63_manifest_projection_and_removed_name_absent(self):
        manifest=json.loads((ROOT/'research_lab/config/cpc_successor_coverage_membership_survivors63.json').read_text())
        relative='research_lab/config/cpc_successor_coverage_membership_survivors63.json'
        (self.root/'config'/relative.rsplit('/',1)[-1]).write_text(json.dumps(manifest))
        v4=self.root/'v4';(v4/'config').mkdir(parents=True)
        (v4/'config/successor_demo_activation_v2.json').write_text(json.dumps(dict(
            membership_path=relative,membership_sha256=manifest['membership_sha256'])))
        self.source.update(symbols=manifest['symbols'],membership_sha256=manifest['membership_sha256'],
            latest_results={},market_scheduler=dict(self.none,orders_enabled=False,latest_results={},pending=0,inflight=0))
        self.write()
        result=APP.coverage_overview_payload()
        self.assertTrue(result['source_available'],result)
        self.assertEqual(result['symbol_count'],63)
        self.assertEqual(len(result['rows']),126)
        self.assertNotIn('1000000BOBUSDT',str(result['rows']))

    def full_snapshot(self):
        from research_lab.cpc_successor_v1.full_universe_contract_v2 import full_universe_membership
        symbols=['P%04dUSDT'%i for i in range(522)]
        universe=dict(schema_version='SharedPublicUniverseV1',market_environment='binance_usdm_public',
            received_at_ms=self.now,symbols=symbols,raw_payload=dict(rateLimits=[dict(
                rateLimitType='REQUEST_WEIGHT',interval='MINUTE',intervalNum=1,limit=2400)]))
        manifest=full_universe_membership(universe,self.now)
        relative='research_lab/config/cpc_successor_coverage_membership_full_universe.json'
        (self.root/'config'/relative.rsplit('/',1)[-1]).write_text(json.dumps(manifest))
        v4=self.root/'v4';(v4/'config').mkdir(parents=True)
        (v4/'config/successor_demo_activation_v2.json').write_text(json.dumps(dict(
            membership_path=relative,membership_sha256=manifest['membership_sha256'])))
        self.source.update(symbols=symbols,membership_sha256=manifest['membership_sha256'],
            latest_results={},market_scheduler=dict(self.none,orders_enabled=False,latest_results={},pending=0,inflight=0),
            symbol_eligibility={symbols[0]:dict(demo_compatibility='UNSUPPORTED',reason_codes=['demo_symbol_not_tradeable'])})
        compact=self.path.with_name('status_ui.json')
        compact.write_text(json.dumps(self.source))
        return compact,symbols

    def test_full_universe_compact_only_paginated_filtered_and_demo_support_honest(self):
        compact,symbols=self.full_snapshot()
        # Heavy source is deliberately unusable: full UI must never read it.
        self.path.write_text('x'*(1024*1024+1))
        result=APP.coverage_overview_payload()
        self.assertTrue(result['source_available'],result)
        self.assertEqual(result['symbol_count'],522)
        self.assertEqual(len(result['rows']),100)
        self.assertEqual(result['row_page']['total_symbols'],522)
        self.assertEqual(result['rows'][0]['demo_compatibility'],'UNSUPPORTED')
        self.assertEqual(result['rows'][2]['demo_compatibility'],'UNKNOWN')
        self.assertEqual(result['demo_unsupported_symbol_count'],1)
        second=APP.coverage_overview_payload(offset=50)
        self.assertEqual(second['rows'][0]['symbol'],symbols[50])
        exact=APP.coverage_overview_payload(symbol_filter=symbols[-1])
        self.assertEqual(len(exact['rows']),2)
        self.assertEqual(exact['rows'][0]['symbol'],symbols[-1])
        self.assertLess(len(json.dumps(result)),256*1024)
        compact.unlink()
        self.assertFalse(APP.coverage_overview_payload()['source_available'])

    def test_full_compact_bound_and_seal_failure_no_heavy_fallback(self):
        compact,_=self.full_snapshot()
        compact.write_text('x'*(2*1024*1024+1))
        self.assertIn('snapshot_size_bound',APP.coverage_overview_payload()['diagnostics'])

    def test_full_legacy_pretty_encoding_keeps_one_mib_logical_bound(self):
        compact,_=self.full_snapshot()
        self.source['encoding_fixture']=['']*160000
        compact.write_text(json.dumps(self.source,indent=2))
        self.assertGreater(compact.stat().st_size,1024*1024)
        self.assertLess(compact.stat().st_size,2*1024*1024)
        self.assertTrue(APP.coverage_overview_payload()['source_available'])
        self.source['encoding_fixture']='x'*(1024*1024)
        compact.write_text(json.dumps(self.source,separators=(',',':')))
        self.assertIn('snapshot_size_bound',APP.coverage_overview_payload()['diagnostics'])

    def test_full_inactive_and_missing_context_explicit_unavailable(self):
        compact,symbols=self.full_snapshot()
        self.source.update(inactive_symbols={symbols[0]:'NO_LONGER_CURRENT_PUBLIC_TRADING_PERPETUAL'},
            missing_context_symbols=[symbols[1]],context_errors={symbols[1]:'history_short'})
        compact.write_text(json.dumps(self.source))
        result=APP.coverage_overview_payload()
        self.assertEqual(result['rows'][0]['reason_codes'],['symbol_no_longer_public_trading'])
        self.assertEqual(result['rows'][2]['reason_codes'],['context_warming_or_unavailable','history_short'])
        self.assertEqual(result['latest_unavailable_symbol_count'],2)

    def test_full_api_pagination_invalid_page_is400(self):
        self.full_snapshot()
        client=APP.create_app().test_client()
        response=client.get('/api/cpc/coverage/overview?offset=500&limit=100&symbol=P')
        self.assertEqual(response.status_code,200)
        self.assertEqual(len(response.json['rows']),44)
        self.assertEqual(response.json['row_page']['offset'],500)
        self.assertEqual(client.get('/api/cpc/coverage/overview?offset=invalid').status_code,400)

    def test_full_demo_binding_mismatch_is_not_active_authority(self):
        self.full_snapshot()
        path=self.root/'v4/runtime/successor_demo_consumer_v2.json';path.parent.mkdir(parents=True)
        execution=dict(schema_version='SuccessorV4DemoConsumerStatusV2',
            environment='binance_futures_demo',execution_authority='V4_DEMO_SUCCESSOR_V2',
            generated_at_ms=self.now,state='ACTIVE_DEMO',orders_enabled=True,active_reservations=[],
            membership_sha256='old-seal',symbol_count=63)
        path.write_text(json.dumps(execution))
        result=APP.coverage_overview_payload()
        self.assertTrue(result['source_available'])
        self.assertFalse(result['demo_execution']['available'])
        execution.update(membership_sha256=result['membership_sha256'],symbol_count=522)
        path.write_text(json.dumps(execution))
        self.assertTrue(APP.coverage_overview_payload()['demo_execution']['orders_enabled'])

    def test_actual_core_compact_projection_identity_and_numeric_market_join(self):
        from research_lab.cpc_successor_v1.run_coverage_feed_v2 import CoverageWorker
        compact,symbols=self.full_snapshot()
        entry=dict(self.entry,symbol=symbols[0])
        cost=dict(self.cost,symbol=symbols[0],bulky_evidence=dict(book=['x']*10000))
        self.source['latest_results'][symbols[0]]=dict(close_time=self.close,
            close_to_evaluation_ms=500,results=dict(long=entry))
        self.source['market_scheduler']['latest_results'][symbols[0]]=dict(close_time=self.close,
            completed_at_ms=self.now-1000,status='CURRENT_MARKET_EVALUATED',reason_codes=[],
            joins=dict(long=dict(status='ENTRY_MARKET_WINDOW_OBSERVED',reason_codes=[],cost=cost,
                current_geometry=dict(entry_vwap=10,stop_price=9,target_price=12))))
        projection=CoverageWorker.ui_snapshot(None,self.source)
        self.assertNotIn('bulky_evidence',projection['market_scheduler']['latest_results'][symbols[0]]['joins']['long']['cost'])
        compact.write_text(json.dumps(projection))
        result=APP.coverage_overview_payload()
        self.assertTrue(result['source_available'],result)
        self.assertEqual(result['rows'][0]['status'],'ENTRY_WINDOW_OBSERVED')
        self.assertEqual(result['market_rows'][0]['entry'],10)
        self.assertEqual(result['market_rows'][0]['estimated_cost_r'],.1)

    def test_bounded_projection_no_history_database_or_exchange(self):
        with (patch.object(APP, 'read_jsonl_tail', side_effect=AssertionError('history')),
             patch.object(APP.sqlite3, 'connect', side_effect=AssertionError('database')),
             patch.object(APP, 'load_binance_client', side_effect=AssertionError('exchange'))):
            d = APP.coverage_overview_payload()
        self.assertEqual(d['health_state'], 'HEALTHY_SOURCE')
        self.assertEqual(len(d['rows']), 64)
        self.assertEqual(d['context_ready_count'], 32)
        self.assertEqual(d['market_rows'][0]['entry'], 10)
        self.assertTrue(d['market_rows'][0]['window_fresh'])
        self.assertFalse(d['eligible_for_execution'])
        self.assertFalse(d['orders_enabled'])

    def test_demo_attempt_reasons_bounded_and_independent_of_source_authority(self):
        path=self.root/'v4/runtime/successor_demo_consumer_v2.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(schema_version='SuccessorV4DemoConsumerStatusV2',
            environment='binance_futures_demo',execution_authority='V4_DEMO_SUCCESSOR_V2',
            generated_at_ms=self.now,state='ACTIVE_DEMO',orders_enabled=True,active_reservations=[],
            recent_attempts=[dict(symbol='BRUSDT',status='REJECTED',reason='demo_spread_above_existing_cap')]*8,
            demo_quotes=dict(connected=True,fresh_symbol_count=30,symbol_count=32),
            demo_read_metrics=dict(requests=7,retries=1,deadline_exhausted=0))))
        with patch.object(APP.sqlite3,'connect',side_effect=AssertionError('history_db')):
            d=APP.coverage_overview_payload()
        self.assertFalse(d['orders_enabled'])
        self.assertTrue(d['demo_execution']['orders_enabled'])
        self.assertEqual(len(d['demo_execution']['recent_attempts']),8)
        self.assertEqual(d['demo_execution']['demo_read_metrics']['retries'],1)

    def test_demo_missing_status_is_not_exchange_disconnect(self):
        execution=APP.coverage_overview_payload()['demo_execution']
        self.assertEqual(execution['state'],'STATUS_UNAVAILABLE')
        self.assertEqual(execution['diagnostics'],['demo_consumer_status_missing'])
        self.assertFalse(execution['available'])
        self.assertFalse(execution['orders_enabled'])

    def test_demo_published_during_source_projection_is_not_future(self):
        path=self.root/'v4/runtime/successor_demo_consumer_v2.json';path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(schema_version='SuccessorV4DemoConsumerStatusV2',
            environment='binance_futures_demo',execution_authority='V4_DEMO_SUCCESSOR_V2',
            generated_at_ms=self.now+500,state='ACTIVE_DEMO',orders_enabled=True,active_reservations=[])))
        with patch.object(APP.time,'time',side_effect=[self.now/1000,(self.now+1000)/1000]):
            execution=APP.coverage_overview_payload()['demo_execution']
        self.assertTrue(execution['available'])
        self.assertTrue(execution['orders_enabled'])
        self.assertEqual(execution['diagnostics'],[])

    def test_demo_invalid_bounded_status_reasons_and_recovery(self):
        path=self.root/'v4/runtime/successor_demo_consumer_v2.json'
        path.parent.mkdir(parents=True)
        good=dict(schema_version='SuccessorV4DemoConsumerStatusV2',environment='binance_futures_demo',
            execution_authority='V4_DEMO_SUCCESSOR_V2',generated_at_ms=self.now,state='ACTIVE_DEMO',
            orders_enabled=True,active_reservations=[])
        cases=[('{secret','demo_consumer_status_json_invalid'),
               ('x'*(1024*1024+1),'snapshot_size_bound'),
               ('[]','snapshot_object_required'),
               (json.dumps(dict(good,generated_at_ms=self.now-21000)),'demo_consumer_status_stale_or_future'),
               (json.dumps(dict(good,generated_at_ms=self.now+2000)),'demo_consumer_status_stale_or_future'),
               (json.dumps(dict(good,environment='mainnet')),'demo_consumer_status_invalid')]
        for raw,reason in cases:
            with self.subTest(reason=reason):
                path.write_text(raw)
                execution=APP.coverage_overview_payload()['demo_execution']
                self.assertEqual(execution['state'],'STATUS_UNAVAILABLE')
                self.assertEqual(execution['diagnostics'],[reason])
                self.assertFalse(execution['available'])
                self.assertFalse(execution['orders_enabled'])
        path.write_text(json.dumps(good))
        execution=APP.coverage_overview_payload()['demo_execution']
        self.assertTrue(execution['available'])
        self.assertTrue(execution['orders_enabled'])
        self.assertEqual(execution['diagnostics'],[])

    def test_demo_os_errors_do_not_leak_paths_or_claim_disconnect(self):
        original=Path.open
        for error,reason in [(PermissionError('private-secret-path'),'demo_consumer_status_unreadable'),
                             (OSError('private-secret-path'),'demo_consumer_status_io_error')]:
            def opened(path,*args,**kwargs):
                if path.name=='successor_demo_consumer_v2.json': raise error
                return original(path,*args,**kwargs)
            with patch.object(Path,'open',opened):
                execution=APP.coverage_overview_payload()['demo_execution']
                self.assertEqual(execution['diagnostics'],[reason])
                self.assertNotIn('private-secret-path',json.dumps(execution))
                self.assertFalse(execution['orders_enabled'])

    def test_large_repeated_recorder_history_projects_small_without_false_unavailable(self):
        path=self.root/'v4/runtime/successor_demo_consumer_v2.json';path.parent.mkdir(parents=True)
        evidence=dict(writer_alive=True,error=None,gap_count=33,
            recent_gaps=[dict(reason='fixture_'+'x'*200,lost_record_count=None)]*32,
            recording_quota_bytes=256*1024**3,complete_tick_coverage=False)
        quotes=dict(connected=True,symbol_count=456,fresh_symbol_count=440,reconnects=0,
                    price_evidence=evidence,shards=[dict(price_evidence=evidence)]*16)
        execution=dict(schema_version='SuccessorV4DemoConsumerStatusV2',
            environment='binance_futures_demo',execution_authority='V4_DEMO_SUCCESSOR_V2',
            generated_at_ms=self.now,state='ACTIVE_DEMO',orders_enabled=True,
            active_reservations=[],demo_quotes=quotes)
        path.write_text(json.dumps(execution))
        self.assertGreater(path.stat().st_size,32*1024)
        self.assertLess(path.stat().st_size,1024*1024)
        with (patch.object(APP.sqlite3,'connect',side_effect=AssertionError('database')),
              patch.object(APP,'load_binance_client',side_effect=AssertionError('exchange'))):
            result=APP.coverage_overview_payload()['demo_execution']
        self.assertTrue(result['available'])
        self.assertTrue(result['orders_enabled'])
        self.assertNotIn('shards',result['demo_quotes'])
        self.assertNotIn('recent_gaps',result['demo_quotes']['price_evidence'])
        self.assertEqual(result['demo_quotes']['price_evidence']['gap_count'],33)
        self.assertLess(len(json.dumps(result)),4096)
        execution['generated_at_ms']=self.now-21000
        path.write_text(json.dumps(execution))
        self.assertFalse(APP.coverage_overview_payload()['demo_execution']['available'])

    def test_persistent_market_pass_never_joins_a_later_close(self):
        self.source['latest_results'][self.symbol]['close_time'] += 1000
        self.entry['work_close_time'] += 1000
        self.write()
        d = APP.coverage_overview_payload()
        self.assertFalse(d['market_rows'][0]['same_latest_close'])
        self.assertFalse(d['market_rows'][0]['window_fresh'])
        self.assertEqual(d['market_rows'][0]['close_time'], self.close)

    def test_window_expiry_not_renewed_by_fresh_status(self):
        with patch.object(APP.time, 'time', return_value=(self.now+16000)/1000):
            d = APP.coverage_overview_payload()
        self.assertTrue(d['source_available'])
        self.assertFalse(d['market_rows'][0]['window_fresh'])

    def test_missing_stale_future_oversize_and_recovery(self):
        self.path.unlink()
        self.assertFalse(APP.coverage_overview_payload()['source_available'])
        for stamp in (self.now-61000, self.now+2000):
            self.source['generated_at_ms'] = stamp
            self.write()
            d = APP.coverage_overview_payload()
            self.assertFalse(d['source_available'])
            self.assertIsNone(d['counters'])
            self.assertEqual(d['rows'], [])
        self.path.write_text('x'*(1024*1024+1))
        self.assertIn('snapshot_size_bound', APP.coverage_overview_payload()['diagnostics'])
        self.source['generated_at_ms'] = self.now
        self.write()
        self.assertTrue(APP.coverage_overview_payload()['source_available'])

    def test_authority_identity_and_membership_drift_rejected(self):
        original = deepcopy(self.source)
        for mutate in (
            lambda d: d.update(execution_authority='EXECUTE'),
            lambda d: d.update(orders_enabled=True),
            lambda d: d.update(exchange_writes=1),
            lambda d: d.update(economic_validation=True),
            lambda d: d.update(membership_sha256='wrong'),
            lambda d: d['latest_results'][self.symbol]['results']['long'].update(symbol='OTHER'),
            lambda d: d['latest_results'][self.symbol]['results']['long'].update(execution_authority='EXECUTE'),
            lambda d: d['market_scheduler']['latest_results'][self.symbol]['joins']['long']['cost'].update(side='short'),
        ):
            self.source = deepcopy(original)
            mutate(self.source)
            self.write()
            self.assertFalse(APP.coverage_overview_payload()['source_available'])

    def test_bad_shapes_visible_no_500_and_no_nan(self):
        original = deepcopy(self.source)
        for key in ('latest_results', 'counters', 'missing_context_symbols', 'market_scheduler'):
            self.source = deepcopy(original)
            self.source[key] = None
            self.write()
            self.assertFalse(APP.coverage_overview_payload()['source_available'])
        self.source = deepcopy(original)
        self.source['market_scheduler']['latest_results'][self.symbol]['joins']['long']['cost']['estimated_cost_r'] = float('nan')
        self.write()
        self.assertIsNone(APP.coverage_overview_payload()['market_rows'][0]['estimated_cost_r'])

    def test_degraded_partial_context_still_shows_data_honestly(self):
        self.source['missing_context_symbols'] = [self.symbol]
        self.source['health_state'] = 'DEGRADED'
        self.source['health_reasons'] = ['context_warming_or_unavailable']
        self.write()
        d = APP.coverage_overview_payload()
        self.assertTrue(d['source_available'])
        self.assertEqual(d['health_state'], 'DEGRADED')
        self.assertEqual(d['context_ready_count'], 31)
        self.source['latest_results'][self.symbol]['results'] = dict(source=dict(
            status='UNAVAILABLE', reason_codes=['closed_source_conflict']))
        self.write()
        rows = APP.coverage_overview_payload()['rows'][:2]
        self.assertTrue(all(r['status'] == 'UNAVAILABLE' for r in rows))
        self.assertEqual(rows[0]['reason_codes'], ['closed_source_conflict'])

    def test_api_and_template_are_read_only_and_legacy_endpoint_preserved(self):
        app = APP.create_app()
        app.template_folder = str(ROOT/'execution_layer_v4/ui/templates')
        client = app.test_client()
        response = client.get('/api/cpc/coverage/overview')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(len(response.json['rows']), 64)
        html = client.get('/').get_data(as_text=True)
        self.assertIn('Aktif Coin Evreni', html)
        self.assertIn('id="successor"', html)
        self.assertNotIn('CPC Successor v1</h2>', html)

    def test_actual_deployed_snapshot_when_present(self):
        runtime = Path('/srv/ai-server/trading/research_lab/runtime')
        if not (runtime/'entry_v2_coverage/status.json').is_file():
            self.skipTest('actual snapshot available only in deployed container')
        with patch.object(APP, 'RESEARCH_RUNTIME', runtime),patch.object(APP,'ROOT',self.real_v4_root):
            d = APP.coverage_overview_payload()
        self.assertTrue(d['source_available'], d['diagnostics'])
        self.assertTrue(1<=d['symbol_count']<=1024)
        self.assertEqual(len(d['rows']),2*min(d['symbol_count'],50 if d.get('full_universe') else d['symbol_count']))


if __name__ == '__main__':
    unittest.main()
