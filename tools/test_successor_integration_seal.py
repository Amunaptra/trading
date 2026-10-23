"""Additional manifests require tested exact source ancestry, never a wildcard."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from tools.collect_successor_exit_integration_proof import current_seal_valid,shared_preimage,shared_rules_valid,parallel_batch_valid,management_snapshot_parent,management_flat_valid,stop_moves_valid,fold_exact_successor,management_steps_valid,cadence_recovery_valid,cadence_io_valid
import json


class IntegrationSealTests(unittest.TestCase):
    def test_history_checkpoint_requires_exact_parent_receipts_and_isolated_stage(self):
        from copy import deepcopy
        from tools.collect_successor_exit_integration_proof import history_checkpoint_valid
        run='research_lab/cpc_successor_v1/run_coverage_feed_v2.py'
        core='research_lab/cpc_successor_v1/entry_admission_v2.py'
        baseline={core:'ddc99e6b2b88fb9520a1d36bb8edbb05d61a50a29083bdc1058e1352e9442dba',
                  run:'d5d185ba32adfbf247b471fe15ca5611430e092005e885421bbaf640eeda9298'}
        files=list(baseline)+['research_lab/cpc_successor_v1/history_checkpoint_v2.py',
            'research_lab/cpc_successor_v1/tests/test_history_checkpoint_v2.py',
            'research_lab/cpc_successor_v1/tests/test_history_checkpoint_worker_v2.py']
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);hashes={}
            for rel in files:
                path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'checkpoint')
                hashes[rel]=hashlib.sha256(b'checkpoint').hexdigest()
            source=dict(passed=True,tests=21,skips=0,installed_hashes={run:baseline[run]})
            proof=dict(passed=True,tests=54,skips=0,original_hashes=baseline,installed_hashes=hashes,
                exchange_writes=0,full_universe_retained=True,entry_ttl_unchanged_ms=15000,
                history_truth_unchanged=True,financial_sources_unchanged=True,
                no_cached_close_admission=True,no_extra_binance_requests=True)
            stage=dict(passed=True,tests=381,skips=0,baseline=baseline,hashes=hashes,
                parent_backup='successor_public_shards_staging_20261008T164458Z',network='none',
                canonical_code_changed=False,exchange_writes=0,original_ttl_and_receipt_clocks_unchanged=True,
                no_cached_close_admission=True,no_extra_binance_requests=True)
            self.assertTrue(history_checkpoint_valid(root,proof,stage,source))
            for key,value in [('tests',53),('skips',1),('original_hashes',{}),('exchange_writes',1),
                ('entry_ttl_unchanged_ms',30000),('full_universe_retained',False),
                ('no_cached_close_admission',False),('no_extra_binance_requests',False),
                ('history_truth_unchanged',False),('financial_sources_unchanged',False)]:
                bad=deepcopy(proof);bad[key]=value
                self.assertFalse(history_checkpoint_valid(root,bad,stage,source),key)
            for key,value in [('tests',363),('network','host'),('parent_backup','other'),
                ('baseline',{}),('hashes',{}),('original_ttl_and_receipt_clocks_unchanged',False),
                ('no_cached_close_admission',False),('no_extra_binance_requests',False)]:
                bad=deepcopy(stage);bad[key]=value
                self.assertFalse(history_checkpoint_valid(root,proof,bad,source),key)
            self.assertFalse(history_checkpoint_valid(root,proof,stage,dict(source,installed_hashes={})))
            (root/core).write_bytes(b'unrelated')
            self.assertFalse(history_checkpoint_valid(root,proof,stage,source))

    def test_public_socket_replacement_requires_exact_sources_scope_and_stage(self):
        from copy import deepcopy
        from tools.collect_successor_exit_integration_proof import public_shards_valid
        run='research_lab/cpc_successor_v1/run_coverage_feed_v2.py'
        test='research_lab/cpc_successor_v1/tests/test_full_universe_core.py'
        baseline={run:'77e94e2d250f6e2dbd22271fb264bc306a7ebb24fb336151b43035fc0aaf90db',
                  test:'20ab32361860d55d474794fa99fc7f298484883c4330adbeceddc7995a4defa0'}
        files=list(baseline)+['research_lab/cpc_successor_v1/public_socket_shards_v2.py',
                             'research_lab/cpc_successor_v1/tests/test_public_socket_shards_v2.py']
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);hashes={}
            for relative in files:
                path=root/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'shard')
                hashes[relative]=hashlib.sha256(b'shard').hexdigest()
            proof=dict(passed=True,tests=21,skips=0,installed_hashes=hashes,original_hashes=baseline,
                exchange_writes=0,full_universe_retained=True,entry_ttl_unchanged_ms=15000,
                history_truth_unchanged=True,financial_sources_unchanged=True)
            stage=dict(passed=True,tests=363,skips=0,baseline=baseline,hashes=hashes,
                       network='none',canonical_code_changed=False)
            self.assertTrue(public_shards_valid(root,proof,stage))
            for key,value in [('tests',20),('skips',1),('exchange_writes',1),
                    ('full_universe_retained',False),('entry_ttl_unchanged_ms',16000),
                    ('history_truth_unchanged',False),('financial_sources_unchanged',False)]:
                wrong=deepcopy(proof);wrong[key]=value
                self.assertFalse(public_shards_valid(root,wrong,stage))
            wrong=deepcopy(stage);wrong['baseline'][run]='other'
            self.assertFalse(public_shards_valid(root,proof,wrong))
            wrong=deepcopy(stage);wrong['network']='host'
            self.assertFalse(public_shards_valid(root,proof,wrong))
            (root/run).write_bytes(b'unrelated')
            self.assertFalse(public_shards_valid(root,proof,stage))

    def test_demo_dns_requires_exact_parent_staged_network_proof_and_no_write_retry(self):
        from copy import deepcopy
        from tools.collect_successor_exit_integration_proof import demo_dns_valid
        transport='execution_layer_v4/src/successor_demo_transport_v2.py'
        files=[transport,'execution_layer_v4/src/successor_demo_dns_v2.py',
               'execution_layer_v4/tests/test_successor_demo_dns_v2.py']
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);hashes={}
            for rel in files:
                path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'dns')
                hashes[rel]=hashlib.sha256(path.read_bytes()).hexdigest()
            baseline={transport:'178c83f352292093761937f2ca72ca19fdb5daf365a0b6a0fbf84f207f96b9d9'}
            parent=dict(passed=True,tests=88,installed_hashes=baseline)
            stage=dict(passed=True,tests=354,skips=0,hashes=hashes,baseline=baseline,
                       network='none',canonical_code_changed=False)
            enabled=dict(original_policy_restored_exact=True)
            probe=dict(staged_evidence=dict(hashes=hashes,tests=354),exchange_writes=0,
                live_policy_changed=False,runtime_authority='NONE',
                results=[dict(symbol=str(i),status='VALIDATED_INITIAL_READS') for i in range(10)])
            proof=dict(passed=True,tests=133,staging_tests=354,skips=0,original_hashes=baseline,
                installed_hashes=hashes,protected_refresh=True,boundary_tests=8,
                dns_cache_ttl_seconds=30,connect_budget_seconds=1.5,read_attempt_total_seconds=3.7,
                signal_ttl_ms_unchanged=15000,quote_age_cap_ms_unchanged=2000,
                bounded_single_flight_dns=True,original_tls_hostname_preserved=True,
                no_process_global_socket_patch=True,expired_dns_answers_rejected=True,
                entry_and_protection_source_untouched=True,exchange_write_retry=False,
                exchange_writes_by_tool=0,app_restarts=0,ledger_restored=False,staged_read_probe=probe)
            self.assertTrue(demo_dns_valid(root,proof,stage,enabled,parent))
            for key,value in [('tests',132),('skips',1),('exchange_write_retry',True),
                    ('bounded_single_flight_dns',False),('original_tls_hostname_preserved',False),
                    ('no_process_global_socket_patch',False),('expired_dns_answers_rejected',False),
                    ('connect_budget_seconds',3),('read_attempt_total_seconds',7),('signal_ttl_ms_unchanged',30000),
                    ('app_restarts',1),('original_hashes',{}),('exchange_writes_by_tool',1)]:
                bad=deepcopy(proof);bad[key]=value
                self.assertFalse(demo_dns_valid(root,bad,stage,enabled,parent),key)
            for key,value in [('hashes',{}),('tests',338),('network','bridge')]:
                bad=deepcopy(stage);bad[key]=value
                self.assertFalse(demo_dns_valid(root,proof,bad,enabled,parent),key)
            for key,value in [('results',[]),('exchange_writes',1),('runtime_authority','LIVE'),
                              ('staged_evidence',{})]:
                bad=deepcopy(proof);bad['staged_read_probe'][key]=value
                self.assertFalse(demo_dns_valid(root,bad,stage,enabled,parent),key)
            self.assertFalse(demo_dns_valid(root,proof,stage,{},parent))
            self.assertFalse(demo_dns_valid(root,proof,stage,enabled,dict(parent,installed_hashes={})))
            (root/files[1]).write_bytes(b'drift')
            self.assertFalse(demo_dns_valid(root,proof,stage,enabled,parent))

    def test_closed_session_requires_both_exact_parents_and_isolated_proofs(self):
        from copy import deepcopy
        from tools.collect_successor_exit_integration_proof import closed_session_valid
        sync='execution_layer_v4/sync_closed_trades_once.py'
        materializer='execution_layer_v4/materialize_closed_trades_duckdb.py'
        old='execution_layer_v4/tests/test_closed_progress_publication.py'
        files=[sync,materializer,old,'execution_layer_v4/tests/test_closed_materialization_session.py']
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);hashes={}
            for rel in files:
                path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'tested-session')
                hashes[rel]=hashlib.sha256(path.read_bytes()).hexdigest()
            baseline={sync:'sync-parent',materializer:'db-parent',old:hashes[old]}
            stage=dict(passed=True,tests=93,skips=0,hashes=hashes,baseline=baseline)
            direct=dict(passed=True,tests=81,skips=0,installed_hashes={sync:baseline[sync]})
            db=dict(passed=True,tests=32,skips=0,installed_hashes={materializer:baseline[materializer]})
            probe=dict(passed=True,source_sha256=hashes[sync],single_owned_materialization_session=True,
                first_database_publication_before_slow_read_finished=True,first_publication_times_preserved=True,
                financial_parity={'a':True},exchange_calls=0,exchange_writes=0,live_financial_data_written=False)
            profile=dict(session_stage_proof=stage,exchange_calls=0,live_financial_writes=0,
                live_database_written=False,session_shutdown_timings=[dict(method='close')],
                cases=[dict(name=name,result=dict(parity={'full':True})) for name in
                    ('copied_metadata_alignment','one_payload_update','nine_payload_updates','unchanged')])
            proof=dict(passed=True,tests=93,skips=0,installed_hashes=hashes,original_hashes=baseline,
                exchange_writes=0,restarts=0,history_rewritten=False,
                isolated_publication_probe=probe,isolated_changed_profile=profile)
            flags=('verified_groups_publish_before_slow_read','calling_process_only_publishes',
                'first_publication_timing_preserved','failed_publication_propagates',
                'canonical_financial_enrichment_preserved','single_financial_writer',
                'entry_and_protection_source_untouched','financial_history_untouched',
                'one_connection_per_sync_cycle','worker_and_root_session_ownership_checked',
                'normal_shutdown_checkpoint_retained','wal_durability_unchanged','lazy_session_open')
            proof.update({key:True for key in flags})
            self.assertTrue(closed_session_valid(root,proof,stage,direct,db))
            for key in flags:
                invalid=deepcopy(proof);invalid[key]=False
                self.assertFalse(closed_session_valid(root,invalid,stage,direct,db),key)
            for field,value in [('tests',92),('skips',1),('exchange_writes',1),('history_rewritten',True)]:
                invalid=deepcopy(proof);invalid[field]=value
                self.assertFalse(closed_session_valid(root,invalid,stage,direct,db),field)
            invalid=deepcopy(db);invalid['installed_hashes'][materializer]='unrelated'
            self.assertFalse(closed_session_valid(root,proof,stage,direct,invalid))
            invalid=deepcopy(direct);invalid['installed_hashes'][sync]='unrelated'
            self.assertFalse(closed_session_valid(root,proof,stage,invalid,db))
            invalid=deepcopy(proof);invalid['isolated_publication_probe']['financial_parity']['a']=False
            self.assertFalse(closed_session_valid(root,invalid,stage,direct,db))
            invalid=deepcopy(proof);invalid['isolated_changed_profile']['cases'][0]['result']['parity']['full']=False
            self.assertFalse(closed_session_valid(root,invalid,stage,direct,db))
            invalid=deepcopy(stage);invalid['baseline'][materializer]='wrong'
            self.assertFalse(closed_session_valid(root,proof,invalid,direct,db))

    def test_initial_config_read_exact117_338_and_no_write_retry(self):
        from tools.collect_successor_exit_integration_proof import config_read_isolation_valid
        from tools.deploy_successor_config_read_isolation import PREIMAGE,NEW
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);hashes={}
            for rel in list(PREIMAGE)+[NEW]:
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'config-read-child')
                hashes[rel]=hashlib.sha256(p.read_bytes()).hexdigest()
            proof=dict(passed=True,tests=117,skips=0,staging_tests=338,original_hashes=PREIMAGE,
                installed_hashes=hashes,initial_config_get_failure_isolated=True,
                initial_config_get_scoped_to_original_deadline=True,unknown_configuration_write_still_aborts=True,
                fixed_geometry_unchanged=True,original_deadline_unchanged=True,operator_limits_unchanged=True,
                protected_refresh=True,configuration_write_retry=False,exchange_writes_by_tool=0,
                app_restarts=0,ledger_restored=False,orders_enabled=False,boundary_tests=8,
                child=dict(requested_pid=123))
            stage=dict(passed=True,tests=338,skips=0,hashes=hashes,baseline=PREIMAGE)
            parent=dict(passed=True,tests=111,installed_hashes={
                'execution_layer_v4/successor_demo_gateway_v2.py':PREIMAGE['execution_layer_v4/successor_demo_gateway_v2.py']})
            self.assertTrue(config_read_isolation_valid(root,proof,stage,parent))
            for change in (dict(tests=116),dict(configuration_write_retry=True),dict(orders_enabled=True),
                           dict(exchange_writes_by_tool=1),dict(unknown_configuration_write_still_aborts=False),
                           dict(original_deadline_unchanged=False),dict(original_hashes={})):
                self.assertFalse(config_read_isolation_valid(root,dict(proof,**change),stage,parent))
            self.assertFalse(config_read_isolation_valid(root,proof,dict(stage,tests=337),parent))
            (root/NEW).write_bytes(b'drift')
            self.assertFalse(config_read_isolation_valid(root,proof,stage,parent))

    def test_ui_status_exact160_parent_boundaries_and_read_only_cutover(self):
        from tools.collect_successor_exit_integration_proof import ui_status_valid
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            originals={'execution_layer_v4/ui/app.py':'edf7fc8f784882697ec5b7c1c6d1e89c1cea5b11c39a8a499c24215a3d4f8320',
                'execution_layer_v4/ui/static/app.js':'bd5d95b10bffcbb3b450e20d9a240bbf0905849c4a35b009746fcbc905d3065b',
                'execution_layer_v4/tests/test_ui_coverage_overview.py':'0062af715fe4074680a43a75028301e875bcff1b07305e1a092062fc6c27e680'}
            boundaries=('execution_layer_v4/config/settings.json',
                'execution_layer_v4/config/successor_demo_activation_v2.json','execution_layer_v4/successor_demo_consumer_v2.py')
            hashes={}
            for rel in list(originals)+list(boundaries):
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'tested-ui')
                hashes[rel]=hashlib.sha256(p.read_bytes()).hexdigest()
            installed={r:hashes[r] for r in originals}
            proof=dict(passed=True,tests=160,skips=0,original_hashes=originals,installed_hashes=installed,
                parent_backup='close_publication_timing_20261006T143212Z',
                exchange_writes=0,container_restarts=0,status_errors_not_exchange_disconnect=True,
                refresh=dict(signal='HUP',container_restarted=False),
                boundary_hashes={r:hashes[r] for r in boundaries})
            stage=dict(passed=True,tests=160,skips=0,hashes=installed,baseline=originals,
                network='none',canonical_code_changed=False)
            parent=dict(passed=True,tests=18,skips=0,installed_hashes={
                'execution_layer_v4/ui/app.py':originals['execution_layer_v4/ui/app.py']})
            self.assertTrue(ui_status_valid(root,proof,stage,parent))
            for change in (dict(tests=158),dict(skips=1),dict(exchange_writes=1),dict(container_restarts=1),
                           dict(original_hashes={}),dict(boundary_hashes={}),dict(parent_backup='arbitrary'),
                           dict(refresh=dict(signal='TERM',container_restarted=False))):
                self.assertFalse(ui_status_valid(root,dict(proof,**change),stage,parent))
            self.assertFalse(ui_status_valid(root,proof,dict(stage,network='host'),parent))
            self.assertFalse(ui_status_valid(root,proof,stage,dict(parent,tests=17)))
            (root/boundaries[0]).write_bytes(b'policy-drift')
            self.assertFalse(ui_status_valid(root,proof,stage,parent))
            # A tested consumer-only child can supersede the UI receipt's
            # consumer boundary; it cannot supersede settings or activation.
            (root/boundaries[0]).write_bytes(b'tested-ui')
            consumer=boundaries[2];old=hashes[consumer]
            (root/consumer).write_bytes(b'configuration-read-child')
            child=dict(original_hashes={consumer:old},installed_hashes={
                consumer:hashlib.sha256((root/consumer).read_bytes()).hexdigest()})
            self.assertFalse(ui_status_valid(root,proof,stage,parent))
            self.assertTrue(ui_status_valid(root,proof,stage,parent,(child,)))
            child['original_hashes'][consumer]='wrong-parent'
            self.assertFalse(ui_status_valid(root,proof,stage,parent,(child,)))

    def test_protection_lot_requires_exact111_328_decrease_only_paused_cutover(self):
        from tools.collect_successor_exit_integration_proof import protection_lot_valid
        from tools.deploy_successor_protection_lot import PREIMAGE,NEW
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);hashes={}
            for rel in list(PREIMAGE)+[NEW]:
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'common-lot')
                hashes[rel]=hashlib.sha256(p.read_bytes()).hexdigest()
            proof=dict(passed=True,tests=111,skips=0,staging_tests=328,original_hashes=PREIMAGE,
                installed_hashes=hashes,entry_and_market_lot_intersection=True,quantity_only_decreases=True,
                fixed_geometry_unchanged=True,original_deadline_unchanged=True,protected_refresh=True,
                global_flat_verified=True,exchange_writes=0,app_restarts=0,orders_enabled=False,
                ledger_restored=False,child_pid=123)
            stage=dict(passed=True,tests=328,skips=0,hashes=hashes,baseline=PREIMAGE)
            parent=dict(passed=True,tests=101,staging_tests=318,installed_hashes={
                'execution_layer_v4/successor_demo_gateway_v2.py':PREIMAGE['execution_layer_v4/successor_demo_gateway_v2.py']})
            self.assertTrue(protection_lot_valid(root,proof,stage,parent))
            for change in (dict(tests=110),dict(quantity_only_decreases=False),dict(fixed_geometry_unchanged=False),
                    dict(orders_enabled=True),dict(exchange_writes=1),dict(ledger_restored=True),dict(child_pid=None)):
                self.assertFalse(protection_lot_valid(root,dict(proof,**change),stage,parent))
            self.assertFalse(protection_lot_valid(root,proof,dict(stage,tests=327),parent))
            self.assertFalse(protection_lot_valid(root,proof,stage,dict(parent,tests=100)))
            (root/NEW).write_bytes(b'drift')
            self.assertFalse(protection_lot_valid(root,proof,stage,parent))

    def test_early_preflight_requires_exact101_318_parent_and_no_authority_change(self):
        from tools.collect_successor_exit_integration_proof import early_preflight_valid
        from tools.deploy_successor_early_preflight import PREIMAGE
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);hashes={}
            for rel in list(PREIMAGE)+['execution_layer_v4/tests/test_successor_early_preflight_v2.py']:
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'early-identity-read')
                hashes[rel]=hashlib.sha256(p.read_bytes()).hexdigest()
            proof=dict(passed=True,tests=101,skips=0,staging_tests=318,original_hashes=PREIMAGE,
                installed_hashes=hashes,protected_refresh=True,boundary_tests=8,
                early_entry_identity_get=True,successful_path_get_count_unchanged=True,
                at_most_one_speculative_identity_get_per_candidate=True,exact_preflight_identity_required=True,
                final_account_after_configuration_unchanged=True,submit_admission_serial_unchanged=True,
                original_quote_and_ttl_checks_unchanged=True,entry_and_protection_verification_unchanged=True,
                existing_http_pool_workers=7,exchange_write_retry=False,signal_ttl_ms_unchanged=15000,
                quote_age_cap_ms_unchanged=2000,exchange_writes_by_tool=0,ledger_restored=False)
            stage=dict(passed=True,tests=318,skips=0,hashes=hashes,baseline=PREIMAGE)
            enabled=dict(original_policy_restored_exact=True)
            parent=dict(passed=True,tests=95,staging_tests=312,installed_hashes={
                'execution_layer_v4/successor_demo_gateway_v2.py':PREIMAGE['execution_layer_v4/successor_demo_gateway_v2.py']})
            self.assertTrue(early_preflight_valid(root,proof,stage,enabled,parent))
            for change in (dict(tests=100),dict(final_account_after_configuration_unchanged=False),
                           dict(submit_admission_serial_unchanged=False),dict(exchange_write_retry=True),
                           dict(signal_ttl_ms_unchanged=16000),dict(existing_http_pool_workers=8)):
                self.assertFalse(early_preflight_valid(root,dict(proof,**change),stage,enabled,parent))
            self.assertFalse(early_preflight_valid(root,proof,dict(stage,skips=1),enabled,parent))
            self.assertFalse(early_preflight_valid(root,proof,stage,enabled,dict(parent,tests=94)))
            (root/list(PREIMAGE)[0]).write_bytes(b'drift')
            self.assertFalse(early_preflight_valid(root,proof,stage,enabled,parent))

    def test_zero_pnl_close_requires_exact_parent_and_quantity_commission_contract(self):
        from tools.collect_successor_exit_integration_proof import closed_zero_pnl_valid
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);sync='execution_layer_v4/sync_closed_trades_once.py';hashes={}
            for rel in (sync,'execution_layer_v4/tests/test_closed_zero_pnl_fills.py'):
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'zero-fill-fix')
                hashes[rel]=hashlib.sha256(p.read_bytes()).hexdigest()
            before={sync:'before'};parent=dict(passed=True,tests=59,skips=0,installed_hashes=before)
            stage=dict(passed=True,tests=75,skips=0,hashes=hashes,baseline=before)
            proof=dict(passed=True,tests=75,skips=0,installed_hashes=hashes,original_hashes=before,
                zero_pnl_exit_quantity_preserved=True,zero_pnl_exit_commission_preserved=True,
                partial_exit_not_published=True,full_attribution_bounds_preserved=True,
                single_financial_writer=True,entry_and_protection_source_untouched=True,
                financial_history_untouched=True,exchange_writes=0,restarts=0,history_rewritten=False)
            self.assertTrue(closed_zero_pnl_valid(root,proof,stage,parent))
            for change in (dict(tests=74),dict(zero_pnl_exit_commission_preserved=False),
                           dict(partial_exit_not_published=False),dict(history_rewritten=True)):
                self.assertFalse(closed_zero_pnl_valid(root,dict(proof,**change),stage,parent))
            self.assertFalse(closed_zero_pnl_valid(root,proof,stage,dict(parent,installed_hashes={})))
            (root/sync).write_bytes(b'drift')
            self.assertFalse(closed_zero_pnl_valid(root,proof,stage,parent))

    def test_progress_requires_exact89_parent_probe_and_calling_writer_contract(self):
        from tools.collect_successor_exit_integration_proof import closed_progress_valid
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);hashes={};sync='execution_layer_v4/sync_closed_trades_once.py'
            for rel in (sync,'execution_layer_v4/tests/test_closed_progress_publication.py'):
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'progress')
                hashes[rel]=hashlib.sha256(p.read_bytes()).hexdigest()
            before={sync:'direct-before'}
            parent=dict(passed=True,tests=81,skips=0,installed_hashes=before)
            stage=dict(passed=True,tests=89,skips=0,baseline=before,hashes=hashes)
            probe=dict(passed=True,source_sha256=hashes[sync],financial_parity={'real-row':True},
                first_database_publication_before_slow_read_finished=True,first_publication_times_preserved=True,
                exchange_calls=0,exchange_writes=0,live_financial_data_written=False)
            proof=dict(passed=True,tests=89,skips=0,original_hashes=before,installed_hashes=hashes,
                isolated_publication_probe=probe,verified_groups_publish_before_slow_read=True,
                calling_process_only_publishes=True,first_publication_timing_preserved=True,
                failed_publication_propagates=True,canonical_financial_enrichment_preserved=True,
                single_financial_writer=True,entry_and_protection_source_untouched=True,
                financial_history_untouched=True,exchange_writes=0,restarts=0,history_rewritten=False)
            self.assertTrue(closed_progress_valid(root,proof,stage,parent))
            for change in (dict(tests=88),dict(calling_process_only_publishes=False),
                           dict(first_publication_timing_preserved=False),dict(exchange_writes=1),
                           dict(isolated_publication_probe=dict(probe,financial_parity={'real-row':False}))):
                self.assertFalse(closed_progress_valid(root,dict(proof,**change),stage,parent))
            self.assertFalse(closed_progress_valid(root,proof,stage,dict(parent,installed_hashes={})))
            self.assertFalse(closed_progress_valid(root,proof,dict(stage,baseline={}),parent))
            (root/sync).write_bytes(b'drift')
            self.assertFalse(closed_progress_valid(root,proof,stage,parent))

    def test_direct_exit_requires_exact_parent_fresh_read_contract_and_current_source(self):
        from tools.collect_successor_exit_integration_proof import closed_direct_exit_valid
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);hashes={};sync='execution_layer_v4/sync_closed_trades_once.py'
            for rel in (sync,'execution_layer_v4/tests/test_closed_direct_exit_v2.py'):
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'direct-exit')
                hashes[rel]=hashlib.sha256(p.read_bytes()).hexdigest()
            before={sync:'old-zero'}
            parent=dict(passed=True,tests=75,skips=0,installed_hashes=before)
            stage=dict(passed=True,tests=81,skips=0,baseline=before,hashes=hashes)
            proof=dict(passed=True,tests=81,skips=0,original_hashes=before,installed_hashes=hashes,
                exact_persisted_direct_exit_hint=True,fresh_authenticated_exit_required=True,
                algo_exit_fallback_preserved=True,full_attribution_bounds_preserved=True,
                single_financial_writer=True,entry_and_protection_source_untouched=True,
                financial_history_untouched=True,exchange_writes=0,restarts=0,history_rewritten=False)
            self.assertTrue(closed_direct_exit_valid(root,proof,stage,parent))
            for change in (dict(tests=80),dict(fresh_authenticated_exit_required=False),
                           dict(algo_exit_fallback_preserved=False),dict(exchange_writes=1)):
                self.assertFalse(closed_direct_exit_valid(root,dict(proof,**change),stage,parent))
            self.assertFalse(closed_direct_exit_valid(root,proof,dict(stage,baseline={}),parent))
            self.assertFalse(closed_direct_exit_valid(root,proof,stage,dict(parent,installed_hashes={})))
            (root/sync).write_bytes(b'drift')
            self.assertFalse(closed_direct_exit_valid(root,proof,stage,parent))

    def test_closed_wake_requires_exact_parent_stage_and_safety_flags(self):
        from tools.collect_successor_exit_integration_proof import closed_sync_wake_valid
        from tools.deploy_closed_sync_wake import main
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);hashes={}
            names=['execution_layer_v4/run_sync_once.sh','execution_layer_v4/tests/test_closed_hot_first.py',
                   'execution_layer_v4/wake_closed_sync_once.py','execution_layer_v4/tests/test_closed_sync_wake.py']
            for rel in names:
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'wake')
                hashes[rel]=hashlib.sha256(p.read_bytes()).hexdigest()
            before={key:'old-'+key for key in names[:2]}
            parent=dict(passed=True,tests=44,skips=0,installed_hashes=before)
            stage=dict(passed=True,tests=52,skips=0,hashes=hashes,baseline=before)
            proof=dict(passed=True,tests=52,skips=0,installed_hashes=hashes,original_hashes=before,
                single_financial_writer=True,financial_sync_lock_unchanged=True,hint_only_no_financial_truth=True,
                no_recursive_event_watch=True,watcher_financial_fd_closed=True,outer_cadence_unchanged=True,
                financial_history_untouched=True,watch_window_seconds=30,watcher_exchange_calls=0,
                exchange_writes=0,restarts=0,history_rewritten=False)
            self.assertTrue(closed_sync_wake_valid(root,proof,stage,parent))
            for change in (dict(tests=51),dict(watcher_exchange_calls=1),dict(watcher_financial_fd_closed=False),
                           dict(no_recursive_event_watch=False),dict(watch_window_seconds=60),dict(restarts=1)):
                self.assertFalse(closed_sync_wake_valid(root,dict(proof,**change),stage,parent))
            self.assertFalse(closed_sync_wake_valid(root,proof,dict(stage,skips=1),parent))
            self.assertFalse(closed_sync_wake_valid(root,proof,stage,dict(parent,installed_hashes={})))
            (root/names[0]).write_bytes(b'drift')
            self.assertFalse(closed_sync_wake_valid(root,proof,stage,parent))

    def test_configure_zero_requires_exact95_312_preimage_readback_and_parent(self):
        from tools.collect_successor_exit_integration_proof import configure_zero_valid
        from tools.deploy_successor_configure_zero import PREIMAGE
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);hashes={}
            for rel in list(PREIMAGE)+['execution_layer_v4/tests/test_successor_transaction_queue_v2.py']:
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'zero-normalization')
                hashes[rel]=hashlib.sha256(p.read_bytes()).hexdigest()
            proof=dict(passed=True,tests=95,skips=0,staging_tests=312,installed_hashes=hashes,
                original_hashes=PREIMAGE,protected_refresh=True,boundary_tests=8,
                unconfigured_demo_leverage_zero_requires_explicit_write=True,zero_readback_rejected=True,
                post_write_exact_positive_readback_required=True,entry_and_protection_source_untouched=True,
                operator_leverage_range_unchanged=True,configuration_write_retry=False,
                signal_ttl_ms_unchanged=15000,exchange_writes_by_tool=0,ledger_restored=False,
                process_local_transaction_queue=True,sqlite_full_sync_preserved=True,cross_process_sqlite_lock_preserved=True)
            stage=dict(passed=True,tests=312,skips=0,hashes=hashes,baseline=PREIMAGE)
            enabled=dict(original_policy_restored_exact=True)
            parent=dict(passed=True,tests=88,staging_tests=305)
            self.assertTrue(configure_zero_valid(root,proof,stage,enabled,parent))
            for change in (dict(tests=90),dict(configuration_write_retry=True),dict(zero_readback_rejected=False),
                           dict(original_hashes={}),dict(ledger_restored=True)):
                self.assertFalse(configure_zero_valid(root,dict(proof,**change),stage,enabled,parent))
            self.assertFalse(configure_zero_valid(root,proof,dict(stage,tests=305),enabled,parent))
            self.assertFalse(configure_zero_valid(root,proof,stage,enabled,dict(parent,tests=87)))
            (root/next(iter(PREIMAGE))).write_bytes(b'unrelated')
            self.assertFalse(configure_zero_valid(root,proof,stage,enabled,parent))

    def test_session_idle_requires_exact_transport_tests_preimage_and_no_write_retry(self):
        from tools.collect_successor_exit_integration_proof import session_idle_valid
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);transport='execution_layer_v4/src/successor_demo_transport_v2.py'
            test='execution_layer_v4/tests/test_successor_session_idle_v2.py'
            hashes={}
            for rel in (transport,test):
                path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'new')
                hashes[rel]=hashlib.sha256(b'new').hexdigest()
            before={transport:'43ed5358e7592bf81c0fd92eae312d9e432e98c36bfca6c170aa1352e1e0ffad'}
            proof=dict(passed=True,tests=88,skips=0,staging_tests=305,installed_hashes=hashes,
                original_hashes=before,protected_refresh=True,boundary_tests=8,
                idle_connection_retired_before_request=True,session_age_monotonic_and_thread_local=True,
                default_max_idle_seconds=60,idle_setting_bounds=[5,300],exchange_write_retry=False,
                signal_ttl_ms_unchanged=15000,quote_age_cap_ms_unchanged=2000,
                entry_and_protection_source_untouched=True,exchange_writes_by_tool=0,ledger_restored=False)
            stage=dict(passed=True,tests=305,skips=0,hashes=hashes,baseline=before,modules=[
                'execution_layer_v4.tests.test_successor_read_recovery_v2',test[:-3].replace('/','.')])
            enabled=dict(original_policy_restored_exact=True)
            parent=dict(passed=True,tests=74,staging_tests=291)
            self.assertTrue(session_idle_valid(root,proof,stage,enabled,parent))
            for change in (dict(exchange_write_retry=True),dict(tests=87),dict(default_max_idle_seconds=300),
                           dict(original_hashes={transport:'unproven'}),dict(ledger_restored=True)):
                self.assertFalse(session_idle_valid(root,dict(proof,**change),stage,enabled,parent))
            self.assertFalse(session_idle_valid(root,proof,dict(stage,modules=[]),enabled,parent))
            (root/transport).write_bytes(b'drift')
            self.assertFalse(session_idle_valid(root,proof,stage,enabled,parent))

    def test_configure_exact_requires_fresh_no_retry_readback_and_original_parent(self):
        from tools.collect_successor_exit_integration_proof import configure_exact_valid
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);gateway='execution_layer_v4/successor_demo_gateway_v2.py'
            files=(gateway,'execution_layer_v4/tests/test_successor_configure_exact_v2.py')
            hashes={}
            for rel in files:
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'newconfig')
                hashes[rel]=hashlib.sha256(b'newconfig').hexdigest()
            before={gateway:'oldconfig'}
            proof=dict(passed=True,tests=74,staging_tests=291,skips=0,installed_hashes=hashes,
                original_hashes=before,protected_refresh=True,boundary_tests=8,
                fresh_exact_config_read_required=True,no_cross_signal_configuration_cache=True,
                only_changed_settings_written=True,post_write_readback_required=True,
                operator_leverage_range_unchanged=True,entry_and_protection_logic_unchanged=True,
                configuration_write_retry=False,exchange_writes_by_tool=0)
            stage=dict(passed=True,tests=291,skips=0,hashes=hashes,baseline=before)
            enabled=dict(original_policy_restored_exact=True)
            parent=dict(passed=True,installed_tests=34,staging_tests=244,hashes=before)
            self.assertTrue(configure_exact_valid(root,proof,stage,enabled,parent))
            for change in (dict(tests=73),dict(configuration_write_retry=True),
                    dict(fresh_exact_config_read_required=False),dict(post_write_readback_required=False),
                    dict(exchange_writes_by_tool=1)):
                self.assertFalse(configure_exact_valid(root,dict(proof,**change),stage,enabled,parent))
            self.assertFalse(configure_exact_valid(root,proof,stage,{},parent))
            self.assertFalse(configure_exact_valid(root,proof,stage,enabled,dict(parent,hashes={})))
            (root/gateway).write_bytes(b'drift')
            self.assertFalse(configure_exact_valid(root,proof,stage,enabled,parent))

    def test_batch_forwards_exact_gateway_successor_to_shared_rules_validation(self):
        from unittest.mock import patch
        root,proof,stage,enabled=self.batch_case()
        child=dict(original_hashes={'execution_layer_v4/successor_demo_gateway_v2.py':'old'},
            installed_hashes={'execution_layer_v4/successor_demo_gateway_v2.py':'new'})
        with patch('tools.collect_successor_exit_integration_proof.shared_rules_valid',return_value=True) as parent:
            self.assertTrue(parallel_batch_valid(root,proof,stage,enabled,(child,)))
        self.assertIn(child,parent.call_args.args[4])

    def test_telemetry_isolation_exact_two_parent_preimages_and_contract(self):
        from tools.collect_successor_exit_integration_proof import telemetry_isolation_valid
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            run='execution_layer_v4/run_sync_once.sh'
            oldtest='execution_layer_v4/tests/test_closed_hot_first.py'
            files=(run,oldtest,'execution_layer_v4/run_sync_telemetry_once.sh',
                'execution_layer_v4/tests/test_closed_telemetry_isolation.py')
            hashes={}
            for rel in files:
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'new')
                hashes[rel]=hashlib.sha256(b'new').hexdigest()
            before={run:'oldrun',oldtest:'oldtest'}
            proof=dict(passed=True,tests=44,skips=0,installed_hashes=hashes,original_hashes=before,
                single_financial_writer=True,financial_sync_lock_unchanged=True,
                background_financial_lock_fd_closed=True,bounded_telemetry_single_flight=True,
                outer_cadence_unchanged=True,financial_history_untouched=True,
                entry_and_protection_source_untouched=True,exchange_writes=0,restarts=0,history_rewritten=False)
            stage=dict(passed=True,tests=44,skips=0,hashes=hashes,baseline=before)
            hot=dict(installed_hashes={run:'oldrun'})
            io=dict(installed_hashes={oldtest:'oldtest'})
            self.assertTrue(telemetry_isolation_valid(root,proof,stage,hot,io))
            for change in (dict(tests=43),dict(background_financial_lock_fd_closed=False),
                    dict(single_financial_writer=False),dict(exchange_writes=1),dict(restarts=1)):
                self.assertFalse(telemetry_isolation_valid(root,dict(proof,**change),stage,hot,io))
            self.assertFalse(telemetry_isolation_valid(root,proof,stage,dict(installed_hashes={}),io))
            self.assertFalse(telemetry_isolation_valid(root,proof,stage,hot,dict(installed_hashes={})))
            (root/run).write_bytes(b'drift')
            self.assertFalse(telemetry_isolation_valid(root,proof,stage,hot,io))

    def preflight_case(self):
        root,parent,parent_stage,parent_enabled=self.batch_case()
        files=('execution_layer_v4/src/successor_dispatch_v2.py',
               'execution_layer_v4/successor_demo_consumer_v2.py',
               'execution_layer_v4/tests/test_successor_entry_preflight_v2.py')
        before={rel:parent['hashes'][rel] for rel in files[:2]}
        for rel in files:(root/rel).write_bytes(b'preflight')
        hashes={rel:hashlib.sha256(b'preflight').hexdigest() for rel in files}
        proof=dict(passed=True,tests=63,staging_tests=280,skips=0,installed_hashes=hashes,
            original_hashes=before,protected_refresh=True,boundary_tests=8,
            exact_identity_get_outside_admission=True,fresh_quote_and_reservation_inside_admission=True,
            preflight_bound_to_symbol_and_client_id=True,single_entry_post_preserved=True,
            preflight_read_failure_is_candidate_local=True,original_signal_ttl_ms=15000,
            original_quote_age_cap_ms=2000,exchange_writes_by_tool=0)
        stage=dict(passed=True,tests=280,skips=0,hashes=hashes,baseline=before)
        return root,proof,stage,dict(original_policy_restored_exact=True),parent,parent_stage,parent_enabled

    def test_entry_preflight_exact_child_and_original_batch_chain(self):
        from unittest.mock import patch
        from tools.collect_successor_exit_integration_proof import entry_preflight_valid
        root,proof,stage,enabled,parent,parent_stage,parent_enabled=self.preflight_case()
        self.assertTrue(entry_preflight_valid(root,proof,stage,enabled,parent))
        with patch('tools.collect_successor_exit_integration_proof.shared_rules_valid',return_value=True):
            self.assertTrue(parallel_batch_valid(root,parent,parent_stage,parent_enabled,(proof,)))
        (root/'execution_layer_v4/src/successor_dispatch_v2.py').write_bytes(b'drift')
        self.assertFalse(entry_preflight_valid(root,proof,stage,enabled,parent))

    def test_entry_preflight_rejects_weakened_identity_deadline_or_single_post(self):
        from tools.collect_successor_exit_integration_proof import entry_preflight_valid
        root,proof,stage,enabled,parent,*_=self.preflight_case()
        for change in (dict(passed=False),dict(tests=279),dict(skips=1),dict(original_signal_ttl_ms=30000),
                       dict(original_quote_age_cap_ms=5000),dict(single_entry_post_preserved=False),
                       dict(preflight_bound_to_symbol_and_client_id=False),dict(exchange_writes_by_tool=1)):
            self.assertFalse(entry_preflight_valid(root,dict(proof,**change),stage,enabled,parent))
        self.assertFalse(entry_preflight_valid(root,proof,stage,{},parent))
        self.assertFalse(entry_preflight_valid(root,proof,dict(stage,baseline={}),enabled,parent))
        self.assertFalse(entry_preflight_valid(root,proof,stage,enabled,dict(parent,hashes={})))

    def parallel_close_case(self):
        root, parent, parent_stage, recovery, recovery_stage, hot = self.io_case()
        sync = 'execution_layer_v4/sync_closed_trades_once.py'
        test = 'execution_layer_v4/tests/test_closed_parallel_reads.py'
        before = {sync: parent['installed_hashes'][sync]}
        for rel in (sync, test):
            (root/rel).write_bytes(b'parallel')
        current = {rel: hashlib.sha256(b'parallel').hexdigest() for rel in (sync, test)}
        proof = dict(passed=True, tests=59, skips=0, installed_hashes=current, original_hashes=before,
            bounded_get_workers=4, bounded_transport_get_retry=1, actual_closed_rows=8,
            actual_projection_parity=True, single_financial_writer=True, full_attribution_bounds_preserved=True,
            no_speculative_algo_reads=True, financial_history_untouched=True,
            entry_and_protection_source_untouched=True, exchange_writes=0, restarts=0, history_rewritten=False)
        stage = dict(passed=True, tests=59, skips=0, hashes=current, baseline=before)
        return root, proof, stage, parent, parent_stage, recovery, recovery_stage, hot

    def test_parallel_close_requires_exact_source_and_full_cadence_ancestry(self):
        from tools.collect_successor_exit_integration_proof import closed_parallel_valid
        root, child, stage, parent, parent_stage, recovery, recovery_stage, hot = self.parallel_close_case()
        self.assertTrue(closed_parallel_valid(root, child, stage, parent))
        self.assertTrue(cadence_io_valid(root, parent, parent_stage, recovery, recovery_stage, hot, (child,)))
        (root/'execution_layer_v4/sync_closed_trades_once.py').write_bytes(b'drift')
        self.assertFalse(closed_parallel_valid(root, child, stage, parent))
        self.assertFalse(cadence_io_valid(root, parent, parent_stage, recovery, recovery_stage, hot, (child,)))

    def test_parallel_close_cannot_accept_foreign_parent_failed_tests_or_writes(self):
        from tools.collect_successor_exit_integration_proof import closed_parallel_valid
        root, proof, stage, parent, *_ = self.parallel_close_case()
        for change in (dict(tests=54), dict(passed=False), dict(skips=1), dict(bounded_get_workers=10),
                       dict(single_financial_writer=False), dict(exchange_writes=1), dict(history_rewritten=True)):
            self.assertFalse(closed_parallel_valid(root, dict(proof, **change), stage, parent))
        self.assertFalse(closed_parallel_valid(root, proof, stage, dict(parent, installed_hashes={})))
        self.assertFalse(closed_parallel_valid(root, proof, dict(stage, baseline={}), parent))

    def rejection_case(self):
        folder=tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup); root=Path(folder.name)
        files=('execution_layer_v4/src/successor_stop_moves_v2.py',
               'execution_layer_v4/tests/test_successor_stop_moves_v2.py')
        for rel in files:
            path=root/rel; path.parent.mkdir(parents=True,exist_ok=True); path.write_bytes(b'rejection')
        current={p:hashlib.sha256(b'rejection').hexdigest() for p in files}
        old={p:'original-stop-generation' for p in files}
        proof=dict(passed=True,tests=102,skips=0,staging_tests=243,installed_hashes=current,
            original_hashes=old,boundary_tests=8,protected_refresh=True,explicit_rejection_code=-2021,
            explicit_rejection_http_status=400,unchanged_rejected_stop_not_resubmitted=True,
            unknown_stop_outcome_kept_pending=True,original_protection_preserved=True,exchange_writes_by_tool=0,
            existing_pending_preserved_exact=True,pending_refresh_tests=3)
        stage=dict(passed=True,tests=243,skips=0,hashes=current,baseline=old)
        return root,proof,stage,dict(original_policy_restored_exact=True),dict(installed_hashes=old)

    def test_stop_rejection_requires_exact_tested_parent_and_current_sources(self):
        from tools.collect_successor_exit_integration_proof import stop_rejection_valid
        args=self.rejection_case(); self.assertTrue(stop_rejection_valid(*args))
        self.assertFalse(stop_rejection_valid(*args[:-1],dict(installed_hashes={})))
        (args[0]/'execution_layer_v4/src/successor_stop_moves_v2.py').write_bytes(b'drift')
        self.assertFalse(stop_rejection_valid(*args))

    def test_stop_rejection_cannot_accept_failed_or_unknown_outcome_clearing_contract(self):
        from tools.collect_successor_exit_integration_proof import stop_rejection_valid
        root,proof,stage,enabled,parent=self.rejection_case()
        for change in (dict(passed=False),dict(tests=101),dict(skips=1),dict(explicit_rejection_code=-1007),
                dict(unknown_stop_outcome_kept_pending=False),dict(exchange_writes_by_tool=1)):
            self.assertFalse(stop_rejection_valid(root,dict(proof,**change),stage,enabled,parent))
        self.assertFalse(stop_rejection_valid(root,proof,stage,{},parent))
        self.assertFalse(stop_rejection_valid(root,proof,dict(stage,baseline={}),enabled,parent))

    def io_case(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);root=Path(folder.name)
        files=('execution_layer_v4/sync_closed_trades_once.py','execution_layer_v4/tests/test_closed_hot_first.py')
        for rel in files:
            path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'io')
        first={rel:'hot' for rel in files};middle={rel:'recovery' for rel in files}
        last={rel:hashlib.sha256(b'io').hexdigest() for rel in files}
        hot=dict(passed=True,tests=29,skips=0,installed_hashes=first)
        parent=dict(passed=True,tests=40,skips=0,installed_hashes=middle,original_hashes=first,
            cadence_self_recovery=True,repair_cycle_is_hot_only=True,recovery_defer_uses_existing_interval=True,
            financial_history_untouched=True,history_rewritten=False)
        parent_stage=dict(passed=True,tests=40,skips=0,hashes=middle,baseline=first)
        child=dict(passed=True,tests=43,skips=0,installed_hashes=last,original_hashes=middle,
            due_attempt_io_isolated=True,cache_failure_is_hot_only=True,cache_failure_is_degraded=True,
            financial_history_untouched=True,history_rewritten=False,exchange_writes=0,restarts=0)
        stage=dict(passed=True,tests=43,skips=0,hashes=last,baseline=middle)
        return root,child,stage,parent,parent_stage,hot

    def test_cadence_io_requires_exact_43_to_40_to_29_chain_and_current_sources(self):
        root,proof,stage,parent,parent_stage,hot=self.io_case()
        self.assertTrue(cadence_io_valid(root,proof,stage,parent,parent_stage,hot))
        self.assertFalse(cadence_io_valid(root,proof,stage,dict(parent,passed=False),parent_stage,hot))
        self.assertFalse(cadence_io_valid(root,proof,stage,parent,parent_stage,dict(hot,passed=False)))
        (root/'execution_layer_v4/sync_closed_trades_once.py').write_bytes(b'drift')
        self.assertFalse(cadence_io_valid(root,proof,stage,parent,parent_stage,hot))

    def test_cadence_io_no_failed_skipped_foreign_or_nonisolated_contract(self):
        root,proof,stage,parent,parent_stage,hot=self.io_case()
        for change in (dict(passed=False),dict(tests=40),dict(skips=1),dict(cache_failure_is_hot_only=False),
                dict(cache_failure_is_degraded=False),dict(original_hashes={}),dict(exchange_writes=1)):
            self.assertFalse(cadence_io_valid(root,dict(proof,**change),stage,parent,parent_stage,hot))
        self.assertFalse(cadence_io_valid(root,proof,dict(stage,baseline={}),parent,parent_stage,hot))

    def batch_case(self):
        from tools.test_successor_parallel_demo_safety import ParallelDemoSafetyTests
        helper=ParallelDemoSafetyTests();self.addCleanup(helper.doCleanups)
        root,backup,stage=helper.stage()
        for rel in stage['hashes']:
            path=root/rel;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes((backup/'staged-sources'/Path(rel).name).read_bytes())
        parent=root/'backups'/'shared';parent.mkdir()
        consumer='execution_layer_v4/successor_demo_consumer_v2.py'
        (parent/'install.json').write_text(json.dumps(dict(hashes={consumer:stage['baseline'][consumer]})))
        (parent/'staging-proof.json').write_text('{}');(parent/'enabled.json').write_text('{}')
        original=root/'backups/successor_tp_transport_20261006T115816Z';original.mkdir()
        dispatch='execution_layer_v4/src/successor_dispatch_v2.py'
        (original/'tests.json').write_text(json.dumps(dict(passed=True,tests=146,skips=0,
            hashes={dispatch:stage['baseline'][dispatch]})))
        boundary=root/'boundary.py';boundary.write_bytes(b'boundary')
        proof=dict(passed=True,installed_tests=53,staging_tests=263,skips=0,parallel_batch=True,
            protected_refresh=True,hashes=stage['hashes'],predecessor_backup=str(parent),
            boundary_hashes={'boundary.py':hashlib.sha256(b'boundary').hexdigest()})
        return root,proof,stage,dict(policy_restored_exact=True)

    def test_parallel_batch_exact_current_sources_and_original_dispatcher_required(self):
        from unittest.mock import patch
        root,proof,stage,enabled=self.batch_case()
        with patch('tools.collect_successor_exit_integration_proof.shared_rules_valid',return_value=True):
            self.assertTrue(parallel_batch_valid(root,proof,stage,enabled))
            (root/'execution_layer_v4/src/successor_dispatch_v2.py').write_bytes(b'drift')
            self.assertFalse(parallel_batch_valid(root,proof,stage,enabled))

    def test_parallel_batch_failed_skipped_inventory_or_boundary_not_accepted(self):
        from unittest.mock import patch
        root,proof,stage,enabled=self.batch_case()
        with patch('tools.collect_successor_exit_integration_proof.shared_rules_valid',return_value=True):
            for changed in (dict(tests=261),dict(skips=1),dict(passed=False),dict(baseline={}),dict(exchange_writes=1)):
                self.assertFalse(parallel_batch_valid(root,proof,dict(stage,**changed),enabled))
            self.assertFalse(parallel_batch_valid(root,proof,stage,{}))
            self.assertFalse(parallel_batch_valid(root,dict(proof,parallel_batch=False),stage,enabled))
            (root/'boundary.py').write_bytes(b'drift')
            self.assertFalse(parallel_batch_valid(root,proof,stage,enabled))

    def test_parallel_batch_requires_tested_shared_parent_and_unmodified_original_dispatcher_preimage(self):
        from unittest.mock import patch
        root,proof,stage,enabled=self.batch_case()
        with patch('tools.collect_successor_exit_integration_proof.shared_rules_valid',return_value=False):
            self.assertFalse(parallel_batch_valid(root,proof,stage,enabled))
        with patch('tools.collect_successor_exit_integration_proof.shared_rules_valid',return_value=True):
            changed=dict(stage,baseline=dict(stage['baseline']))
            changed['baseline']['execution_layer_v4/src/successor_dispatch_v2.py']='foreign'
            self.assertFalse(parallel_batch_valid(root,proof,changed,enabled))
            self.assertFalse(parallel_batch_valid(root,dict(proof,predecessor_backup=str(root/'elsewhere')),stage,enabled))

    def rules_case(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);root=Path(folder.name)
        files=['execution_layer_v4/successor_demo_consumer_v2.py',
            'execution_layer_v4/tests/test_successor_full_prefetch_v2.py',
            'execution_layer_v4/successor_demo_gateway_v2.py',
            'execution_layer_v4/tests/test_successor_shared_rules_v2.py']
        hashes={name:hashlib.sha256(b'new').hexdigest() for name in files}
        for name in files:
            path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'new')
        boundary=root/'boundary.py';boundary.write_bytes(b'boundary')
        parent=root/'backups'/'prior';parent.mkdir(parents=True)
        prior=dict(installed_tests=26,staging_tests=236,hashes={name:'old' for name in files[:2]})
        (parent/'install.json').write_text(json.dumps(prior));(parent/'staging-proof.json').write_text('{}')
        installed=dict(passed=True,installed_tests=34,staging_tests=244,skips=0,hashes=hashes,
            shared_rules_cohort=True,all_candidate_reads_isolated=True,protected_refresh=True,
            boundary_hashes={'boundary.py':hashlib.sha256(b'boundary').hexdigest()},predecessor_backup=str(parent))
        staged=dict(passed=True,tests=244,skips=0,hashes=hashes,baseline={name:'old' for name in files[:3]})
        return root,installed,staged,dict(policy_restored_exact=True)

    def test_shared_rules_requires_exact_current_files_and_boundary(self):
        from unittest.mock import patch
        root,proof,stage,enabled=self.rules_case()
        with patch('tools.collect_successor_exit_integration_proof.shared_preimage',return_value={'original':'hash'}):
            self.assertTrue(shared_rules_valid(root,proof,stage,enabled))
            (root/'boundary.py').write_bytes(b'changed')
            self.assertFalse(shared_rules_valid(root,proof,stage,enabled))

    def test_shared_rules_cannot_skip_failed_or_wrong_generation(self):
        from unittest.mock import patch
        root,proof,stage,enabled=self.rules_case()
        with patch('tools.collect_successor_exit_integration_proof.shared_preimage',return_value={'original':'hash'}):
            for change in (dict(tests=243),dict(passed=False),dict(skips=1)):
                self.assertFalse(shared_rules_valid(root,proof,dict(stage,**change),enabled))
            self.assertFalse(shared_rules_valid(root,dict(proof,shared_rules_cohort=False),stage,enabled))
            self.assertFalse(shared_rules_valid(root,proof,stage,{}))

    def test_shared_rules_rejects_unrelated_or_unproven_predecessor(self):
        from unittest.mock import patch
        root,proof,stage,enabled=self.rules_case()
        with patch('tools.collect_successor_exit_integration_proof.shared_preimage',return_value=None):
            self.assertFalse(shared_rules_valid(root,proof,stage,enabled))
        with patch('tools.collect_successor_exit_integration_proof.shared_preimage',return_value={'original':'hash'}):
            stage['baseline']['execution_layer_v4/successor_demo_consumer_v2.py']='foreign'
            self.assertFalse(shared_rules_valid(root,proof,stage,enabled))
            self.assertFalse(shared_rules_valid(root,dict(proof,predecessor_backup=str(root/'outside')),stage,enabled))

    def test_all_read_isolation_requires_both_exact_tested_predecessors(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);old=root/'backups'/'first';old.mkdir(parents=True)
            parent=root/'backups'/'second';parent.mkdir()
            original={'source.py':'original'};first={'source.py':'first'};second={'source.py':'second'};new={'source.py':'new'}
            (old/'install.json').write_text(json.dumps(dict(passed=True,installed_tests=17,staging_tests=147,skips=0,hashes=first)))
            (old/'staging-proof.json').write_text(json.dumps(dict(passed=True,tests=147,skips=0,hashes=first,baseline=original)))
            middle=dict(passed=True,installed_tests=20,staging_tests=150,skips=0,hashes=second,
                        initial_read_failure_isolation=True,predecessor_backup=str(old))
            (parent/'install.json').write_text(json.dumps(middle))
            (parent/'staging-proof.json').write_text(json.dumps(dict(passed=True,tests=150,skips=0,hashes=second,baseline=first)))
            proof=dict(passed=True,installed_tests=26,staging_tests=236,skips=0,hashes=new,
                initial_read_failure_isolation=True,all_candidate_reads_isolated=True,predecessor_backup=str(parent))
            stage=dict(passed=True,tests=236,skips=0,hashes=new,baseline=second)
            self.assertEqual(shared_preimage(root,proof,stage),original)
            self.assertIsNone(shared_preimage(root,dict(proof,all_candidate_reads_isolated=False),stage))
            middle['passed']=False;(parent/'install.json').write_text(json.dumps(middle))
            self.assertIsNone(shared_preimage(root,proof,stage))

    def test_all_read_isolation_rejects_skipped_or_wrong_stage_contract(self):
        proof=dict(passed=True,installed_tests=26,staging_tests=236,skips=0,hashes={'x':'new'},
            initial_read_failure_isolation=True,all_candidate_reads_isolated=True)
        self.assertIsNone(shared_preimage(Path('.'),proof,dict(passed=True,tests=156,skips=0,
            hashes={'x':'new'},baseline={'x':'old'})))
        self.assertIsNone(shared_preimage(Path('.'),dict(proof,skips=1),{}))

    def test_cadence_recovery_requires_exact_parent_stage_and_current_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            files=['execution_layer_v4/sync_closed_trades_once.py','execution_layer_v4/tests/test_closed_hot_first.py']
            for rel in files:
                path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'new')
            hashes={rel:hashlib.sha256(b'new').hexdigest() for rel in files}
            previous={rel:'old' for rel in files}
            proof=dict(passed=True,tests=40,skips=0,installed_hashes=hashes,original_hashes=previous,
                cadence_self_recovery=True,repair_cycle_is_hot_only=True,
                recovery_defer_uses_existing_interval=True,financial_history_untouched=True,history_rewritten=False)
            stage=dict(passed=True,tests=40,skips=0,hashes=hashes,baseline=previous)
            parent=dict(passed=True,tests=29,skips=0,installed_hashes=previous)
            self.assertTrue(cadence_recovery_valid(root,proof,stage,parent))
            self.assertFalse(cadence_recovery_valid(root,dict(proof,repair_cycle_is_hot_only=False),stage,parent))
            self.assertFalse(cadence_recovery_valid(root,proof,dict(stage,baseline={}),parent))
            self.assertFalse(cadence_recovery_valid(root,proof,stage,dict(parent,installed_hashes={})))
            (root/files[0]).write_bytes(b'drift')
            self.assertFalse(cadence_recovery_valid(root,proof,stage,parent))

    def test_cadence_missing_failed_or_skipped_evidence_is_not_accepted(self):
        self.assertFalse(cadence_recovery_valid(Path('.'),{}, {}, {}))
        self.assertFalse(cadence_recovery_valid(Path('.'),dict(passed=True,tests=40,skips=1),{},{}))

    def test_bounded_management_generation_requires_exact_stage_and_safety_contract(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); (root/'source.py').write_bytes(b'new')
            new=hashlib.sha256(b'new').hexdigest()
            proof=dict(passed=True,tests=95,skips=0,staging_tests=230,
                installed_hashes={'source.py':new},original_hashes={'source.py':'old'},
                normal_stop_step_budget_seconds=15,legacy_safety_budget_seconds=60,same_entry_corridor=True,
                lock_released_between_normal_stops=True,fresh_post_action_read_publication=True)
            stage=dict(passed=True,tests=230,skips=0,hashes={'source.py':new},baseline={'source.py':'old'})
            self.assertTrue(management_steps_valid(root,proof,stage))
            for field in ('same_entry_corridor','lock_released_between_normal_stops','fresh_post_action_read_publication'):
                self.assertFalse(management_steps_valid(root,dict(proof,**{field:False}),stage))
            stage['baseline']['source.py']='foreign'
            self.assertFalse(management_steps_valid(root,proof,stage))

    def test_bounded_management_generation_rejects_failed_skipped_or_current_source_drift(self):
        self.assertFalse(management_steps_valid(Path('.'),{},{}))
        self.assertFalse(management_steps_valid(Path('.'),dict(passed=False,tests=95,skips=0),{}))
        self.assertFalse(management_steps_valid(Path('.'),dict(passed=True,tests=95,skips=1),{}))

    def test_stop_move_generation_requires_exact_stage_and_enabled_refresh(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); (root/'source.py').write_bytes(b'new')
            new=hashlib.sha256(b'new').hexdigest()
            proof=dict(passed=True,tests=81,skips=0,staging_tests=216,
                installed_hashes={'source.py':new},original_hashes={'source.py':'old'},
                boundary_tests=8,protected_refresh=True,stop_identity_committed_before_post=True,
                unknown_stop_post_is_not_retried=True,pending_trigger_exit_ownership=True)
            staged=dict(passed=True,tests=216,skips=0,hashes={'source.py':new},baseline={'source.py':'old'})
            enabled=dict(original_policy_restored_exact=True)
            self.assertTrue(stop_moves_valid(root,proof,staged,enabled))
            self.assertFalse(stop_moves_valid(root,proof,staged,{}))
            staged['baseline']['source.py']='foreign'
            self.assertFalse(stop_moves_valid(root,proof,staged,enabled))

    def test_stop_move_overlay_only_replaces_exact_source_preimages(self):
        proof=dict(installed_hashes={'a':'old','b':'unrelated'},original_hashes={'a':'original'})
        successor=dict(original_hashes={'a':'old','b':'different'},installed_hashes={'a':'new','b':'bad'})
        folded=fold_exact_successor(proof,successor)
        self.assertEqual(folded['installed_hashes'],{'a':'new','b':'unrelated'})
        self.assertEqual(proof['installed_hashes']['a'],'old')

    def test_flat_snapshot_ancestry_with_exact_stop_generation(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); (root/'source.py').write_bytes(b'stop')
            old,mid,flat_h,stop_h=[hashlib.sha256(x).hexdigest() for x in (b'old',b'mid',b'flat',b'stop')]
            parent=dict(passed=True,tests=45,staging_tests=176,skips=0,
                installed_hashes={'source.py':old},original_hashes={'source.py':'original'})
            child=dict(passed=True,tests=58,staging_tests=193,skips=0,
                installed_hashes={'source.py':mid},original_hashes={'source.py':old},
                write_time_position_checks_unchanged=True,account_reads_for_ten_positions=1)
            staged=dict(passed=True,tests=193,skips=0,hashes={'source.py':mid},baseline={'source.py':old})
            flat=dict(passed=True,tests=67,staging_tests=202,skips=0,
                installed_hashes={'source.py':flat_h},original_hashes={'source.py':mid},
                authenticated_flat_evidence_required=True,closed_preparation_siblings_skip_only_when_authenticated=True)
            flat_stage=dict(passed=True,tests=202,skips=0,hashes={'source.py':flat_h},baseline={'source.py':mid})
            stop=dict(installed_hashes={'source.py':stop_h},original_hashes={'source.py':flat_h})
            result=management_snapshot_parent(root,parent,child,staged,flat,flat_stage,stop)
            self.assertEqual(result['installed_hashes'],{'source.py':stop_h})
            stop['original_hashes']['source.py']='foreign'
            self.assertIsNone(management_snapshot_parent(root,parent,child,staged,flat,flat_stage,stop))

    def test_flat_evidence_source_chain_requires_exact_both_staged_preimages(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); (root/'source.py').write_bytes(b'final')
            old, mid, final = [hashlib.sha256(x).hexdigest() for x in (b'old', b'mid', b'final')]
            parent=dict(passed=True,tests=45,staging_tests=176,skips=0,
                installed_hashes={'source.py':old},original_hashes={'source.py':'original'})
            child=dict(passed=True,tests=58,staging_tests=193,skips=0,
                installed_hashes={'source.py':mid},original_hashes={'source.py':old},
                write_time_position_checks_unchanged=True,account_reads_for_ten_positions=1)
            staged=dict(passed=True,tests=193,skips=0,hashes={'source.py':mid},baseline={'source.py':old})
            flat=dict(passed=True,tests=67,staging_tests=202,skips=0,
                installed_hashes={'source.py':final},original_hashes={'source.py':mid},
                authenticated_flat_evidence_required=True,closed_preparation_siblings_skip_only_when_authenticated=True)
            flat_stage=dict(passed=True,tests=202,skips=0,hashes={'source.py':final},baseline={'source.py':mid})
            result=management_snapshot_parent(root,parent,child,staged,flat,flat_stage)
            self.assertEqual(result['installed_hashes'], {'source.py':final})
            self.assertEqual(result['original_hashes'], {'source.py':'original'})
            flat_stage['baseline']['source.py']='unrelated'
            self.assertIsNone(management_snapshot_parent(root,parent,child,staged,flat,flat_stage))

    def test_flat_evidence_flag_and_failed_proof_never_optional(self):
        self.assertFalse(management_flat_valid(Path('.'), {}, {}))
        self.assertFalse(management_flat_valid(Path('.'), {'passed': False, 'tests': 67}, {}))

    def test_management_snapshot_requires_exact_tested_parent_and_stage(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); (root/'source.py').write_bytes(b'new')
            old=hashlib.sha256(b'old').hexdigest(); new=hashlib.sha256(b'new').hexdigest()
            parent=dict(passed=True,tests=45,staging_tests=176,skips=0,
                installed_hashes={'source.py':old},original_hashes={'source.py':'original'})
            child=dict(passed=True,tests=58,staging_tests=193,skips=0,
                installed_hashes={'source.py':new},original_hashes={'source.py':old},
                write_time_position_checks_unchanged=True,account_reads_for_ten_positions=1)
            staged=dict(passed=True,tests=193,skips=0,hashes={'source.py':new},baseline={'source.py':old})
            result=management_snapshot_parent(root,parent,child,staged)
            self.assertEqual(result['installed_hashes'],{'source.py':new})
            self.assertEqual(result['original_hashes'],{'source.py':'original'})
            child['original_hashes']['source.py']='unrelated'
            self.assertIsNone(management_snapshot_parent(root,parent,child,staged))

    def test_management_snapshot_failure_skip_or_write_check_change_rejected(self):
        self.assertIsNone(management_snapshot_parent(Path('.'),{}, {}, {}))

    def test_read_timeout_transition_requires_tested_exact_parent(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);parent=root/'backups'/'previous';parent.mkdir(parents=True)
            before={'source.py':'before'};middle={'source.py':'middle'};after={'source.py':'after'}
            previous=dict(passed=True,installed_tests=17,staging_tests=147,skips=0,hashes=middle)
            previous_stage=dict(passed=True,tests=147,skips=0,hashes=middle,baseline=before)
            (parent/'install.json').write_text(json.dumps(previous))
            (parent/'staging-proof.json').write_text(json.dumps(previous_stage))
            new=dict(passed=True,installed_tests=20,staging_tests=150,skips=0,hashes=after,
                initial_read_failure_isolation=True,predecessor_backup=str(parent))
            staged=dict(passed=True,tests=150,skips=0,hashes=after,baseline=middle)
            self.assertEqual(shared_preimage(root,new,staged),before)
            staged['baseline']={'source.py':'unrelated'}
            self.assertIsNone(shared_preimage(root,new,staged))
            staged['baseline']=middle;previous['passed']=False
            (parent/'install.json').write_text(json.dumps(previous))
            self.assertIsNone(shared_preimage(root,new,staged))

    def test_read_timeout_parent_cannot_escape_workspace_or_skip_contract(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            proof=dict(passed=True,installed_tests=20,staging_tests=150,skips=0,hashes={'a':'b'},
                initial_read_failure_isolation=True,predecessor_backup=str(root/'elsewhere'))
            staged=dict(passed=True,tests=150,skips=0,hashes={'a':'b'},baseline={'a':'old'})
            self.assertIsNone(shared_preimage(root,proof,staged))
            staged['skips']=1
            self.assertIsNone(shared_preimage(root,proof,staged))
    def test_exact_current_hash_required(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'source.py').write_bytes(b'new')
            h=hashlib.sha256(b'new').hexdigest()
            proof=dict(passed=True, tests=45, skips=0, installed_hashes={'source.py':h})
            self.assertTrue(current_seal_valid(root,proof,45))
            (root/'source.py').write_bytes(b'unrelated')
            self.assertFalse(current_seal_valid(root,proof,45))

    def test_empty_or_failed_proof_not_valid(self):
        self.assertFalse(current_seal_valid(Path('.'),{},45))
        self.assertFalse(current_seal_valid(Path('.'),dict(passed=True, tests=45, skips=0),45))

    def test_transitive_replacement_requires_exact_preimage(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'source.py').write_bytes(b'new')
            new=hashlib.sha256(b'new').hexdigest();old=hashlib.sha256(b'old').hexdigest()
            proof=dict(passed=True,tests=18,skips=0,installed_hashes={'source.py':old})
            successor=dict(original_hashes={'source.py':old},installed_hashes={'source.py':new})
            self.assertTrue(current_seal_valid(root,proof,18,(successor,)))
            successor['original_hashes']['source.py']='wrong'
            self.assertFalse(current_seal_valid(root,proof,18,(successor,)))

    def test_count_and_skip_contract_not_optional(self):
        self.assertFalse(current_seal_valid(Path('.'),dict(passed=True,tests=44,skips=0),45))
        self.assertFalse(current_seal_valid(Path('.'),dict(passed=True,tests=45,skips=1),45))


if __name__=='__main__':unittest.main()
