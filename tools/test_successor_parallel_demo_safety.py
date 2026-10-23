import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from tools import test_successor_parallel_demo as probe
from research_lab.cpc_successor_v1.signal_plan_v2 import digest,validate_signal_plan


class ParallelDemoSafetyTests(TestCase):
    def dns_installed_case(self):
        folder=TemporaryDirectory();self.addCleanup(folder.cleanup);root=Path(folder.name)
        backup=root/'backups/dns';parent=root/'backups/idle';entry=root/'backups/entry'
        for path in (backup,parent,entry):path.mkdir(parents=True)
        child=dict(bounded_single_flight_dns=True,predecessor_backup=str(parent),
                   installed_hashes={'transport':'new','dns':'helper'})
        (backup/'staging-proof.json').write_text(json.dumps(dict(suite_parent_backup='entry')))
        (backup/'enabled.json').write_text(json.dumps(dict(original_policy_restored_exact=True)))
        (parent/'proof.json').write_text(json.dumps(dict(tests=88)))
        (entry/'proof.json').write_text(json.dumps(dict(initial_config_get_failure_isolated=True)))
        return root,backup,entry,child

    def test_dns_acceptance_preserves_both_transport_and_full_entry_ancestry(self):
        from unittest.mock import patch
        root,backup,entry,child=self.dns_installed_case()
        with patch('tools.collect_successor_exit_integration_proof.demo_dns_valid',return_value=True),\
                patch.object(probe,'validate_installed',return_value=dict(hashes={'consumer':'exact','transport':'old'})) as prior:
            result=probe.validate_dns_installed(root,backup,child)
        self.assertEqual(result['hashes'],dict(consumer='exact',transport='new',dns='helper'))
        prior.assert_called_once_with(root,entry,(child,))

    def test_dns_acceptance_cannot_bypass_failed_seal_or_foreign_entry_parent(self):
        from unittest.mock import patch
        root,backup,entry,child=self.dns_installed_case()
        with patch('tools.collect_successor_exit_integration_proof.demo_dns_valid',return_value=False),\
                patch.object(probe,'validate_installed') as prior:
            with self.assertRaisesRegex(ValueError,'exact_enabled133'):probe.validate_dns_installed(root,backup,child)
            prior.assert_not_called()
        (entry/'proof.json').write_text('{}')
        with patch('tools.collect_successor_exit_integration_proof.demo_dns_valid',return_value=True),\
                patch.object(probe,'validate_installed') as prior:
            with self.assertRaisesRegex(ValueError,'exact_dns_entry117'):probe.validate_dns_installed(root,backup,child)
            prior.assert_not_called()

    def test_dns_acceptance_rejects_parent_outside_exact_backups(self):
        root,backup,entry,child=self.dns_installed_case()
        with self.assertRaisesRegex(ValueError,'exact_dns_transport_and_entry_parents'):
            probe.validate_dns_installed(root,backup,dict(child,predecessor_backup=str(root/'elsewhere')))

    def test_lot_enable_requires_both_real_protections_cleanup_original_ttl_and_exact_sources(self):
        from tools.deploy_successor_protection_lot import acceptance_valid
        hashes={'example':'exact'}
        proof=dict(test_kind='SYNTHETIC_DEMO_ENGINEERING_ONLY',protection_lot_probe=True,
            status='TWO_SYMBOL_REAL_DEMO_BATCH_PROTECTION_CLOSE_VERIFIED',symbols=['SKRUSDT','ETHUSDT'],
            stage_hashes=hashes,original_policy_restored_exact=True,after_boundary=[],boundary_ms=300000,
            attempts=[dict(symbol=s,candidate_id=str(i),status='PROTECTED_OPEN',finished_at_ms=310000)
                for i,s in enumerate(('SKRUSDT','ETHUSDT'))],
            cleanup=[dict(candidate_id=str(i),result=dict(status='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED')) for i in range(2)])
        self.assertTrue(acceptance_valid(proof,hashes))
        for change in (dict(protection_lot_probe=False),dict(status='BATCH_DRAINED'),dict(stage_hashes={}),
                       dict(original_policy_restored_exact=False),dict(after_boundary=[{}]),dict(cleanup=[])):
            self.assertFalse(acceptance_valid(dict(proof,**change),hashes))
        import copy
        late=copy.deepcopy(proof);late['attempts'][1]['finished_at_ms']=315000
        self.assertFalse(acceptance_valid(late,hashes))

    def test_incident_lot_probe_cannot_expand_scope_or_use_unproven_sources(self):
        args=dict(capacity10=False,restart=False,requested=None,installed=True,
            receipt=dict(tests=111,passed=True,entry_and_market_lot_intersection=True))
        self.assertEqual(probe.protection_lot_probe_symbols(**args),('SKRUSDT','ETHUSDT'))
        for change in (dict(capacity10=True),dict(restart=True),dict(requested='ANYUSDT'),
                       dict(installed=False),dict(receipt=dict(tests=101,passed=True))):
            with self.assertRaisesRegex(ValueError,'exact_paused_lot_probe'):
                probe.protection_lot_probe_symbols(**dict(args,**change))

    def idle_installed(self):
        root,parent,configured=self.config_installed()
        transport='execution_layer_v4/src/successor_demo_transport_v2.py'
        test='execution_layer_v4/tests/test_successor_session_idle_v2.py'
        hashes={}
        for rel in (transport,test):
            path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'idle')
            hashes[rel]=probe.sha(path)
        before={transport:'43ed5358e7592bf81c0fd92eae312d9e432e98c36bfca6c170aa1352e1e0ffad'}
        child=dict(passed=True,tests=88,skips=0,staging_tests=305,installed_hashes=hashes,
            original_hashes=before,protected_refresh=True,boundary_tests=8,
            idle_connection_retired_before_request=True,session_age_monotonic_and_thread_local=True,
            default_max_idle_seconds=60,idle_setting_bounds=[5,300],exchange_write_retry=False,
            signal_ttl_ms_unchanged=15000,quote_age_cap_ms_unchanged=2000,
            entry_and_protection_source_untouched=True,exchange_writes_by_tool=0,ledger_restored=False,
            predecessor_backup=str(parent))
        stage=dict(passed=True,tests=305,skips=0,hashes=hashes,baseline=before,modules=[
            'execution_layer_v4.tests.test_successor_read_recovery_v2',test[:-3].replace('/','.')])
        backup=root/'backups/idle';backup.mkdir()
        for filename,value in (('proof.json',child),('staging-proof.json',stage),
                               ('enabled.json',dict(original_policy_restored_exact=True))):
            (backup/filename).write_text(json.dumps(value))
        return root,backup,parent,child

    def test_idle_generation_covers_all_ten_files_and_cannot_skip_parent_or_drift(self):
        from unittest.mock import patch
        root,backup,parent,child=self.idle_installed()
        transport='execution_layer_v4/src/successor_demo_transport_v2.py'
        with patch('tools.collect_successor_exit_integration_proof.shared_rules_valid',return_value=True):
            self.assertEqual(10,len(probe.validate_installed(root,backup)['hashes']))
            (parent/'enabled.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'exact_enabled74'):probe.validate_installed(root,backup)
            (parent/'enabled.json').write_text(json.dumps(dict(original_policy_restored_exact=True)))
            (root/transport).write_bytes(b'drift')
            with self.assertRaisesRegex(ValueError,'exact_enabled88'):probe.validate_installed(root,backup)

    def test_zero_and_queue_generation_requires_twelve_files_and_full_parent_chain(self):
        from unittest.mock import patch
        from tools.deploy_successor_configure_zero import PREIMAGE
        root,idle,configured,prior=self.idle_installed()
        parent=json.loads((configured/'proof.json').read_text())
        parent['installed_hashes']={k:PREIMAGE[k] for k in parent['installed_hashes']}
        (configured/'proof.json').write_text(json.dumps(parent))
        staged=json.loads((configured/'staging-proof.json').read_text())
        staged['hashes']=parent['installed_hashes']
        (configured/'staging-proof.json').write_text(json.dumps(staged))
        hashes={}
        for rel in list(PREIMAGE)+['execution_layer_v4/tests/test_successor_transaction_queue_v2.py']:
            p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'zero-queue')
            hashes[rel]=probe.sha(p)
        child=dict(passed=True,tests=95,skips=0,staging_tests=312,installed_hashes=hashes,
            original_hashes=PREIMAGE,protected_refresh=True,boundary_tests=8,
            unconfigured_demo_leverage_zero_requires_explicit_write=True,zero_readback_rejected=True,
            post_write_exact_positive_readback_required=True,entry_and_protection_source_untouched=True,
            operator_leverage_range_unchanged=True,configuration_write_retry=False,
            signal_ttl_ms_unchanged=15000,exchange_writes_by_tool=0,ledger_restored=False,
            process_local_transaction_queue=True,sqlite_full_sync_preserved=True,cross_process_sqlite_lock_preserved=True,
            predecessor_backup=str(idle))
        backup=root/'backups/zero';backup.mkdir()
        stage=dict(passed=True,tests=312,skips=0,hashes=hashes,baseline=PREIMAGE)
        for name,value in (('proof.json',child),('staging-proof.json',stage),
                           ('enabled.json',dict(original_policy_restored_exact=True))):
            (backup/name).write_text(json.dumps(value))
        with patch('tools.collect_successor_exit_integration_proof.shared_rules_valid',return_value=True):
            self.assertEqual(12,len(probe.validate_installed(root,backup)['hashes']))
            (idle/'enabled.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'exact_enabled88'):probe.validate_installed(root,backup)
            (idle/'enabled.json').write_text(json.dumps(dict(original_policy_restored_exact=True)))
            (root/'execution_layer_v4/src/successor_reservations_v2.py').write_bytes(b'drift')
            with self.assertRaisesRegex(ValueError,'exact_enabled95'):probe.validate_installed(root,backup)

    def config_installed(self):
        root,previous,preflight,parent=self.preflight_installed()
        previous.rename(root/'backups/successor_entry_preflight_20261007T000000Z')
        gateway='execution_layer_v4/successor_demo_gateway_v2.py'
        files=(gateway,'execution_layer_v4/tests/test_successor_configure_exact_v2.py')
        hashes={}
        for rel in files:
            path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'configuration')
            hashes[rel]=probe.sha(path)
        gateway_parent=Path(parent['predecessor_backup'])
        prior=json.loads((gateway_parent/'install.json').read_text())
        prior.update(passed=True,installed_tests=34,staging_tests=244)
        prior['hashes'][gateway]='oldgateway'
        (gateway_parent/'install.json').write_text(json.dumps(prior))
        child=dict(passed=True,tests=74,staging_tests=291,skips=0,installed_hashes=hashes,
            original_hashes={gateway:'oldgateway'},predecessor_backup=str(gateway_parent),
            protected_refresh=True,boundary_tests=8,fresh_exact_config_read_required=True,
            no_cross_signal_configuration_cache=True,only_changed_settings_written=True,
            post_write_readback_required=True,operator_leverage_range_unchanged=True,
            entry_and_protection_logic_unchanged=True,configuration_write_retry=False,exchange_writes_by_tool=0)
        stage=dict(passed=True,tests=291,skips=0,hashes=hashes,baseline=child['original_hashes'])
        backup=root/'backups/configuration';backup.mkdir()
        (backup/'proof.json').write_text(json.dumps(child))
        (backup/'staging-proof.json').write_text(json.dumps(stage))
        (backup/'enabled.json').write_text(json.dumps(dict(original_policy_restored_exact=True)))
        return root,backup,child

    def test_installed_configure_requires_full_eight_file_runtime_inventory(self):
        from unittest.mock import patch
        root,backup,child=self.config_installed()
        with patch('tools.collect_successor_exit_integration_proof.shared_rules_valid',return_value=True):
            result=probe.validate_installed(root,backup)
        self.assertEqual(len(result['hashes']),8)
        self.assertEqual(result['hashes']['execution_layer_v4/successor_demo_gateway_v2.py'],child['installed_hashes']['execution_layer_v4/successor_demo_gateway_v2.py'])

    def test_installed_configure_rejects_missing_enable_or_gateway_drift(self):
        from unittest.mock import patch
        root,backup,child=self.config_installed()
        with patch('tools.collect_successor_exit_integration_proof.shared_rules_valid',return_value=True):
            (backup/'enabled.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'exact_enabled74'):probe.validate_installed(root,backup)
            (backup/'enabled.json').write_text(json.dumps(dict(original_policy_restored_exact=True)))
            (root/'execution_layer_v4/successor_demo_gateway_v2.py').write_bytes(b'drift')
            with self.assertRaisesRegex(ValueError,'exact_enabled74'):probe.validate_installed(root,backup)

    def preflight_installed(self):
        from tools.test_successor_integration_seal import IntegrationSealTests
        helper=IntegrationSealTests();self.addCleanup(helper.doCleanups)
        root,child,stage,enabled,parent,parent_stage,parent_enabled=helper.preflight_case()
        previous=root/'backups/stage'
        (previous/'install.json').write_text(json.dumps(parent))
        (previous/'staging-proof.json').write_text(json.dumps(parent_stage))
        (previous/'enabled.json').write_text(json.dumps(parent_enabled))
        backup=root/'backups/preflight';backup.mkdir()
        child['predecessor_backup']=str(previous)
        (backup/'proof.json').write_text(json.dumps(child))
        (backup/'staging-proof.json').write_text(json.dumps(stage))
        (backup/'enabled.json').write_text(json.dumps(enabled))
        return root,backup,child,parent

    def test_installed_preflight_requires_exact_parent_and_covers_full_runtime(self):
        from unittest.mock import patch
        root,backup,child,parent=self.preflight_installed()
        with patch('tools.collect_successor_exit_integration_proof.shared_rules_valid',return_value=True):
            result=probe.validate_installed(root,backup)
        self.assertEqual(result['hashes'],dict(parent['hashes'],**child['installed_hashes']))
        self.assertEqual(len(result['hashes']),6)

    def test_installed_preflight_rejects_changed_source_or_missing_enable(self):
        from unittest.mock import patch
        root,backup,child,parent=self.preflight_installed()
        with patch('tools.collect_successor_exit_integration_proof.shared_rules_valid',return_value=True):
            (backup/'enabled.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'exact_enabled63'):
                probe.validate_installed(root,backup)
            (backup/'enabled.json').write_text(json.dumps(dict(original_policy_restored_exact=True)))
            (root/'execution_layer_v4/src/successor_dispatch_v2.py').write_bytes(b'drift')
            with self.assertRaisesRegex(ValueError,'exact_enabled63'):
                probe.validate_installed(root,backup)

    def test_warm_ticks_uses_one_rules_get_for_ten_not_ten_account_preparations(self):
        from unittest.mock import Mock
        client=Mock();client.demo_get.return_value=dict(ok=True,data=dict(symbols=[dict(symbol=s,status='TRADING',
            filters=[dict(filterType='PRICE_FILTER',tickSize='.001')]) for s in probe.TEN_SYMBOLS]))
        self.assertEqual(len(probe.warm_ticks(client,probe.TEN_SYMBOLS)),10)
        client.demo_get.assert_called_once_with('/fapi/v1/exchangeInfo',signed=False)
        client.submit_algo_order.assert_not_called()

    def test_warm_ticks_missing_or_nontrading_symbol_fails_without_exchange_write(self):
        from unittest.mock import Mock
        client=Mock();client.demo_get.return_value=dict(ok=True,data=dict(symbols=[]))
        with self.assertRaises(ValueError):probe.warm_ticks(client,probe.TEN_SYMBOLS)
        client.submit_algo_order.assert_not_called()

    def test_ten_capacity_requires_explicit_installed_source(self):
        with self.assertRaises(ValueError):probe.controlled_symbols(True,False)
        self.assertEqual(len(set(probe.controlled_symbols(True,True))),10)
        self.assertEqual(probe.controlled_symbols(False,True),probe.SYMBOLS)

    def test_explicit_ten_engineering_symbols_supported_without_changing_gates(self):
        values=','.join(probe.TEN_SYMBOLS)
        self.assertEqual(probe.controlled_symbols(True,True,values),probe.TEN_SYMBOLS)

    def test_custom_symbols_cannot_expand_capacity_duplicate_or_escape_demo_boundary(self):
        values=','.join(probe.TEN_SYMBOLS)
        for request,capacity,installed in ((values,False,True),(values,True,False),
                (values+',BTCUSDT',True,True),(','.join(['ETHUSDT']*10),True,True),
                (values.replace('ETHUSDT','../../secret'),True,True),(values.lower(),True,True)):
            with self.assertRaises(ValueError):probe.controlled_symbols(capacity,installed,request)

    def capacity_case(self):
        plans=[dict(candidate_id=str(i)) for i in range(10)]
        attempts=[dict(candidate_id=str(i),status='PROTECTED_OPEN',finished_at_ms=314999) for i in range(10)]
        cleanup=[dict(candidate_id=str(i),result=dict(status='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED')) for i in range(10)]
        return plans,attempts,cleanup

    def test_capacity_requires_ten_unique_protected_owners_and_exact_cleanup(self):
        p,a,c=self.capacity_case();self.assertTrue(probe.batch_passed(p,a,c,[],300000,True))
        a[-1]['candidate_id']='0';self.assertFalse(probe.batch_passed(p,a,c,[],300000,True))

    def test_capacity_partial_batch_or_failed_protection_is_not_success(self):
        p,a,c=self.capacity_case();self.assertFalse(probe.batch_passed(p[:2],a[:2],c[:2],[],300000,True))
        a[-1]['status']='FINAL_DEADLINE_EXPIRED';self.assertFalse(probe.batch_passed(p,a,c,[],300000,True))

    def test_capacity_protection_after_original_deadline_is_not_success(self):
        p,a,c=self.capacity_case();a[-1]['finished_at_ms']=315000
        self.assertFalse(probe.batch_passed(p,a,c,[],300000,True))

    def test_loaded_eight_profile_cannot_satisfy_ten_fresh_acceptance(self):
        p,a,c=self.capacity_case();p,a,c=p[:8],a[:8],c[:8]
        self.assertTrue(probe.batch_passed(p,a,c,[dict(candidate_id='natural')],300000,False,loaded8=True))
        self.assertFalse(probe.batch_passed(p,a,c,[],300000,True))
        self.assertFalse(probe.batch_passed(p,a,c,[],300000,True,loaded8=True))

    def test_loaded_eight_preserves_deadline_and_cleanup_requirement(self):
        p,a,c=self.capacity_case();p,a,c=p[:8],a[:8],c[:8]
        a[-1]['finished_at_ms']=315000
        self.assertFalse(probe.batch_passed(p,a,c,[],300000,False,loaded8=True))
        a[-1]['finished_at_ms']=314999;c[-1]['result']['status']='CLEANUP_UNCERTAIN_NO_RETRY'
        self.assertFalse(probe.batch_passed(p,a,c,[],300000,False,loaded8=True))

    def test_capacity_uncertain_cleanup_or_active_owner_is_not_success(self):
        p,a,c=self.capacity_case();self.assertFalse(probe.batch_passed(p,a,c,[dict(candidate_id='0')],300000,True))
        c[-1]['result']['status']='CLEANUP_UNCERTAIN_NO_RETRY'
        self.assertFalse(probe.batch_passed(p,a,c,[],300000,True))

    def installed(self):
        root,backup,stage=self.stage()
        for rel in probe.FILES:
            path=root/rel;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes((backup/'staged-sources'/Path(rel).name).read_bytes())
        installed=dict(passed=True,installed_tests=53,staging_tests=263,skips=0,
            parallel_batch=True,hashes=stage['hashes'])
        (backup/'install.json').write_text(json.dumps(installed))
        (backup/'staging-proof.json').write_text(json.dumps(stage))
        (backup/'enabled.json').write_text(json.dumps(dict(policy_restored_exact=True)))
        return root,backup,stage,installed

    def test_installed_recovery_source_requires_exact_enabled_generation(self):
        root,backup,stage,installed=self.installed()
        self.assertEqual(probe.validate_installed(root,backup),stage)
        (root/probe.FILES[0]).write_bytes(b'drift')
        with self.assertRaisesRegex(ValueError,'installed_source_drift'):probe.validate_installed(root,backup)

    def test_installed_recovery_rejects_failed_skipped_wrong_or_unenabled_source(self):
        root,backup,stage,installed=self.installed()
        for change in (dict(passed=False),dict(installed_tests=34),dict(skips=1),dict(parallel_batch=False)):
            (backup/'install.json').write_text(json.dumps(dict(installed,**change)))
            with self.assertRaisesRegex(ValueError,'exact_enabled53'):probe.validate_installed(root,backup)
        (backup/'install.json').write_text(json.dumps(installed));(backup/'enabled.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'exact_enabled53'):probe.validate_installed(root,backup)

    def child_report(self,root,backup):
        reports=root/'research_lab/reports';reports.mkdir(parents=True)
        report=reports/'parent.json';output=reports/'child.json'
        value=dict(test_kind='SYNTHETIC_DEMO_ENGINEERING_ONLY',economic_validation=False,status='BATCH_DRAINED',
            recovery_owner_pid=probe.os.getppid(),stage_backup=str(backup),
            plans=[dict(candidate_id=str(i),symbol=s,synthetic_test=True) for i,s in enumerate(probe.SYMBOLS)])
        report.write_text(json.dumps(value));return report,output,value

    def test_recovery_child_cannot_use_report_from_an_unrelated_parent(self):
        root,backup,stage,installed=self.installed();report,output,value=self.child_report(root,backup)
        report.write_text(json.dumps(dict(value,recovery_owner_pid=-1)))
        with self.assertRaisesRegex(ValueError,'live_parent_recovery_delegation_required'):
            probe.recovery_child(root,report,output)
        self.assertFalse(output.exists())

    def test_recovery_child_requires_existing_parent_lock_before_exchange_reads(self):
        from unittest.mock import patch
        from execution_layer_v4.tests.test_successor_consumer_batch_v2 import granted_lock
        root,backup,stage,installed=self.installed();report,output,value=self.child_report(root,backup)
        config=root/'execution_layer_v4/config';config.mkdir()
        (config/'successor_demo_activation_v2.json').write_text(json.dumps(dict(orders_enabled=False)))
        with patch('execution_layer_v4.successor_demo_consumer_v2.write_lock',granted_lock):
            with self.assertRaisesRegex(ValueError,'parent_shared_write_lock_required'):
                probe.recovery_child(root,report,output)
        self.assertFalse(output.exists())

    def test_installer_requires_completed_real_probe_for_exact_staged_sources(self):
        from tools.deploy_shared_initial_account import verified_batch_probe
        root,backup,stage=self.stage();reports=root/'research_lab/reports';reports.mkdir(parents=True)
        report=reports/'successor_parallel_demo_20261007T000000Z.json'
        value=dict(status='TWO_SYMBOL_REAL_DEMO_BATCH_PROTECTION_CLOSE_VERIFIED',stage_hashes=stage['hashes'],
            test_kind='SYNTHETIC_DEMO_ENGINEERING_ONLY',economic_validation=False,canonical_code_changed=False,
            original_policy_restored_exact=True,attempts=[dict(status='PROTECTED_OPEN')]*2,
            cleanup=[dict(result=dict(status='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED'))]*2)
        with self.assertRaisesRegex(ValueError,'actual_same_source'):verified_batch_probe(root,stage)
        report.write_text(json.dumps(value));self.assertEqual(verified_batch_probe(root,stage),str(report))
        for change in (dict(stage_hashes={}),dict(status='BATCH_DRAINED'),dict(original_policy_restored_exact=False),dict(cleanup=[])):
            report.write_text(json.dumps(dict(value,**change)))
            with self.assertRaisesRegex(ValueError,'actual_same_source'):verified_batch_probe(root,stage)

    def test_capacity_flat_boundary_uses_three_bounded_global_reads(self):
        calls=[]
        def parallel(functions, *, deadline_ms):
            calls.append((set(functions),deadline_ms))
            return {k:dict(ok=True,data=f()) for k,f in functions.items()},{}
        client=SimpleNamespace(account=lambda:dict(positions=[dict(positionAmt='0')]),
            open_orders=lambda:[],open_algo_orders=lambda:dict(orders=[]))
        owner=SimpleNamespace(client=client,parallel=parallel)
        self.assertEqual([],probe.flat_capacity_boundary(owner,[]))
        self.assertEqual({'account','orders','algos'},calls[0][0])
        self.assertIsInstance(calls[0][1],int)
        for name,value in (('account',dict(positions=[dict(positionAmt='1')])),
                           ('open_orders',[{}]),('open_algo_orders',{})):
            saved=getattr(client,name);setattr(client,name,lambda value=value:value)
            with self.subTest(name=name),self.assertRaises(ValueError):probe.flat_capacity_boundary(owner,[])
            setattr(client,name,saved)
        with self.assertRaises(ValueError):probe.flat_capacity_boundary(owner,[{}])

    def test_capacity_flat_unknown_read_is_not_empty_success(self):
        owner=SimpleNamespace(client=SimpleNamespace(account=lambda:None,open_orders=lambda:None,
            open_algo_orders=lambda:None),parallel=lambda *a,**k:(dict(
                account=dict(ok=False,error=dict(code='ReadTimeout')),orders=dict(ok=True,data=[]),
                algos=dict(ok=True,data=[])),{}))
        with self.assertRaisesRegex(ValueError,'ReadTimeout'):probe.flat_capacity_boundary(owner,[])

    def test_every_explicit_capacity_symbol_can_build_original_geometry(self):
        symbols=probe.controlled_symbols(True,True,
            'XLMUSDT,SUIUSDT,TRXUSDT,BNBUSDT,DOGEUSDT,AAVEUSDT,ETCUSDT,BCHUSDT,NEARUSDT,ATOMUSDT')
        owner=SimpleNamespace(membership='a'*64,entry_policy='b'*64)
        for index,symbol in enumerate(symbols):
            plan=probe.make_plan(owner,symbol,'long' if index%2==0 else 'short',300000,
                dict(best_bid='10',best_ask='10.001'),'.001',300001,approved_symbols=symbols)
            self.assertEqual(symbol,plan['symbol'])
            self.assertEqual(314999,plan['expires_at_ms'])
            self.assertTrue(plan['synthetic_test'])
            self.assertEqual('NONE',plan['execution_authority'])
        with self.assertRaisesRegex(ValueError,'approved_controlled_pair'):
            probe.make_plan(owner,'ORCAUSDT','long',300000,{},'.01',300001,approved_symbols=symbols)

    def test_explicit_loaded8_is_bounded_and_does_not_enable_ten_fresh(self):
        requested='ETHUSDT,SOLUSDT,XRPUSDT,BNBUSDT,DOGEUSDT,LINKUSDT,TRXUSDT,BCHUSDT'
        symbols=probe.controlled_symbols(False,True,requested,loaded8=True)
        self.assertEqual(len(symbols),8)
        with self.assertRaises(ValueError):probe.controlled_symbols(True,True,requested,loaded8=True)

    def test_loaded8_bad_symbols_or_missing_installed_source_rejected(self):
        requested='ETHUSDT,SOLUSDT,XRPUSDT,BNBUSDT,DOGEUSDT,LINKUSDT,TRXUSDT,BCHUSDT'
        for value in (requested+',DOTUSDT',requested.replace('BCHUSDT','TRXUSDT'),
                      requested.replace('BCHUSDT','UNKNOWNUSDT')):
            with self.assertRaises(ValueError):probe.controlled_symbols(False,True,value,loaded8=True)
        with self.assertRaises(ValueError):probe.controlled_symbols(False,False,requested,loaded8=True)

    def test_loaded8_plan_geometry_and_original_deadline_remain_unchanged(self):
        symbols=probe.controlled_symbols(False,True,
            'ETHUSDT,SOLUSDT,XRPUSDT,BNBUSDT,DOGEUSDT,LINKUSDT,TRXUSDT,BCHUSDT',loaded8=True)
        owner=SimpleNamespace(membership='a'*64,entry_policy='b'*64)
        for symbol in symbols:
            plan=probe.make_plan(owner,symbol,'long',300000,dict(best_bid='10',best_ask='10.001'),'.001',300001)
            self.assertEqual(plan['expires_at_ms'],314999)
            self.assertFalse(plan['economic_validation'])

    def stage(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name)
        backup=root/'backups'/'stage';(backup/'staged-sources').mkdir(parents=True)
        for rel in probe.FILES:
            (backup/'staged-sources'/Path(rel).name).write_bytes(rel.encode())
        for rel in probe.BASELINE:
            path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'canonical')
        proof=dict(passed=True,tests=263,skips=0,exchange_writes=0,canonical_code_changed=False,
            hashes={rel:probe.sha(backup/'staged-sources'/Path(rel).name) for rel in probe.FILES},
            baseline={rel:probe.sha(root/rel) for rel in probe.BASELINE})
        (backup/'proof.json').write_text(json.dumps(proof));return root,backup,proof

    def test_exact_archived_stage_and_canonical_preimage_required(self):
        root,backup,proof=self.stage();self.assertEqual(probe.validate_stage(root,backup),proof)
        (root/next(iter(probe.BASELINE))).write_bytes(b'drift')
        with self.assertRaisesRegex(ValueError,'canonical_preimage_drift'):probe.validate_stage(root,backup)

    def test_no_failed_skipped_wrong_count_or_live_write_proof(self):
        root,backup,proof=self.stage()
        for key,value in [('passed',False),('skips',1),('tests',261),('exchange_writes',1),('canonical_code_changed',True)]:
            with self.subTest(key=key):
                (backup/'proof.json').write_text(json.dumps(dict(proof,**{key:value})))
                with self.assertRaisesRegex(ValueError,'exact263'):probe.validate_stage(root,backup)

    def test_source_inventory_drift_rejected_before_load(self):
        root,backup,proof=self.stage()
        (backup/'staged-sources'/Path(probe.FILES[0]).name).write_bytes(b'drift')
        with self.assertRaisesRegex(ValueError,'archived_staged_source_drift'):probe.validate_stage(root,backup)

    def test_long_short_plans_keep_original_deadline_and_none_authority(self):
        owner=SimpleNamespace(membership='a'*64,entry_policy='b'*64)
        for side in ('long','short'):
            plan=probe.make_plan(owner,'ETHUSDT',side,300000,dict(best_bid='2000',best_ask='2000.1'),'.01',300001)
            self.assertFalse(validate_signal_plan(plan,now_ms=300001))
            self.assertEqual(plan['expires_at_ms'],314999)
            self.assertTrue(plan['synthetic_test']);self.assertFalse(plan['economic_validation'])
            self.assertEqual(plan['execution_authority'],'NONE')
            self.assertEqual(plan['plan_hash'],digest({k:v for k,v in plan.items() if k!='plan_hash'}))

    def test_no_arbitrary_symbol_or_side_in_engineering_plan(self):
        for symbol,side in [('ORCAUSDT','long'),('ETHUSDT','other')]:
            with self.assertRaisesRegex(ValueError,'approved_controlled_pair'):
                probe.make_plan(None,symbol,side,300000,{},'.01',300001)
