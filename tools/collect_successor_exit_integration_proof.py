"""Read-only installed hash, natural protection and V4 UI evidence."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen


def current_seal_valid(root, proof, count, successors=()):
    if proof.get('passed') is not True or proof.get('tests') != count or proof.get('skips') != 0:
        return False
    hashes=proof.get('installed_hashes', {})
    if not hashes:
        return False
    for relative, expected in hashes.items():
        current=hashlib.sha256((root/relative).read_bytes()).hexdigest()
        if current==expected:
            continue
        if not any(s.get('original_hashes',{}).get(relative)==expected
                   and s.get('installed_hashes',{}).get(relative)==current for s in successors):
            return False
    return True


def ui_status_valid(root,proof,stage,timing,successors=()):
    app='execution_layer_v4/ui/app.py';js='execution_layer_v4/ui/static/app.js'
    test='execution_layer_v4/tests/test_ui_coverage_overview.py'
    originals={app:'edf7fc8f784882697ec5b7c1c6d1e89c1cea5b11c39a8a499c24215a3d4f8320',
        js:'bd5d95b10bffcbb3b450e20d9a240bbf0905849c4a35b009746fcbc905d3065b',
        test:'0062af715fe4074680a43a75028301e875bcff1b07305e1a092062fc6c27e680'}
    boundaries={'execution_layer_v4/config/settings.json',
        'execution_layer_v4/config/successor_demo_activation_v2.json','execution_layer_v4/successor_demo_consumer_v2.py'}
    return (current_seal_valid(root,proof,160)
        and proof.get('original_hashes')==originals and set(proof.get('installed_hashes',{}))==set(originals)
        and proof.get('parent_backup')=='close_publication_timing_20261006T143212Z'
        and timing.get('passed') is True and timing.get('tests')==18 and timing.get('skips')==0
        and timing.get('installed_hashes',{}).get(app)==originals[app]
        and stage.get('passed') is True and stage.get('tests')==160 and stage.get('skips')==0
        and stage.get('hashes')==proof.get('installed_hashes') and stage.get('baseline')==originals
        and stage.get('network')=='none' and stage.get('canonical_code_changed') is False
        and proof.get('exchange_writes')==0 and proof.get('container_restarts')==0
        and proof.get('status_errors_not_exchange_disconnect') is True
        and proof.get('refresh',{}).get('signal')=='HUP'
        and proof.get('refresh',{}).get('container_restarted') is False
        and set(proof.get('boundary_hashes',{}))==boundaries
        and all(hashlib.sha256((root/rel).read_bytes()).hexdigest()==h
                or any(s.get('original_hashes',{}).get(rel)==h
                       and s.get('installed_hashes',{}).get(rel)==hashlib.sha256((root/rel).read_bytes()).hexdigest()
                       for s in successors)
                for rel,h in proof.get('boundary_hashes',{}).items()))


def shared_preimage(root, shared, stage):
    """A read-only timeout fix must descend from the tested deployed consumer.

    Exact tested generations only, not an arbitrary count or hash whitelist.
    Preserve the original 146-suite preimage through the independently tested
    147 -> 150 suite transition. A failed/missing predecessor is not accepted.
    """
    count=shared.get('installed_tests');staged=shared.get('staging_tests')
    if (shared.get('passed') is not True or shared.get('skips')!=0
            or (count,staged) not in ((17,147),(20,150),(26,236))
            or stage.get('passed') is not True or stage.get('skips')!=0
            or stage.get('tests')!=staged or stage.get('hashes')!=shared.get('hashes')
            or not stage.get('baseline')):
        return None
    if count==17:
        return stage['baseline']
    if shared.get('initial_read_failure_isolation') is not True:
        return None
    if count==26 and shared.get('all_candidate_reads_isolated') is not True:
        return None
    parent=Path(shared.get('predecessor_backup') or '.')
    if parent.resolve().parent!=(root/'backups').resolve():
        return None
    try:
        previous=json.loads((parent/'install.json').read_text())
        previous_stage=json.loads((parent/'staging-proof.json').read_text())
    except (OSError,ValueError):
        return None
    expected_count,expected_stage=(20,150) if count==26 else (17,147)
    if (previous.get('installed_tests')!=expected_count or previous.get('staging_tests')!=expected_stage
            or stage['baseline']!=previous.get('hashes')):
        return None
    return shared_preimage(root,previous,previous_stage)


def shared_rules_valid(root, installed, stage, enabled, successors=()):
    """Exact tested child of read isolation; gateway ancestry checked separately."""
    consumer='execution_layer_v4/successor_demo_consumer_v2.py'
    prefetch='execution_layer_v4/tests/test_successor_full_prefetch_v2.py'
    gateway='execution_layer_v4/successor_demo_gateway_v2.py'
    test='execution_layer_v4/tests/test_successor_shared_rules_v2.py'
    files={consumer,prefetch,gateway,test}
    seal=dict(passed=installed.get('passed'),tests=installed.get('installed_tests'),
        skips=installed.get('skips'),installed_hashes=installed.get('hashes',{}))
    if (not current_seal_valid(root,seal,34,successors) or installed.get('staging_tests')!=244
            or installed.get('shared_rules_cohort') is not True
            or installed.get('all_candidate_reads_isolated') is not True
            or installed.get('protected_refresh') is not True
            or stage.get('passed') is not True or stage.get('tests')!=244 or stage.get('skips')!=0
            or stage.get('hashes')!=installed.get('hashes')
            or set(stage.get('hashes',{}))!=files or set(stage.get('baseline',{}))!=files-{test}
            or enabled.get('policy_restored_exact') is not True
            or not installed.get('boundary_hashes')
            or any(hashlib.sha256((root/rel).read_bytes()).hexdigest()!=h
                for rel,h in installed['boundary_hashes'].items())):
        return False
    parent=Path(installed.get('predecessor_backup') or '.')
    if parent.resolve().parent!=(root/'backups').resolve():return False
    try:
        prior=json.loads((parent/'install.json').read_text())
        prior_stage=json.loads((parent/'staging-proof.json').read_text())
    except (OSError,ValueError):return False
    return (prior.get('installed_tests')==26 and prior.get('staging_tests')==236
        and shared_preimage(root,prior,prior_stage) is not None
        and {rel:stage['baseline'][rel] for rel in (consumer,prefetch)}==prior.get('hashes'))


def parallel_batch_valid(root,installed,stage,enabled,successors=()):
    """Exact263/53 child, not a wildcard allowing arbitrary consumer drift."""
    consumer='execution_layer_v4/successor_demo_consumer_v2.py'
    dispatch='execution_layer_v4/src/successor_dispatch_v2.py'
    files={consumer,dispatch,'execution_layer_v4/src/successor_batch_v2.py',
        'execution_layer_v4/tests/test_successor_batch_v2.py',
        'execution_layer_v4/tests/test_successor_consumer_parallel_v2.py'}
    seal=dict(passed=installed.get('passed'),tests=installed.get('installed_tests'),
        skips=installed.get('skips'),installed_hashes=installed.get('hashes',{}),
        original_hashes=stage.get('baseline',{}))
    effective=seal
    for child in successors:effective=fold_exact_successor(effective,child)
    if (not current_seal_valid(root,seal,53,successors) or installed.get('staging_tests')!=263
            or installed.get('parallel_batch') is not True or installed.get('protected_refresh') is not True
            or stage.get('passed') is not True or stage.get('tests')!=263 or stage.get('skips')!=0
            or stage.get('hashes')!=installed.get('hashes') or set(stage.get('hashes',{}))!=files
            or set(stage.get('baseline',{}))!={consumer,dispatch}
            or stage.get('exchange_writes')!=0 or stage.get('canonical_code_changed') is not False
            or enabled.get('policy_restored_exact') is not True or not installed.get('boundary_hashes')
            or any(hashlib.sha256((root/rel).read_bytes()).hexdigest()!=h
                for rel,h in installed['boundary_hashes'].items())):return False
    parent=Path(installed.get('predecessor_backup') or '.')
    if parent.resolve().parent!=(root/'backups').resolve():return False
    try:
        prior=json.loads((parent/'install.json').read_text())
        prior_stage=json.loads((parent/'staging-proof.json').read_text())
        prior_enabled=json.loads((parent/'enabled.json').read_text())
        original=json.loads((root/'backups/successor_tp_transport_20261006T115816Z/tests.json').read_text())
    except (OSError,ValueError):return False
    return (original.get('passed') is True and original.get('tests')==146 and original.get('skips')==0
        and stage['baseline'][dispatch]==original.get('hashes',{}).get(dispatch)
        and stage['baseline'][consumer]==prior.get('hashes',{}).get(consumer)
        and shared_rules_valid(root,prior,prior_stage,prior_enabled,(effective,)+tuple(successors)))


def configure_exact_valid(root,proof,stage,enabled,parent,successors=()):
    gateway='execution_layer_v4/successor_demo_gateway_v2.py'
    files={gateway,'execution_layer_v4/tests/test_successor_configure_exact_v2.py'}
    return (current_seal_valid(root,proof,74,successors)
        and proof.get('staging_tests')==291
        and stage.get('passed') is True and stage.get('tests')==291 and stage.get('skips')==0
        and set(proof.get('installed_hashes',{}))==files
        and set(proof.get('original_hashes',{}))=={gateway}
        and stage.get('hashes')==proof['installed_hashes']
        and stage.get('baseline')==proof['original_hashes']
        and parent.get('passed') is True and parent.get('installed_tests')==34
        and parent.get('staging_tests')==244
        and parent.get('hashes',{}).get(gateway)==proof['original_hashes'][gateway]
        and proof.get('protected_refresh') is True and proof.get('boundary_tests')==8
        and enabled.get('original_policy_restored_exact') is True
        and all(proof.get(k) is True for k in ('fresh_exact_config_read_required',
            'no_cross_signal_configuration_cache','only_changed_settings_written',
            'post_write_readback_required','operator_leverage_range_unchanged',
            'entry_and_protection_logic_unchanged'))
        and proof.get('configuration_write_retry') is False
        and proof.get('exchange_writes_by_tool')==0)


def config_read_isolation_valid(root,proof,stage,parent,successors=()):
    from tools.deploy_successor_config_read_isolation import PREIMAGE,NEW
    return (current_seal_valid(root,proof,117,successors) and proof.get('staging_tests')==338
        and proof.get('original_hashes')==PREIMAGE
        and set(proof.get('installed_hashes',{}))==set(PREIMAGE)|{NEW}
        and stage.get('passed') is True and stage.get('tests')==338 and stage.get('skips')==0
        and stage.get('hashes')==proof.get('installed_hashes') and stage.get('baseline')==PREIMAGE
        and parent.get('passed') is True and parent.get('tests')==111
        and parent.get('installed_hashes',{}).get('execution_layer_v4/successor_demo_gateway_v2.py')==PREIMAGE['execution_layer_v4/successor_demo_gateway_v2.py']
        and all(proof.get(k) is True for k in ('initial_config_get_failure_isolated',
            'initial_config_get_scoped_to_original_deadline','unknown_configuration_write_still_aborts',
            'fixed_geometry_unchanged','original_deadline_unchanged','operator_limits_unchanged','protected_refresh'))
        and proof.get('configuration_write_retry') is False and proof.get('exchange_writes_by_tool')==0
        and proof.get('app_restarts')==0 and proof.get('ledger_restored') is False
        and proof.get('orders_enabled') is False and proof.get('boundary_tests')==8
        and type(proof.get('child',{}).get('requested_pid')) is int)


def protection_lot_valid(root,proof,stage,parent,successors=()):
    from tools.deploy_successor_protection_lot import PREIMAGE,NEW
    return (current_seal_valid(root,proof,111,successors)
        and proof.get('staging_tests')==328 and proof.get('original_hashes')==PREIMAGE
        and set(proof.get('installed_hashes',{}))==set(PREIMAGE)|{NEW}
        and stage.get('passed') is True and stage.get('tests')==328 and stage.get('skips')==0
        and stage.get('hashes')==proof['installed_hashes'] and stage.get('baseline')==PREIMAGE
        and parent.get('passed') is True and parent.get('tests')==101 and parent.get('staging_tests')==318
        and parent.get('installed_hashes',{}).get('execution_layer_v4/successor_demo_gateway_v2.py')==PREIMAGE['execution_layer_v4/successor_demo_gateway_v2.py']
        and all(proof.get(k) is True for k in ('entry_and_market_lot_intersection',
            'quantity_only_decreases','fixed_geometry_unchanged','original_deadline_unchanged',
            'protected_refresh','global_flat_verified'))
        and proof.get('exchange_writes')==0 and proof.get('app_restarts')==0
        and proof.get('orders_enabled') is False and proof.get('ledger_restored') is False
        and type(proof.get('child_pid')) is int and proof['child_pid']>0)


def early_preflight_valid(root,proof,stage,enabled,parent,successors=()):
    from tools.deploy_successor_early_preflight import PREIMAGE
    return (current_seal_valid(root,proof,101,successors)
        and proof.get('staging_tests')==318
        and proof.get('original_hashes')==PREIMAGE
        and set(proof.get('installed_hashes',{}))==set(PREIMAGE)|{'execution_layer_v4/tests/test_successor_early_preflight_v2.py'}
        and stage.get('passed') is True and stage.get('tests')==318 and stage.get('skips')==0
        and stage.get('hashes')==proof['installed_hashes'] and stage.get('baseline')==PREIMAGE
        and parent.get('passed') is True and parent.get('tests')==95 and parent.get('staging_tests')==312
        and parent.get('installed_hashes',{}).get('execution_layer_v4/successor_demo_gateway_v2.py')==PREIMAGE['execution_layer_v4/successor_demo_gateway_v2.py']
        and proof.get('protected_refresh') is True and proof.get('boundary_tests')==8
        and enabled.get('original_policy_restored_exact') is True
        and all(proof.get(k) is True for k in ('early_entry_identity_get','successful_path_get_count_unchanged',
            'at_most_one_speculative_identity_get_per_candidate','exact_preflight_identity_required',
            'final_account_after_configuration_unchanged','submit_admission_serial_unchanged',
            'original_quote_and_ttl_checks_unchanged','entry_and_protection_verification_unchanged'))
        and proof.get('existing_http_pool_workers')==7 and proof.get('exchange_write_retry') is False
        and proof.get('signal_ttl_ms_unchanged')==15000 and proof.get('quote_age_cap_ms_unchanged')==2000
        and proof.get('exchange_writes_by_tool')==0 and proof.get('ledger_restored') is False)


def configure_zero_valid(root,proof,stage,enabled,parent,successors=()):
    from tools.deploy_successor_configure_zero import PREIMAGE
    return (current_seal_valid(root,proof,95,successors)
        and proof.get('staging_tests')==312
        and stage.get('passed') is True and stage.get('tests')==312 and stage.get('skips')==0
        and set(proof.get('installed_hashes',{}))==set(PREIMAGE)|{'execution_layer_v4/tests/test_successor_transaction_queue_v2.py'}
        and proof.get('original_hashes')==PREIMAGE
        and stage.get('hashes')==proof['installed_hashes'] and stage.get('baseline')==PREIMAGE
        and parent.get('passed') is True and parent.get('tests')==88 and parent.get('staging_tests')==305
        and proof.get('protected_refresh') is True and proof.get('boundary_tests')==8
        and all(proof.get(k) is True for k in ('unconfigured_demo_leverage_zero_requires_explicit_write',
            'zero_readback_rejected','post_write_exact_positive_readback_required',
            'entry_and_protection_source_untouched','operator_leverage_range_unchanged',
            'process_local_transaction_queue','sqlite_full_sync_preserved','cross_process_sqlite_lock_preserved'))
        and proof.get('configuration_write_retry') is False and proof.get('signal_ttl_ms_unchanged')==15000
        and proof.get('exchange_writes_by_tool')==0 and proof.get('ledger_restored') is False
        and enabled.get('original_policy_restored_exact') is True)


def demo_dns_valid(root,proof,stage,enabled,parent):
    transport='execution_layer_v4/src/successor_demo_transport_v2.py'
    files={transport,'execution_layer_v4/src/successor_demo_dns_v2.py',
           'execution_layer_v4/tests/test_successor_demo_dns_v2.py'}
    baseline={transport:'178c83f352292093761937f2ca72ca19fdb5daf365a0b6a0fbf84f207f96b9d9'}
    probe=proof.get('staged_read_probe',{})
    results=probe.get('results',[])
    return (current_seal_valid(root,proof,133)
        and proof.get('staging_tests')==354 and proof.get('original_hashes')==baseline
        and set(proof.get('installed_hashes',{}))==files
        and parent.get('passed') is True and parent.get('tests')==88
        and parent.get('installed_hashes',{}).get(transport)==baseline[transport]
        and stage.get('passed') is True and stage.get('tests')==354 and stage.get('skips')==0
        and stage.get('hashes')==proof['installed_hashes'] and stage.get('baseline')==baseline
        and stage.get('network')=='none' and stage.get('canonical_code_changed') is False
        and proof.get('protected_refresh') is True and proof.get('boundary_tests')==8
        and proof.get('dns_cache_ttl_seconds')==30 and proof.get('connect_budget_seconds')==1.5
        and proof.get('read_attempt_total_seconds')==3.7
        and proof.get('signal_ttl_ms_unchanged')==15000 and proof.get('quote_age_cap_ms_unchanged')==2000
        and all(proof.get(key) is True for key in ('bounded_single_flight_dns',
            'original_tls_hostname_preserved','no_process_global_socket_patch',
            'expired_dns_answers_rejected','entry_and_protection_source_untouched'))
        and proof.get('exchange_write_retry') is False and proof.get('exchange_writes_by_tool')==0
        and proof.get('app_restarts')==0 and proof.get('ledger_restored') is False
        and enabled.get('original_policy_restored_exact') is True
        and probe.get('staged_evidence',{}).get('hashes')==proof['installed_hashes']
        and probe.get('staged_evidence',{}).get('tests')==354
        and probe.get('exchange_writes')==0 and probe.get('live_policy_changed') is False
        and probe.get('runtime_authority')=='NONE'
        and len(results)==10 and len({row.get('symbol') for row in results})==10
        and all(row.get('status')=='VALIDATED_INITIAL_READS' for row in results))


def session_idle_valid(root,proof,stage,enabled,parent,successors=()):
    transport='execution_layer_v4/src/successor_demo_transport_v2.py'
    test='execution_layer_v4/tests/test_successor_session_idle_v2.py'
    recovery='execution_layer_v4.tests.test_successor_read_recovery_v2'
    modules=stage.get('modules',[])
    return (current_seal_valid(root,proof,88,successors)
        and proof.get('staging_tests')==305
        and stage.get('passed') is True and stage.get('tests')==305 and stage.get('skips')==0
        and set(proof.get('installed_hashes',{}))=={transport,test}
        and proof.get('original_hashes')=={transport:'43ed5358e7592bf81c0fd92eae312d9e432e98c36bfca6c170aa1352e1e0ffad'}
        and stage.get('hashes')==proof['installed_hashes'] and stage.get('baseline')==proof['original_hashes']
        and parent.get('passed') is True and parent.get('tests')==74 and parent.get('staging_tests')==291
        and recovery in modules and test[:-3].replace('/','.') in modules
        and proof.get('protected_refresh') is True and proof.get('boundary_tests')==8
        and proof.get('idle_connection_retired_before_request') is True
        and proof.get('session_age_monotonic_and_thread_local') is True
        and proof.get('default_max_idle_seconds')==60 and proof.get('idle_setting_bounds')==[5,300]
        and proof.get('exchange_write_retry') is False
        and proof.get('signal_ttl_ms_unchanged')==15000 and proof.get('quote_age_cap_ms_unchanged')==2000
        and proof.get('entry_and_protection_source_untouched') is True
        and proof.get('exchange_writes_by_tool')==0 and proof.get('ledger_restored') is False
        and enabled.get('original_policy_restored_exact') is True)


def entry_preflight_valid(root, proof, stage, enabled, parent,successors=()):
    files={'execution_layer_v4/src/successor_dispatch_v2.py',
           'execution_layer_v4/successor_demo_consumer_v2.py',
           'execution_layer_v4/tests/test_successor_entry_preflight_v2.py'}
    originals=files-{'execution_layer_v4/tests/test_successor_entry_preflight_v2.py'}
    return (current_seal_valid(root,proof,63,successors)
        and proof.get('staging_tests')==280
        and stage.get('passed') is True and stage.get('tests')==280 and stage.get('skips')==0
        and set(proof.get('installed_hashes',{}))==files
        and set(proof.get('original_hashes',{}))==originals
        and stage.get('hashes')==proof['installed_hashes']
        and stage.get('baseline')==proof['original_hashes']
        and parent.get('passed') is True and parent.get('installed_tests')==53 and parent.get('staging_tests')==263
        and all(parent.get('hashes',{}).get(rel)==h for rel,h in proof['original_hashes'].items())
        and proof.get('protected_refresh') is True and proof.get('boundary_tests')==8
        and proof.get('exact_identity_get_outside_admission') is True
        and proof.get('fresh_quote_and_reservation_inside_admission') is True
        and proof.get('preflight_bound_to_symbol_and_client_id') is True
        and proof.get('single_entry_post_preserved') is True
        and proof.get('preflight_read_failure_is_candidate_local') is True
        and proof.get('original_signal_ttl_ms')==15000 and proof.get('original_quote_age_cap_ms')==2000
        and proof.get('exchange_writes_by_tool')==0
        and enabled.get('original_policy_restored_exact') is True)


def management_steps_valid(root, proof, staged):
    return bool(current_seal_valid(root, proof, 95)
        and proof.get('staging_tests') == 230 and staged.get('passed') is True
        and staged.get('tests') == 230 and staged.get('skips') == 0
        and proof.get('installed_hashes') == staged.get('hashes')
        and proof.get('original_hashes') == staged.get('baseline')
        and proof.get('normal_stop_step_budget_seconds') == 15
        and proof.get('legacy_safety_budget_seconds') == 60
        and proof.get('same_entry_corridor') is True
        and proof.get('lock_released_between_normal_stops') is True
        and proof.get('fresh_post_action_read_publication') is True)


def stop_moves_valid(root, proof, staged, enabled, successors=()):
    return bool(current_seal_valid(root, proof, 81, successors)
        and proof.get('staging_tests') == 216 and staged.get('passed') is True
        and staged.get('tests') == 216 and staged.get('skips') == 0
        and proof.get('installed_hashes') == staged.get('hashes')
        and proof.get('original_hashes') == staged.get('baseline')
        and proof.get('boundary_tests') == 8 and proof.get('protected_refresh') is True
        and proof.get('stop_identity_committed_before_post') is True
        and proof.get('unknown_stop_post_is_not_retried') is True
        and proof.get('pending_trigger_exit_ownership') is True
        and enabled.get('original_policy_restored_exact') is True)


def stop_rejection_valid(root, proof, staged, enabled, parent):
    files = {'execution_layer_v4/src/successor_stop_moves_v2.py',
             'execution_layer_v4/tests/test_successor_stop_moves_v2.py'}
    return bool(current_seal_valid(root, proof, 102)
        and proof.get('staging_tests') == 243 and staged.get('passed') is True
        and staged.get('tests') == 243 and staged.get('skips') == 0
        and set(proof.get('installed_hashes', {})) == files
        and proof['installed_hashes'] == staged.get('hashes')
        and proof.get('original_hashes') == staged.get('baseline')
        and all(proof['original_hashes'].get(p) == parent.get('installed_hashes', {}).get(p) for p in files)
        and proof.get('boundary_tests') == 8 and proof.get('protected_refresh') is True
        and proof.get('explicit_rejection_code') == -2021
        and proof.get('explicit_rejection_http_status') == 400
        and proof.get('unchanged_rejected_stop_not_resubmitted') is True
        and proof.get('unknown_stop_outcome_kept_pending') is True
        and proof.get('original_protection_preserved') is True
        and proof.get('existing_pending_preserved_exact') is True
        and proof.get('pending_refresh_tests') == 3
        and proof.get('exchange_writes_by_tool') == 0
        and enabled.get('original_policy_restored_exact') is True)


def fold_exact_successor(proof, successor):
    result = dict(proof, installed_hashes=dict(proof['installed_hashes']))
    for relative, old in proof['installed_hashes'].items():
        if successor.get('original_hashes', {}).get(relative) == old:
            result['installed_hashes'][relative] = successor['installed_hashes'][relative]
    return result


def management_flat_valid(root, child, staged, successors=()):
    return bool(current_seal_valid(root, child, 67, successors)
        and staged.get('passed') is True and staged.get('skips') == 0
        and staged.get('tests') == 202 and child.get('staging_tests') == 202
        and child.get('installed_hashes') == staged.get('hashes')
        and child.get('original_hashes') == staged.get('baseline')
        and child.get('authenticated_flat_evidence_required') is True
        and child.get('closed_preparation_siblings_skip_only_when_authenticated') is True)


def management_snapshot_parent(root, parent, child, staged, flat=None, flat_stage=None, stop=None):
    """Fold only the tested 45 -> 58 management GET consolidation preimage."""
    if flat is not None and not management_flat_valid(root, flat, flat_stage or {}, (stop,) if stop else ()):
        return None
    effective_flat = fold_exact_successor(flat, stop) if flat is not None and stop else flat
    if (not current_seal_valid(root, child, 58, (effective_flat,) if effective_flat is not None else ())
            or staged.get('passed') is not True or staged.get('skips') != 0
            or staged.get('tests') != 193 or child.get('staging_tests') != staged.get('tests')
            or child.get('installed_hashes') != staged.get('hashes')
            or child.get('original_hashes') != staged.get('baseline')
            or child.get('write_time_position_checks_unchanged') is not True
            or child.get('account_reads_for_ten_positions') != 1
            or parent.get('staging_tests') != 176):
        return None
    effective_child = dict(child, installed_hashes=dict(child['installed_hashes']))
    if flat is not None:
        for relative, old in child['installed_hashes'].items():
            if effective_flat['original_hashes'].get(relative) == old:
                effective_child['installed_hashes'][relative] = effective_flat['installed_hashes'][relative]
    if not current_seal_valid(root, parent, 45, (effective_child,)):
        return None
    effective = dict(parent, installed_hashes=dict(parent['installed_hashes']))
    for relative, old in parent['installed_hashes'].items():
        if child['original_hashes'].get(relative) == old:
            effective['installed_hashes'][relative] = effective_child['installed_hashes'][relative]
    return effective


def cadence_recovery_valid(root, proof, stage, parent, successors=()):
    files={'execution_layer_v4/sync_closed_trades_once.py',
           'execution_layer_v4/tests/test_closed_hot_first.py'}
    return (current_seal_valid(root,proof,40,successors)
        and proof.get('cadence_self_recovery') is True
        and proof.get('repair_cycle_is_hot_only') is True
        and proof.get('recovery_defer_uses_existing_interval') is True
        and proof.get('financial_history_untouched') is True
        and proof.get('history_rewritten') is False
        and set(proof.get('installed_hashes',{}))==files
        and set(proof.get('original_hashes',{}))==files
        and stage.get('passed') is True and stage.get('tests')==40 and stage.get('skips')==0
        and stage.get('hashes')==proof['installed_hashes']
        and stage.get('baseline')==proof['original_hashes']
        and parent.get('passed') is True and parent.get('tests')==29 and parent.get('skips')==0
        and all(parent.get('installed_hashes',{}).get(rel)==value
                for rel,value in proof['original_hashes'].items()))


def cadence_io_valid(root,proof,stage,parent,parent_stage,hot,successors=()):
    files={'execution_layer_v4/sync_closed_trades_once.py',
           'execution_layer_v4/tests/test_closed_hot_first.py'}
    effective = proof
    for child in successors:
        effective = fold_exact_successor(effective, child)
    return (current_seal_valid(root,proof,43,successors)
        and proof.get('due_attempt_io_isolated') is True
        and proof.get('cache_failure_is_hot_only') is True
        and proof.get('cache_failure_is_degraded') is True
        and proof.get('financial_history_untouched') is True
        and proof.get('history_rewritten') is False
        and proof.get('exchange_writes')==0 and proof.get('restarts')==0
        and set(proof.get('installed_hashes',{}))==files
        and set(proof.get('original_hashes',{}))==files
        and stage.get('passed') is True and stage.get('tests')==43 and stage.get('skips')==0
        and stage.get('hashes')==proof['installed_hashes']
        and stage.get('baseline')==proof['original_hashes']
        and proof['original_hashes']==parent.get('installed_hashes')
        and cadence_recovery_valid(root,parent,parent_stage,hot,(effective,)))


def closed_progress_valid(root,proof,stage,parent):
    sync='execution_layer_v4/sync_closed_trades_once.py'
    files={sync,'execution_layer_v4/tests/test_closed_progress_publication.py'}
    probe=proof.get('isolated_publication_probe',{})
    return (current_seal_valid(root,proof,89)
        and set(proof.get('installed_hashes',{}))==files
        and set(proof.get('original_hashes',{}))=={sync}
        and parent.get('passed') is True and parent.get('tests')==81 and parent.get('skips')==0
        and proof['original_hashes'][sync]==parent.get('installed_hashes',{}).get(sync)
        and stage.get('passed') is True and stage.get('tests')==89 and stage.get('skips')==0
        and stage.get('hashes')==proof['installed_hashes'] and stage.get('baseline')==proof['original_hashes']
        and all(proof.get(key) is True for key in ('verified_groups_publish_before_slow_read',
            'calling_process_only_publishes','first_publication_timing_preserved',
            'failed_publication_propagates','canonical_financial_enrichment_preserved',
            'single_financial_writer','entry_and_protection_source_untouched','financial_history_untouched'))
        and probe.get('passed') is True and probe.get('source_sha256')==proof['installed_hashes'][sync]
        and probe.get('first_database_publication_before_slow_read_finished') is True
        and probe.get('first_publication_times_preserved') is True
        and bool(probe.get('financial_parity')) and all(probe['financial_parity'].values())
        and probe.get('exchange_calls')==0 and probe.get('exchange_writes')==0
        and probe.get('live_financial_data_written') is False
        and proof.get('exchange_writes')==0 and proof.get('restarts')==0 and proof.get('history_rewritten') is False)


def closed_session_valid(root,proof,stage,direct,db_noop):
    sync='execution_layer_v4/sync_closed_trades_once.py'
    materializer='execution_layer_v4/materialize_closed_trades_duckdb.py'
    old_test='execution_layer_v4/tests/test_closed_progress_publication.py'
    files={sync,materializer,old_test,'execution_layer_v4/tests/test_closed_materialization_session.py'}
    probe=proof.get('isolated_publication_probe',{})
    profile=proof.get('isolated_changed_profile',{})
    profile_stage=profile.get('session_stage_proof',{})
    return (current_seal_valid(root,proof,93)
        and set(proof.get('installed_hashes',{}))==files
        and set(proof.get('original_hashes',{}))=={sync,materializer,old_test}
        and direct.get('passed') is True and direct.get('tests')==81 and direct.get('skips')==0
        and db_noop.get('passed') is True and db_noop.get('tests')==32 and db_noop.get('skips')==0
        and proof['original_hashes'][sync]==direct.get('installed_hashes',{}).get(sync)
        and proof['original_hashes'][materializer]==db_noop.get('installed_hashes',{}).get(materializer)
        and proof['original_hashes'][old_test]==proof['installed_hashes'][old_test]
        and stage.get('passed') is True and stage.get('tests')==93 and stage.get('skips')==0
        and stage.get('hashes')==proof['installed_hashes'] and stage.get('baseline')==proof['original_hashes']
        and all(proof.get(key) is True for key in ('verified_groups_publish_before_slow_read',
            'calling_process_only_publishes','first_publication_timing_preserved','failed_publication_propagates',
            'canonical_financial_enrichment_preserved','single_financial_writer','entry_and_protection_source_untouched',
            'financial_history_untouched','one_connection_per_sync_cycle','worker_and_root_session_ownership_checked',
            'normal_shutdown_checkpoint_retained','wal_durability_unchanged','lazy_session_open'))
        and probe.get('passed') is True and probe.get('source_sha256')==proof['installed_hashes'][sync]
        and probe.get('single_owned_materialization_session') is True
        and probe.get('first_database_publication_before_slow_read_finished') is True
        and probe.get('first_publication_times_preserved') is True
        and bool(probe.get('financial_parity')) and all(probe['financial_parity'].values())
        and probe.get('exchange_calls')==0 and probe.get('exchange_writes')==0
        and probe.get('live_financial_data_written') is False
        and profile_stage.get('hashes')==proof['installed_hashes']
        and profile_stage.get('baseline')==proof['original_hashes']
        and profile_stage.get('passed') is True and profile_stage.get('tests')==93 and profile_stage.get('skips')==0
        and profile.get('exchange_calls')==0 and profile.get('live_financial_writes')==0
        and profile.get('live_database_written') is False
        and {c.get('name') for c in profile.get('cases',[])}==
            {'copied_metadata_alignment','one_payload_update','nine_payload_updates','unchanged'}
        and all(c.get('result',{}).get('parity') and all(c['result']['parity'].values()) for c in profile.get('cases',[]))
        and len(profile.get('session_shutdown_timings',[]))==1
        and proof.get('exchange_writes')==0 and proof.get('restarts')==0 and proof.get('history_rewritten') is False)


def closed_direct_exit_valid(root,proof,stage,parent,successors=()):
    sync='execution_layer_v4/sync_closed_trades_once.py'
    files={sync,'execution_layer_v4/tests/test_closed_direct_exit_v2.py'}
    return (current_seal_valid(root,proof,81,successors)
        and set(proof.get('installed_hashes',{}))==files
        and set(proof.get('original_hashes',{}))=={sync}
        and parent.get('passed') is True and parent.get('tests')==75 and parent.get('skips')==0
        and proof['original_hashes'][sync]==parent.get('installed_hashes',{}).get(sync)
        and stage.get('passed') is True and stage.get('tests')==81 and stage.get('skips')==0
        and stage.get('hashes')==proof['installed_hashes']
        and stage.get('baseline')==proof['original_hashes']
        and all(proof.get(key) is True for key in ('exact_persisted_direct_exit_hint',
            'fresh_authenticated_exit_required','algo_exit_fallback_preserved',
            'full_attribution_bounds_preserved','single_financial_writer',
            'entry_and_protection_source_untouched','financial_history_untouched'))
        and proof.get('exchange_writes')==0 and proof.get('restarts')==0
        and proof.get('history_rewritten') is False)


def closed_zero_pnl_valid(root,proof,stage,parent,successors=()):
    sync='execution_layer_v4/sync_closed_trades_once.py'
    files={sync,'execution_layer_v4/tests/test_closed_zero_pnl_fills.py'}
    return (current_seal_valid(root,proof,75,successors)
        and set(proof.get('installed_hashes',{}))==files
        and set(proof.get('original_hashes',{}))=={sync}
        and parent.get('passed') is True and parent.get('tests')==59 and parent.get('skips')==0
        and proof['original_hashes'][sync]==parent.get('installed_hashes',{}).get(sync)
        and stage.get('passed') is True and stage.get('tests')==75 and stage.get('skips')==0
        and stage.get('hashes')==proof['installed_hashes']
        and stage.get('baseline')==proof['original_hashes']
        and all(proof.get(key) is True for key in ('zero_pnl_exit_quantity_preserved',
            'zero_pnl_exit_commission_preserved','partial_exit_not_published',
            'full_attribution_bounds_preserved','single_financial_writer',
            'entry_and_protection_source_untouched','financial_history_untouched'))
        and proof.get('exchange_writes')==0 and proof.get('restarts')==0
        and proof.get('history_rewritten') is False)


def closed_parallel_valid(root, proof, stage, parent,successors=()):
    sync = 'execution_layer_v4/sync_closed_trades_once.py'
    files = {sync, 'execution_layer_v4/tests/test_closed_parallel_reads.py'}
    return (current_seal_valid(root, proof, 59,successors)
        and set(proof.get('installed_hashes', {})) == files
        and set(proof.get('original_hashes', {})) == {sync}
        and stage.get('passed') is True and stage.get('tests') == 59 and stage.get('skips') == 0
        and stage.get('hashes') == proof['installed_hashes']
        and stage.get('baseline') == proof['original_hashes']
        and parent.get('passed') is True and parent.get('tests') == 43 and parent.get('skips') == 0
        and parent.get('installed_hashes', {}).get(sync) == proof['original_hashes'][sync]
        and proof.get('bounded_get_workers') == 4
        and proof.get('bounded_transport_get_retry') == 1
        and proof.get('actual_closed_rows') == 8 and proof.get('actual_projection_parity') is True
        and proof.get('single_financial_writer') is True
        and proof.get('full_attribution_bounds_preserved') is True
        and proof.get('no_speculative_algo_reads') is True
        and proof.get('financial_history_untouched') is True
        and proof.get('entry_and_protection_source_untouched') is True
        and proof.get('exchange_writes') == 0 and proof.get('restarts') == 0
        and proof.get('history_rewritten') is False)


def closed_sync_wake_valid(root,proof,stage,parent):
    run='execution_layer_v4/run_sync_once.sh'
    test='execution_layer_v4/tests/test_closed_hot_first.py'
    files={run,test,'execution_layer_v4/wake_closed_sync_once.py',
           'execution_layer_v4/tests/test_closed_sync_wake.py'}
    return (current_seal_valid(root,proof,52)
        and set(proof.get('installed_hashes',{}))==files
        and set(proof.get('original_hashes',{}))=={run,test}
        and parent.get('passed') is True and parent.get('tests')==44 and parent.get('skips')==0
        and all(proof['original_hashes'][key]==parent.get('installed_hashes',{}).get(key)
                for key in (run,test))
        and stage.get('passed') is True and stage.get('tests')==52 and stage.get('skips')==0
        and stage.get('hashes')==proof['installed_hashes']
        and stage.get('baseline')==proof['original_hashes']
        and all(proof.get(key) is True for key in ('single_financial_writer',
            'financial_sync_lock_unchanged','hint_only_no_financial_truth',
            'no_recursive_event_watch','watcher_financial_fd_closed',
            'outer_cadence_unchanged','financial_history_untouched'))
        and proof.get('watch_window_seconds')==30 and proof.get('watcher_exchange_calls')==0
        and proof.get('exchange_writes')==0 and proof.get('restarts')==0
        and proof.get('history_rewritten') is False)


def telemetry_isolation_valid(root,proof,stage,hot,cadence_io,successors=()):
    run='execution_layer_v4/run_sync_once.sh'
    test='execution_layer_v4/tests/test_closed_hot_first.py'
    files={run,test,'execution_layer_v4/run_sync_telemetry_once.sh',
           'execution_layer_v4/tests/test_closed_telemetry_isolation.py'}
    return (current_seal_valid(root,proof,44,successors)
        and set(proof.get('installed_hashes',{}))==files
        and set(proof.get('original_hashes',{}))=={run,test}
        and proof['original_hashes'][run]==hot.get('installed_hashes',{}).get(run)
        and proof['original_hashes'][test]==cadence_io.get('installed_hashes',{}).get(test)
        and stage.get('passed') is True and stage.get('tests')==44 and stage.get('skips')==0
        and stage.get('hashes')==proof['installed_hashes']
        and stage.get('baseline')==proof['original_hashes']
        and all(proof.get(key) is True for key in ('single_financial_writer',
            'financial_sync_lock_unchanged','background_financial_lock_fd_closed',
            'bounded_telemetry_single_flight','outer_cadence_unchanged',
            'financial_history_untouched','entry_and_protection_source_untouched'))
        and proof.get('exchange_writes')==0 and proof.get('restarts')==0
        and proof.get('history_rewritten') is False)


def public_shards_valid(root, proof, stage, successors=()):
    run='research_lab/cpc_successor_v1/run_coverage_feed_v2.py'
    test='research_lab/cpc_successor_v1/tests/test_full_universe_core.py'
    originals={run:'77e94e2d250f6e2dbd22271fb264bc306a7ebb24fb336151b43035fc0aaf90db',
               test:'20ab32361860d55d474794fa99fc7f298484883c4330adbeceddc7995a4defa0'}
    files=set(originals)|{'research_lab/cpc_successor_v1/public_socket_shards_v2.py',
                         'research_lab/cpc_successor_v1/tests/test_public_socket_shards_v2.py'}
    return (current_seal_valid(root,proof,21,successors)
        and proof.get('original_hashes')==originals
        and set(proof.get('installed_hashes',{}))==files
        and stage.get('passed') is True and stage.get('tests')==363 and stage.get('skips')==0
        and stage.get('baseline')==originals and stage.get('hashes')==proof['installed_hashes']
        and stage.get('network')=='none' and stage.get('canonical_code_changed') is False
        and proof.get('exchange_writes')==0 and proof.get('full_universe_retained') is True
        and proof.get('entry_ttl_unchanged_ms')==15000
        and proof.get('history_truth_unchanged') is True
        and proof.get('financial_sources_unchanged') is True)


VOLUME_BASELINE={
    'research_lab/cpc_successor_v1/public_5m_feed_v2.py':'cd07c186b2171c7823fb6c4434dee7f3a8a1e31457ebb814a1477876fa96be4c',
    'research_lab/cpc_successor_v1/entry_admission_v2.py':'dc9c2aed721e8632c8c43c9b819ac9a011698a61d5d68fff832b0ae8e0c3ef62'}
VOLUME_HASHES={
    'research_lab/cpc_successor_v1/public_5m_feed_v2.py':'05e80004e7b9f074f939a65d7486bd4bd0a771828b18357259b44e213284f63a',
    'research_lab/cpc_successor_v1/entry_admission_v2.py':'7436fa0ede9797145c870e6b72c22a244e3812ef06fd38cf4d26e0cacc80e4e0',
    'research_lab/cpc_successor_v1/bar_volume_v3.py':'8a05179f3d3780e1a693eeb42bf0d9fb9ac07a48a4ef3085355b513d184126d8'}


def volume_retention_valid(root,proof,stage,parent):
    """Accept only this tested metadata generation; no wildcard hash replacement."""
    core='research_lab/cpc_successor_v1/entry_admission_v2.py'
    if not (proof.get('passed') is True and proof.get('tests')==81 and proof.get('skips')==0
            and proof.get('original_hashes')==VOLUME_BASELINE
            and proof.get('installed_hashes')==VOLUME_HASHES
            and stage.get('schema_version')=='SuccessorVolumeRetentionStageProofV1'
            and stage.get('passed') is True and stage.get('tests')==125 and stage.get('skips')==0
            and stage.get('candidate_hashes')==VOLUME_HASHES
            and stage.get('native_preimages')==VOLUME_BASELINE
            and stage.get('deployment_state')=='STAGING_ONLY'
            and stage.get('financial_rules_changed') is False
            and parent.get('passed') is True and parent.get('tests')==54
            and parent.get('installed_hashes',{}).get(core)==VOLUME_BASELINE[core]
            and proof.get('entry_ttl_unchanged_ms')==15000
            and proof.get('exchange_writes_by_tool')==0
            and all(proof.get(key) is True for key in
                ('price_evidence_unchanged','financial_sources_unchanged','no_cached_close_admission'))):
        return False
    return current_seal_valid(root,proof,81)


def history_checkpoint_valid(root, proof, stage, source, successors=()):
    run='research_lab/cpc_successor_v1/run_coverage_feed_v2.py'
    core='research_lab/cpc_successor_v1/entry_admission_v2.py'
    originals={core:'ddc99e6b2b88fb9520a1d36bb8edbb05d61a50a29083bdc1058e1352e9442dba',
               run:'d5d185ba32adfbf247b471fe15ca5611430e092005e885421bbaf640eeda9298'}
    files=set(originals)|{'research_lab/cpc_successor_v1/history_checkpoint_v2.py',
        'research_lab/cpc_successor_v1/tests/test_history_checkpoint_v2.py',
        'research_lab/cpc_successor_v1/tests/test_history_checkpoint_worker_v2.py'}
    return (current_seal_valid(root,proof,54,successors)
        and proof.get('original_hashes')==originals
        and source.get('passed') is True and source.get('tests')==21 and source.get('skips')==0
        and source.get('installed_hashes',{}).get(run)==originals[run]
        and set(proof.get('installed_hashes',{}))==files
        and stage.get('passed') is True and stage.get('tests')==381 and stage.get('skips')==0
        and stage.get('baseline')==originals and stage.get('hashes')==proof['installed_hashes']
        and stage.get('parent_backup')=='successor_public_shards_staging_20261008T164458Z'
        and stage.get('network')=='none' and stage.get('canonical_code_changed') is False
        and stage.get('exchange_writes')==0 and proof.get('exchange_writes')==0
        and all(stage.get(k) is True for k in ('original_ttl_and_receipt_clocks_unchanged',
            'no_cached_close_admission','no_extra_binance_requests'))
        and all(proof.get(k) is True for k in ('full_universe_retained','history_truth_unchanged',
            'financial_sources_unchanged','no_cached_close_admission','no_extra_binance_requests'))
        and proof.get('entry_ttl_unchanged_ms')==15000)


def main():
    from tools.verify_successor_full_universe import account_evidence
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    root=Path('/srv/ai-server/trading')
    backup=root/'backups/successor_tp_transport_20261006T115816Z'
    seal=json.loads((backup/'tests.json').read_text())
    if not seal['passed'] or seal.get('skips')!=0:raise ValueError('installed_tests_required')
    source_paths=sorted((root/'backups').glob('successor_public_shards_20*/proof.json'))
    source=json.loads(source_paths[-1].read_text()) if source_paths else {}
    source_stage=json.loads((source_paths[-1].parent/'staging-proof.json').read_text()) if source_paths else {}
    checkpoint_paths=sorted((root/'backups').glob('successor_history_checkpoint_20*/proof.json'))
    checkpoint=json.loads(checkpoint_paths[-1].read_text()) if checkpoint_paths else {}
    checkpoint_stage=json.loads((checkpoint_paths[-1].parent/'staging-proof.json').read_text()) if checkpoint_paths else {}
    volume_paths=sorted((root/'backups').glob('successor_volume_retention_20*/proof.json'))
    volume=json.loads(volume_paths[-1].read_text()) if volume_paths else {}
    volume_stage=json.loads((volume_paths[-1].parent/'staging-proof.json').read_text()) if volume_paths else {}
    volume_valid=volume_retention_valid(root,volume,volume_stage,checkpoint) if volume_paths else False
    if volume_paths and not volume_valid:raise ValueError('volume_retention_proof_invalid')
    checkpoint_valid=history_checkpoint_valid(root,checkpoint,checkpoint_stage,source,
        (volume,) if volume_valid else ()) if checkpoint_paths else False
    if checkpoint_paths and not checkpoint_valid:raise ValueError('history_checkpoint_proof_invalid')
    source_valid=public_shards_valid(root,source,source_stage,(checkpoint,) if checkpoint_valid else ()) if source_paths else False
    if source_paths and not source_valid:raise ValueError('public_source_shard_proof_invalid')
    if checkpoint_valid:
        if volume_valid:checkpoint=fold_exact_successor(checkpoint,volume)
        source=fold_exact_successor(source,checkpoint)
    batch_paths=sorted((root/'backups').glob('successor_parallel_batch_20*/install.json'))
    batch=json.loads(batch_paths[-1].read_text()) if batch_paths else {}
    batch_stage=json.loads((batch_paths[-1].parent/'staging-proof.json').read_text()) if batch_paths else {}
    batch_enabled=json.loads((batch_paths[-1].parent/'enabled.json').read_text()) if batch_paths else {}
    preflight_paths=sorted((root/'backups').glob('successor_entry_preflight_20*/proof.json'))
    preflight=json.loads(preflight_paths[-1].read_text()) if preflight_paths else {}
    preflight_stage=json.loads((preflight_paths[-1].parent/'staging-proof.json').read_text()) if preflight_paths else {}
    preflight_enabled=json.loads((preflight_paths[-1].parent/'enabled.json').read_text()) if preflight_paths else {}
    configure_paths=sorted((root/'backups').glob('successor_configure_exact_20*/proof.json'))
    configure=json.loads(configure_paths[-1].read_text()) if configure_paths else {}
    configure_stage=json.loads((configure_paths[-1].parent/'staging-proof.json').read_text()) if configure_paths else {}
    configure_enabled=json.loads((configure_paths[-1].parent/'enabled.json').read_text()) if configure_paths else {}
    configure_parent=Path(configure.get('predecessor_backup') or '.')
    if configure_paths and configure_parent.resolve().parent!=(root/'backups').resolve():
        raise ValueError('configure_exact_gateway_parent_required')
    configure_prior=json.loads((configure_parent/'install.json').read_text()) if configure_paths else {}
    zero_paths=sorted((root/'backups').glob('successor_configure_zero_20*/proof.json'))
    zero=json.loads(zero_paths[-1].read_text()) if zero_paths else {}
    zero_stage=json.loads((zero_paths[-1].parent/'staging-proof.json').read_text()) if zero_paths else {}
    zero_enabled=json.loads((zero_paths[-1].parent/'enabled.json').read_text()) if zero_paths else {}
    zero_parent=Path(zero.get('predecessor_backup') or '.')
    if zero_paths and zero_parent.resolve().parent!=(root/'backups').resolve():
        raise ValueError('configure_zero_idle_parent_required')
    zero_prior=json.loads((zero_parent/'proof.json').read_text()) if zero_paths else {}
    early_paths=sorted((root/'backups').glob('successor_early_preflight_20*/proof.json'))
    early=json.loads(early_paths[-1].read_text()) if early_paths else {}
    early_stage=json.loads((early_paths[-1].parent/'staging-proof.json').read_text()) if early_paths else {}
    early_enabled=json.loads((early_paths[-1].parent/'enabled.json').read_text()) if early_paths else {}
    lot_paths=sorted((root/'backups').glob('successor_protection_lot_20*/proof.json'))
    lot=json.loads(lot_paths[-1].read_text()) if lot_paths else {}
    lot_stage=json.loads((lot_paths[-1].parent/'staging-proof.json').read_text()) if lot_paths else {}
    config_read_paths=sorted((root/'backups').glob('successor_config_read_isolation_20*/proof.json'))
    config_read=json.loads(config_read_paths[-1].read_text()) if config_read_paths else {}
    config_read_stage=json.loads((config_read_paths[-1].parent/'staging-proof.json').read_text()) if config_read_paths else {}
    config_read_valid=config_read_isolation_valid(root,config_read,config_read_stage,lot) if config_read_paths else False
    if config_read_paths and (not config_read_valid or Path(config_read.get('predecessor_backup') or '.')!=lot_paths[-1].parent):
        raise ValueError('initial_config_read_exact_lot_parent_required')
    lot_valid=protection_lot_valid(root,lot,lot_stage,early,(config_read,) if config_read_valid else ()) if lot_paths else False
    if lot_paths and (not lot_valid or Path(lot.get('predecessor_backup') or '.')!=early_paths[-1].parent):
        raise ValueError('protection_lot_exact_early_parent_required')
    if config_read_valid:
        effective=fold_exact_successor(lot,config_read)
        for rel,h in config_read['installed_hashes'].items():
            if rel not in effective['installed_hashes']:
                effective['installed_hashes'][rel]=h
                if rel in config_read['original_hashes']:effective['original_hashes'][rel]=config_read['original_hashes'][rel]
        lot=effective
    early_valid=early_preflight_valid(root,early,early_stage,early_enabled,zero,(lot,) if lot_valid else ()) if early_paths else False
    if early_paths and (not early_valid or Path(early.get('predecessor_backup') or '.')!=zero_paths[-1].parent):
        raise ValueError('early_preflight_exact_zero_parent_required')
    if lot_valid:early=fold_exact_successor(early,lot)
    preflight_valid=entry_preflight_valid(root,preflight,preflight_stage,preflight_enabled,batch,
        (early,) if early_valid else ()) if preflight_paths else False
    if preflight_paths and not preflight_valid:raise ValueError('entry_preflight_generation_not_proven')
    if early_valid:preflight=fold_exact_successor(preflight,early)
    zero_valid=configure_zero_valid(root,zero,zero_stage,zero_enabled,zero_prior,
        (early,) if early_valid else ()) if zero_paths else False
    if zero_paths and not zero_valid:raise ValueError('configure_zero_generation_not_proven')
    if early_valid:zero=fold_exact_successor(zero,early)
    configure_valid=configure_exact_valid(root,configure,configure_stage,configure_enabled,configure_prior,
        (zero,) if zero_valid else ()) if configure_paths else False
    if configure_paths and not configure_valid:raise ValueError('configure_exact_generation_not_proven')
    idle_paths=sorted((root/'backups').glob('successor_session_idle_20*/proof.json'))
    idle=json.loads(idle_paths[-1].read_text()) if idle_paths else {}
    idle_stage=json.loads((idle_paths[-1].parent/'staging-proof.json').read_text()) if idle_paths else {}
    idle_enabled=json.loads((idle_paths[-1].parent/'enabled.json').read_text()) if idle_paths else {}
    dns_paths=sorted((root/'backups').glob('successor_dns_20*/proof.json'))
    dns=json.loads(dns_paths[-1].read_text()) if dns_paths else {}
    dns_stage=json.loads((dns_paths[-1].parent/'staging-proof.json').read_text()) if dns_paths else {}
    dns_enabled=json.loads((dns_paths[-1].parent/'enabled.json').read_text()) if dns_paths else {}
    dns_valid=demo_dns_valid(root,dns,dns_stage,dns_enabled,idle) if dns_paths else False
    if dns_paths and (not dns_valid or not idle_paths
            or Path(dns.get('predecessor_backup') or '.')!=idle_paths[-1].parent):
        raise ValueError('demo_dns_exact_idle_parent_required')
    idle_valid=session_idle_valid(root,idle,idle_stage,idle_enabled,configure,
        (dns,) if dns_valid else ()) if idle_paths else False
    if idle_paths and (not idle_valid or not configure_valid
            or Path(idle.get('predecessor_backup') or '.')!=configure_paths[-1].parent):
        raise ValueError('session_idle_exact_configuration_parent_required')
    if zero_valid and (not idle_valid or zero_parent!=idle_paths[-1].parent):
        raise ValueError('configure_zero_exact_idle_parent_required')
    configure_effective=fold_exact_successor(configure,zero) if zero_valid else configure
    if not idle_paths and hashlib.sha256((root/'execution_layer_v4/src/successor_demo_transport_v2.py').read_bytes()).hexdigest()!='43ed5358e7592bf81c0fd92eae312d9e432e98c36bfca6c170aa1352e1e0ffad':
        raise ValueError('original_demo_transport_preimage_drift')
    batch_valid=parallel_batch_valid(root,batch,batch_stage,batch_enabled,
        tuple(p for p,valid in ((preflight,preflight_valid),(configure_effective,configure_valid),(lot,lot_valid)) if valid)) if batch_paths else False
    if batch_paths and not batch_valid:raise ValueError('parallel_batch_generation_not_proven')
    batch_seal=dict(installed_hashes=batch.get('hashes',{}),original_hashes=batch_stage.get('baseline',{}))
    if preflight_valid:batch_seal=fold_exact_successor(batch_seal,preflight)
    rules_paths=sorted((root/'backups').glob('successor_shared_rules_20*/install.json'))
    rules=json.loads(rules_paths[-1].read_text()) if rules_paths else {}
    rules_stage=json.loads((rules_paths[-1].parent/'staging-proof.json').read_text()) if rules_paths else {}
    rules_enabled=json.loads((rules_paths[-1].parent/'enabled.json').read_text()) if rules_paths else {}
    if configure_valid and configure_parent!=rules_paths[-1].parent:
        raise ValueError('configure_exact_same_shared_gateway_parent_required')
    rules_valid=shared_rules_valid(root,rules,rules_stage,rules_enabled,
        tuple(p for p,valid in ((batch_seal,batch_valid),(configure_effective,configure_valid),(lot,lot_valid)) if valid)) if rules_paths else False
    if rules_paths and not rules_valid:raise ValueError('shared_rules_generation_not_proven')
    rules_seal=dict(installed_hashes=rules.get('hashes',{}),original_hashes=rules_stage.get('baseline',{}))
    if batch_valid:
        if not rules_valid or str(rules_paths[-1].parent)!=batch.get('predecessor_backup'):
            raise ValueError('parallel_batch_exact_shared_parent_required')
        rules_seal=fold_exact_successor(rules_seal,batch_seal)
    if configure_valid:rules_seal=fold_exact_successor(rules_seal,configure_effective)
    if lot_valid:rules_seal=fold_exact_successor(rules_seal,lot)
    timing_paths=sorted((root/'backups').glob('close_publication_timing_*/proof.json'))
    timing=json.loads(timing_paths[-1].read_text()) if timing_paths else {}
    ui_paths=sorted((root/'backups').glob('successor_ui_status_20*/proof.json'))
    ui_status=json.loads(ui_paths[-1].read_text()) if ui_paths else {}
    ui_stage=json.loads((ui_paths[-1].parent/'staging-proof.json').read_text()) if ui_paths else {}
    ui_valid=ui_status_valid(root,ui_status,ui_stage,timing,(config_read,) if config_read_valid else ()) if ui_paths else False
    if ui_paths and not ui_valid:raise ValueError('ui_status_source_or_boundary_not_proven')
    hot_paths=sorted((root/'backups').glob('closed_hot_first_20*/proof.json'))
    hot=json.loads(hot_paths[-1].read_text()) if hot_paths else {}
    cadence_paths=sorted((root/'backups').glob('closed_cadence_recovery_20*/proof.json'))
    cadence=json.loads(cadence_paths[-1].read_text()) if cadence_paths else {}
    cadence_stage=json.loads((cadence_paths[-1].parent/'staging-proof.json').read_text()) if cadence_paths else {}
    cadence_io_paths=sorted((root/'backups').glob('closed_cadence_io_20*/proof.json'))
    cadence_io=json.loads(cadence_io_paths[-1].read_text()) if cadence_io_paths else {}
    cadence_io_stage=json.loads((cadence_io_paths[-1].parent/'staging-proof.json').read_text()) if cadence_io_paths else {}
    parallel_close_paths=sorted((root/'backups').glob('closed_parallel_reads_20*/proof.json'))
    parallel_close=json.loads(parallel_close_paths[-1].read_text()) if parallel_close_paths else {}
    parallel_close_stage=json.loads((parallel_close_paths[-1].parent/'staging-proof.json').read_text()) if parallel_close_paths else {}
    isolation_paths=sorted((root/'backups').glob('closed_telemetry_isolation_20*/proof.json'))
    isolation=json.loads(isolation_paths[-1].read_text()) if isolation_paths else {}
    isolation_stage=json.loads((isolation_paths[-1].parent/'staging-proof.json').read_text()) if isolation_paths else {}
    wake_paths=sorted((root/'backups').glob('closed_sync_wake_20*/proof.json'))
    wake=json.loads(wake_paths[-1].read_text()) if wake_paths else {}
    wake_stage=json.loads((wake_paths[-1].parent/'staging-proof.json').read_text()) if wake_paths else {}
    wake_valid=closed_sync_wake_valid(root,wake,wake_stage,isolation) if wake_paths else False
    if wake_paths and not wake_valid:raise ValueError('closed_sync_wake_not_proven')
    isolation_valid=telemetry_isolation_valid(root,isolation,isolation_stage,hot,cadence_io,
        (wake,) if wake_valid else ()) if isolation_paths else False
    if isolation_paths and not isolation_valid:raise ValueError('closed_telemetry_isolation_not_proven')
    if wake_valid:isolation=fold_exact_successor(isolation,wake)
    zero_pnl_paths=sorted((root/'backups').glob('closed_zero_pnl_fills_20*/proof.json'))
    zero_pnl=json.loads(zero_pnl_paths[-1].read_text()) if zero_pnl_paths else {}
    zero_pnl_stage=json.loads((zero_pnl_paths[-1].parent/'staging-proof.json').read_text()) if zero_pnl_paths else {}
    direct_paths=sorted((root/'backups').glob('closed_direct_exit_20*/proof.json'))
    direct=json.loads(direct_paths[-1].read_text()) if direct_paths else {}
    direct_stage=json.loads((direct_paths[-1].parent/'staging-proof.json').read_text()) if direct_paths else {}
    db_noop_paths=sorted((root/'backups').glob('materializer_noop_20*/proof.json'))
    db_noop=json.loads(db_noop_paths[-1].read_text()) if db_noop_paths else {}
    session_paths=sorted((root/'backups').glob('closed_session_20*/proof.json'))
    session=json.loads(session_paths[-1].read_text()) if session_paths else {}
    session_stage=json.loads((session_paths[-1].parent/'staging-proof.json').read_text()) if session_paths else {}
    session_valid=closed_session_valid(root,session,session_stage,direct,db_noop) if session_paths else False
    if session_paths and not session_valid:raise ValueError('closed_session_not_proven')
    progress_paths=sorted((root/'backups').glob('closed_progress_20*/proof.json'))
    progress=json.loads(progress_paths[-1].read_text()) if progress_paths else {}
    progress_stage=json.loads((progress_paths[-1].parent/'staging-proof.json').read_text()) if progress_paths else {}
    progress_valid=closed_progress_valid(root,progress,progress_stage,direct) if progress_paths else False
    if progress_paths and not progress_valid:raise ValueError('closed_progress_not_proven')
    direct_valid=closed_direct_exit_valid(root,direct,direct_stage,zero_pnl,
        tuple(p for p,valid in ((progress,progress_valid),(session,session_valid)) if valid)) if direct_paths else False
    if direct_paths and not direct_valid:raise ValueError('closed_direct_exit_not_proven')
    if progress_valid:direct=fold_exact_successor(direct,progress)
    if session_valid:direct=fold_exact_successor(direct,session)
    zero_pnl_valid=closed_zero_pnl_valid(root,zero_pnl,zero_pnl_stage,parallel_close,
        (direct,) if direct_valid else ()) if zero_pnl_paths else False
    if zero_pnl_paths and not zero_pnl_valid:raise ValueError('closed_zero_pnl_fills_not_proven')
    if direct_valid:zero_pnl=fold_exact_successor(zero_pnl,direct)
    parallel_close_valid=closed_parallel_valid(root,parallel_close,parallel_close_stage,cadence_io,
        (zero_pnl,) if zero_pnl_valid else ()) if parallel_close_paths else False
    if parallel_close_paths and not parallel_close_valid:raise ValueError('closed_parallel_reads_source_not_proven')
    if zero_pnl_valid:parallel_close=fold_exact_successor(parallel_close,zero_pnl)
    io_valid=cadence_io_valid(root,cadence_io,cadence_io_stage,cadence,cadence_stage,hot,
        tuple(p for p,valid in ((parallel_close,parallel_close_valid),(isolation,isolation_valid)) if valid)) if cadence_io_paths else False
    if cadence_io_paths and not io_valid:raise ValueError('cadence_io_isolation_source_not_proven')
    if parallel_close_valid:cadence_io=fold_exact_successor(cadence_io,parallel_close)
    if isolation_valid:cadence_io=fold_exact_successor(cadence_io,isolation)
    cadence_valid=cadence_recovery_valid(root,cadence,cadence_stage,hot,(cadence_io,) if io_valid else ()) if cadence_paths else False
    if cadence_paths and not cadence_valid:raise ValueError('cadence_recovery_source_not_proven')
    if io_valid:cadence=fold_exact_successor(cadence,cadence_io)
    hot_valid=current_seal_valid(root,hot,29,tuple(p for p,valid in ((cadence,cadence_valid),(isolation,isolation_valid)) if valid))
    if hot_paths and not hot_valid:
        raise ValueError('closed_hot_first_installed_source_not_tested')
    if cadence_valid:hot=fold_exact_successor(hot,cadence)
    if isolation_valid:hot=fold_exact_successor(hot,isolation)
    db_noop_valid=current_seal_valid(root,db_noop,32,(session,) if session_valid else ())
    if db_noop_paths and not db_noop_valid:
        raise ValueError('materializer_noop_installed_source_not_tested')
    timing_changes=[]
    epoch_paths=sorted((root/'backups').glob('lifecycle_read_epoch_*/proof.json'))
    epoch=json.loads(epoch_paths[-1].read_text()) if epoch_paths else {}
    prep_paths=sorted((root/'backups').glob('profit_lock_read_preparation_*/proof.json'))
    prep=json.loads(prep_paths[-1].read_text()) if prep_paths else {}
    snapshot_paths=sorted((root/'backups').glob('management_snapshot_20*/proof.json'))
    snapshot=json.loads(snapshot_paths[-1].read_text()) if snapshot_paths else {}
    snapshot_stage=json.loads((snapshot_paths[-1].parent/'staging-proof.json').read_text()) if snapshot_paths else {}
    flat_paths=sorted((root/'backups').glob('management_flat_evidence_20*/proof.json'))
    flat=json.loads(flat_paths[-1].read_text()) if flat_paths else None
    flat_stage=json.loads((flat_paths[-1].parent/'staging-proof.json').read_text()) if flat_paths else None
    stop_paths=sorted((root/'backups').glob('successor_stop_moves_20*/proof.json'))
    stop=json.loads(stop_paths[-1].read_text()) if stop_paths else {}
    stop_stage=json.loads((stop_paths[-1].parent/'staging-proof.json').read_text()) if stop_paths else {}
    stop_enabled=json.loads((stop_paths[-1].parent/'enabled.json').read_text()) if stop_paths else {}
    rejection_paths=sorted((root/'backups').glob('successor_stop_rejection_20*/proof.json'))
    rejection=json.loads(rejection_paths[-1].read_text()) if rejection_paths else {}
    rejection_stage=json.loads((rejection_paths[-1].parent/'staging-proof.json').read_text()) if rejection_paths else {}
    rejection_enabled=json.loads((rejection_paths[-1].parent/'enabled.json').read_text()) if rejection_paths else {}
    rejection_valid=stop_rejection_valid(root,rejection,rejection_stage,rejection_enabled,stop) if rejection_paths else False
    if rejection_paths and not rejection_valid:raise ValueError('stop_rejection_source_or_refresh_not_proven')
    step_paths=sorted((root/'backups').glob('successor_management_steps_20*/proof.json'))
    steps=json.loads(step_paths[-1].read_text()) if step_paths else {}
    steps_stage=json.loads((step_paths[-1].parent/'staging-proof.json').read_text()) if step_paths else {}
    steps_valid=management_steps_valid(root,steps,steps_stage) if step_paths else False
    if step_paths and not steps_valid:raise ValueError('management_steps_source_not_tested')
    if step_paths and not stop_paths:raise ValueError('management_steps_missing_stop_journal_predecessor')
    stop_valid=stop_moves_valid(root,stop,stop_stage,stop_enabled,
        tuple(p for p,valid in ((steps,steps_valid),(rules_seal,rules_valid),(rejection,rejection_valid),(zero,zero_valid)) if valid)) if stop_paths else False
    if stop_paths and not stop_valid:raise ValueError('stop_move_source_or_refresh_not_proven')
    if steps_valid:stop=fold_exact_successor(stop,steps)
    if rejection_valid:stop=fold_exact_successor(stop,rejection)
    if zero_valid:stop=fold_exact_successor(stop,zero)
    if rules_valid:
        gateway='execution_layer_v4/successor_demo_gateway_v2.py'
        if not stop_valid or rules_seal['original_hashes'][gateway]!=stop_stage['hashes'].get(gateway):
            raise ValueError('shared_rules_gateway_predecessor_not_proven')
        stop=fold_exact_successor(stop,rules_seal)
    if flat_paths and not snapshot_paths:raise ValueError('management_flat_missing_snapshot_predecessor')
    if snapshot_paths:
        effective=management_snapshot_parent(root,prep,snapshot,snapshot_stage,flat,flat_stage,stop if stop_valid else None)
        if effective is None:raise ValueError('management_snapshot_source_not_tested')
        prep=effective
    prep_valid=current_seal_valid(root,prep,45) and prep.get('staging_tests')==176
    noop_paths=sorted((root/'backups').glob('epoch_noop_refresh_*/proof.json'))
    noop=json.loads(noop_paths[-1].read_text()) if noop_paths else {}
    noop_valid=current_seal_valid(root,noop,49)
    shared_paths=sorted((root/'backups').glob('shared_initial_account_*/install.json'))
    shared=json.loads(shared_paths[-1].read_text()) if shared_paths else {}
    shared_stage=json.loads((shared_paths[-1].parent/'staging-proof.json').read_text()) if shared_paths else {}
    shared_original=shared_preimage(root,shared,shared_stage)
    shared_seal=dict(passed=shared.get('passed'),tests=shared.get('installed_tests'),skips=shared.get('skips'),
        installed_hashes=shared.get('hashes',{}),original_hashes=shared_original or {})
    reads_paths=sorted((root/'backups').glob('successor_read_isolation_20*/install.json'))
    reads=json.loads(reads_paths[-1].read_text()) if reads_paths else {}
    reads_stage=json.loads((reads_paths[-1].parent/'staging-proof.json').read_text()) if reads_paths else {}
    reads_enabled=json.loads((reads_paths[-1].parent/'enabled.json').read_text()) if reads_paths else {}
    reads_original=shared_preimage(root,reads,reads_stage) if reads_paths else None
    reads_seal=dict(passed=reads.get('passed'),tests=reads.get('installed_tests'),skips=reads.get('skips'),
        installed_hashes=reads.get('hashes',{}),original_hashes=reads_stage.get('baseline',{}))
    reads_valid=(reads_original is not None and current_seal_valid(root,reads_seal,26,(rules_seal,) if rules_valid else ())
        and reads_enabled.get('policy_restored_exact') is True
        and reads.get('protected_refresh') is True
        and all(hashlib.sha256((root/rel).read_bytes()).hexdigest()==h
                for rel,h in reads.get('boundary_hashes',{}).items()))
    if reads_paths and not reads_valid:raise ValueError('candidate_read_isolation_not_proven')
    if rules_valid:reads_seal=fold_exact_successor(reads_seal,rules_seal)
    shared_valid=(shared_original is not None
        and current_seal_valid(root,shared_seal,shared['installed_tests'],(reads_seal,) if reads_valid else ())
        and all(hashlib.sha256((root/rel).read_bytes()).hexdigest()==h
                for rel,h in shared.get('boundary_hashes',{}).items()))
    if reads_valid:shared_seal=fold_exact_successor(shared_seal,reads_seal)
    epoch_valid=current_seal_valid(root,epoch,18,
        tuple(p for p,valid in ((prep,prep_valid),(noop,noop_valid)) if valid))
    epoch_changes=[]
    prep_changes=[]
    shared_changes=[]
    for relative,expected in seal['hashes'].items():
        if hashlib.sha256((root/relative).read_bytes()).hexdigest()!=expected:
            current=hashlib.sha256((root/relative).read_bytes()).hexdigest()
            timing_valid=(timing.get('passed') is True and timing.get('tests')==18
                    and timing.get('skips')==0
                    and timing.get('original_hashes',{}).get(relative)==expected
                    and (timing.get('installed_hashes',{}).get(relative)==current
                        or any(replacement.get('original_hashes',{}).get(relative)==timing.get('installed_hashes',{}).get(relative)
                            and replacement.get('installed_hashes',{}).get(relative)==current
                            for replacement,valid in ((hot,hot_valid),(db_noop,db_noop_valid),(ui_status,ui_valid)) if valid)))
            if timing_valid:timing_changes.append(relative)
            elif (prep_valid and prep.get('original_hashes',{}).get(relative)==expected
                    and prep.get('installed_hashes',{}).get(relative)==current):
                prep_changes.append(relative)
            elif (shared_valid and shared_seal['original_hashes'].get(relative)==expected
                    and shared_seal['installed_hashes'].get(relative)==current):
                shared_changes.append(relative)
            elif (epoch_valid and epoch.get('original_hashes',{}).get(relative)==expected
                    and epoch.get('installed_hashes',{}).get(relative)==current):
                epoch_changes.append(relative)
            elif (stop_valid and stop.get('original_hashes',{}).get(relative)==expected
                    and stop['installed_hashes'].get(relative)==current):
                pass  # Exact current 216-test generation, not a drift whitelist.
            elif (batch_valid and batch_seal['original_hashes'].get(relative)==expected
                    and batch_seal['installed_hashes'].get(relative)==current):
                pass  # Tested original dispatcher to bounded batch transition.
            elif (lot_valid and lot['original_hashes'].get(relative)==expected
                    and lot['installed_hashes'].get(relative)==current):
                pass  # Exact tested decrease-only MARKET protection quantity contract.
            elif (ui_valid and ui_status['original_hashes'].get(relative)==expected
                    and ui_status['installed_hashes'].get(relative)==current):
                pass  # Exact tested UI-only diagnostics child, no financial authority change.
            elif (source_valid and source['original_hashes'].get(relative)==expected
                    and source['installed_hashes'].get(relative)==current):
                pass  # Exact source-only socket partition; no financial rule change.
            elif (checkpoint_valid and checkpoint['original_hashes'].get(relative)==expected
                    and checkpoint['installed_hashes'].get(relative)==current):
                pass  # Exact bounded history-cache child; no cached entry replay.
            else:
                raise ValueError('installed_tested_code_drift:'+relative)
    policy=json.loads((root/'execution_layer_v4/config/successor_demo_activation_v2.json').read_text())
    if policy!=json.loads((backup/'activation.json').read_text()):raise ValueError('original_policy_not_restored')
    runtime=json.loads((root/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
    account=account_evidence(root)
    with urlopen('http://192.168.100.197:8094/api/snapshot',timeout=8) as response:
        ui=json.loads(response.read(4194305))
    reservations=SuccessorReservations(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').active()
    evidence=[]
    for row in reservations:
        matching=[p for p in ui['positions'] if p['symbol']==row['symbol']]
        legs=next((r['orders'] for r in account['protection_orders'] if r['symbol']==row['symbol']),[])
        original=row.get('verified_protection',[])
        registry={r['algoId']:r for r in original+row.get('protection_history',[])}
        expected_targets={r['algoId'] for r in original if r.get('orderType',r.get('type')) in ('TAKE_PROFIT_MARKET','TAKE_PROFIT')}
        owned=[r for r in legs if r.get('algoStatus')=='NEW' and r.get('reduceOnly') is True
            and r.get('algoId') in registry and r.get('clientAlgoId')==registry[r['algoId']].get('clientAlgoId')]
        seen={r['algoId'] for r in owned}
        owned_stops=[r for r in owned if r.get('orderType',r.get('type'))=='STOP_MARKET']
        if not expected_targets or not expected_targets<=seen or not owned_stops or not matching or matching[0]['state']!='PROTECTED_OPEN':
            raise ValueError('natural_owned_exchange_ui_protection_not_proven')
        evidence.append(dict(candidate_id=row['candidate_id'],symbol=row['symbol'],entry=row['entry_order'],
            protection=legs,ui=matching[0],execution_incident=row.get('execution_incident'),
            last_stop_move=row.get('last_stop_move'),pending_stop_move=row.get('pending_stop_move')))
    result=dict(at_utc=datetime.now(timezone.utc).isoformat(),host='192.168.100.197',
        backup=str(backup),tests=seal['tests'],skips=0,tested_hashes_match=True,
        original_activation_restored=True,state=runtime['state'],public_scope=runtime['symbol_count'],
        additional_timing_tests=18 if timing_changes else 0,
        additional_ui_status_tests=160 if ui_valid else 0,
        additional_initial_config_read_tests=117 if config_read_valid else 0,
        additional_closed_hot_first_tests=29 if hot_valid else 0,
        additional_closed_telemetry_isolation_tests=44 if isolation_valid else 0,
        additional_closed_sync_wake_tests=52 if wake_valid else 0,
        additional_closed_zero_pnl_fills_tests=75 if zero_pnl_valid else 0,
        additional_closed_direct_exit_tests=81 if direct_valid else 0,
        additional_closed_progress_tests=89 if progress_valid else 0,
        additional_closed_session_tests=93 if session_valid else 0,
        additional_early_entry_preflight_tests=101 if early_valid else 0,
        additional_configure_exact_tests=74 if configure_valid else 0,
        additional_session_idle_tests=88 if idle_valid else 0,
        additional_demo_dns_tests=133 if dns_valid else 0,
        additional_configure_zero_tests=95 if zero_valid else 0,
        additional_cadence_recovery_tests=40 if cadence_valid else 0,
        additional_cadence_io_tests=43 if io_valid else 0,
        additional_closed_parallel_tests=59 if parallel_close_valid else 0,
        additional_entry_preflight_tests=63 if preflight_valid else 0,
        closed_hot_first_verified_files=list(hot.get('installed_hashes',{})) if hot_valid else [],
        additional_materializer_noop_tests=32 if db_noop_valid else 0,
        materializer_noop_verified_files=list(db_noop.get('installed_hashes',{})) if db_noop_valid else [],
        timing_retested_files=timing_changes,
        additional_read_epoch_tests=18 if epoch_valid else 0,
        read_epoch_retested_files=epoch_changes,
        read_epoch_verified_files=list(epoch.get('installed_hashes',{})) if epoch_valid else [],
        additional_epoch_noop_tests=49 if noop_valid else 0,
        epoch_noop_verified_files=list(noop.get('installed_hashes',{})) if noop_valid else [],
        additional_profit_preparation_tests=45 if prep_changes else 0,
        additional_management_snapshot_tests=58 if snapshot_paths else 0,
        additional_management_flat_tests=67 if flat_paths else 0,
        additional_stop_move_tests=81 if stop_valid else 0,
        stop_move_staging_tests=216 if stop_valid else 0,
        additional_stop_rejection_tests=102 if rejection_valid else 0,
        stop_rejection_staging_tests=243 if rejection_valid else 0,
        stop_rejection_verified_files=list(rejection.get('installed_hashes',{})) if rejection_valid else [],
        stop_move_verified_files=list(stop.get('installed_hashes',{})) if stop_valid else [],
        additional_bounded_stop_step_tests=95 if steps_valid else 0,
        bounded_stop_step_staging_tests=230 if steps_valid else 0,
        bounded_stop_step_verified_files=list(steps.get('installed_hashes',{})) if steps_valid else [],
        management_flat_staging_tests=flat.get('staging_tests') if flat else None,
        management_flat_verified_files=list(flat.get('installed_hashes',{})) if flat else [],
        management_snapshot_staging_tests=snapshot.get('staging_tests'),
        management_snapshot_verified_files=list(snapshot.get('installed_hashes',{})),
        profit_preparation_staging_tests=176 if prep_changes else 0,
        profit_preparation_retested_files=prep_changes,
        additional_shared_account_tests=shared['installed_tests'] if shared_changes else 0,
        additional_candidate_read_isolation_tests=26 if reads_valid else 0,
        additional_shared_rules_tests=34 if rules_valid else 0,
        additional_parallel_batch_tests=53 if batch_valid else 0,
        parallel_batch_staging_tests=263 if batch_valid else 0,
        shared_rules_staging_tests=244 if rules_valid else 0,
        candidate_read_isolation_staging_tests=236 if reads_valid else 0,
        shared_account_staging_tests=shared['staging_tests'] if shared_changes else 0,
        initial_read_failure_isolation_verified=bool(shared_valid and shared.get('initial_read_failure_isolation')),
        shared_account_retested_files=shared_changes,
        demo_quotes=runtime['demo_quotes'],account=account,natural_owned_positions=evidence,
        additional_public_source_tests=21 if source_valid else 0,
        public_source_staging_tests=363 if source_valid else 0,
        additional_history_checkpoint_tests=54 if checkpoint_valid else 0,
        additional_volume_retention_tests=81 if volume_valid else 0,
        volume_retention_staging_tests=125 if volume_valid else 0,
        history_checkpoint_staging_tests=381 if checkpoint_valid else 0,
        natural_tp_policy_changed=False,overall_goal_complete=False,
        remaining=['actual triggered LIMIT/partial-fill/stop-race/restart acceptance',
            'canonical closed DB/UI and partial-exit aggregation proof',
            'quote/API read recovery and longer freshness evidence'])
    path=root/'research_lab/reports'/('successor_exit_integration_proof_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    atomic(path,result)
    print(json.dumps(dict(report=str(path),tests=seal['tests'],state=runtime['state'],
        public_scope=runtime['symbol_count'],owned_positions=len(evidence),
        connections=runtime['demo_quotes']['connected_connection_count'],reconnects=runtime['demo_quotes']['reconnects'])))


if __name__=='__main__':main()
