"""Exact staged batch Demo acceptance; preserve existing protected inventory.

Explicit operator-authorized engineering trades only, not strategy evidence.
Never installs staged sources. Pauses natural entries and restores the EXACT
policy only after owned cleanup and authenticated protected-boundary proof.
An uncertain exit leaves entries paused and the durable owner for recovery.
"""
import argparse
from datetime import datetime,timezone
from decimal import Decimal,ROUND_DOWN,ROUND_UP
import hashlib
import importlib
import json
from pathlib import Path
from types import SimpleNamespace,ModuleType
import sys
import time
import subprocess
import os
import shutil
from unittest.mock import patch

ROOT=Path('/srv/ai-server/trading')
FILES=('execution_layer_v4/src/successor_batch_v2.py',
       'execution_layer_v4/src/successor_dispatch_v2.py',
       'execution_layer_v4/successor_demo_consumer_v2.py',
       'execution_layer_v4/tests/test_successor_batch_v2.py',
       'execution_layer_v4/tests/test_successor_consumer_parallel_v2.py')
BASELINE=set(FILES[1:3])
SYMBOLS=('ETHUSDT','SOLUSDT')
TEN_SYMBOLS=('ETHUSDT','SOLUSDT','XRPUSDT','BNBUSDT','DOGEUSDT','LINKUSDT','AVAXUSDT','DOTUSDT','TRXUSDT','BCHUSDT')
UNICODE_IDENTITY_SYMBOL='币安人生USDT'


def validate_unicode_identity(root, backup):
    if (backup.resolve().parent!=(root/'backups').resolve()
            or not backup.name.startswith('unicode_protection_identity_install_')):
        raise ValueError('exact_unicode_identity_backup_required')
    proof=json.loads((backup/'proof.json').read_text())
    staged=json.loads((backup/'staging-proof.json').read_text())
    enabled=json.loads((backup/'enabled.json').read_text())
    expected={'execution_layer_v4/protect_position_once.py',
        'execution_layer_v4/profit_lock_mirror_once.py','execution_layer_v4/sync_closed_trades_once.py',
        'execution_layer_v4/src/protection_client_ids.py',
        'execution_layer_v4/tests/test_unicode_protection_client_ids.py'}
    hashes=proof.get('installed_hashes',{})
    if (proof.get('passed') is not True or proof.get('tests')!=161 or proof.get('skips')!=0
            or staged.get('result')!=dict(tests=161,skips=0,passed=True)
            or staged.get('hashes')!=hashes or set(hashes)!=expected
            or enabled.get('original_policy_restored_exact') is not True
            or any(sha(root/name)!=value for name,value in hashes.items())):
        raise ValueError('exact_enabled_unicode_identity_sources_required')
    return hashes


def pre_pause_failure(proof, exc, policy_unchanged):
    """Terminal report only; no restoration or write authority."""
    result=dict(proof,status='PREPAUSE_REJECTED_NO_ORDERS',
        error_type=type(exc).__name__,policy_changed_by_test=False,
        original_policy_unchanged=policy_unchanged,plans=[],attempts=[],cleanup=[])
    codes={'controlled_batch_capacity_unavailable','test_symbol_already_owned',
           'test_symbol_orders_must_be_empty','authenticated_demo_account_unavailable',
           'activation_changed_before_pause'}
    result['error_code']=str(exc) if str(exc) in codes else 'PREPAUSE_VALIDATION_FAILED'
    if getattr(exc,'read_diagnostic',None) is not None:
        result['failed_read_diagnostic']=exc.read_diagnostic
    return result


def protection_lot_probe_symbols(*,capacity10,restart,requested,installed,receipt):
    if (capacity10 or restart or requested is not None or not installed
            or receipt.get('tests')!=111 or receipt.get('passed') is not True
            or receipt.get('entry_and_market_lot_intersection') is not True):
        raise ValueError('exact_paused_lot_probe_only')
    return ('SKRUSDT','ETHUSDT')


def controlled_symbols(capacity10, installed, requested=None, *, loaded8=False, loaded_capacity=False):
    if loaded_capacity:
        if capacity10 or loaded8 or not installed or requested is None:
            raise ValueError('exact_loaded_capacity_symbols_required')
        values=tuple(requested.split(','))
        if not 1<=len(values)<=9 or len(set(values))!=len(values) or not set(values)<=set(TEN_SYMBOLS):
            raise ValueError('bounded_loaded_capacity_symbols_required')
        return values
    if loaded8 and (capacity10 or not installed):raise ValueError('isolated_loaded8_installed_profile_required')
    if capacity10 and not installed:raise ValueError('ten_capacity_requires_installed_source')
    if requested is not None:
        values=tuple(requested.split(','))
        count=8 if loaded8 else 10
        if (not (capacity10 or loaded8) or not installed or len(values)!=count or len(set(values))!=count
                or not all(4<len(s)<=30 and s.isascii() and s.isalnum() and s.endswith('USDT')
                    and s==s.upper() for s in values) or loaded8 and not set(values)<=set(TEN_SYMBOLS)):
            raise ValueError('exact_ten_distinct_demo_symbols_required')
        return values
    return TEN_SYMBOLS[:6]+TEN_SYMBOLS[7:9] if loaded8 else TEN_SYMBOLS if capacity10 else SYMBOLS


def warm_ticks(client, symbols):
    """Synthetic geometry warmup only; binding still reads fresh cohort rules."""
    from execution_layer_v4.successor_demo_gateway_v2 import data
    response=data(client.demo_get('/fapi/v1/exchangeInfo',signed=False))
    result={}
    for symbol in symbols:
        rules=next((r for r in response['symbols'] if r.get('symbol')==symbol),None)
        if not rules or rules.get('status')!='TRADING':raise ValueError('controlled_symbol_rules_unavailable')
        value=next((r['tickSize'] for r in rules['filters'] if r.get('filterType')=='PRICE_FILTER'),None)
        tick=Decimal(value)
        if not tick.is_finite() or tick<=0:raise ValueError('controlled_tick_invalid')
        result[symbol]=str(tick)
    return result


def final_account_after_cleanup(root, read):
    """Only a cold final proof may re-read a transient failed account GET.

    Each invocation retains the existing bounded signed-read policy. No write,
    stale fallback, source recovery, entry deadline change or exception masking.
    Caller must already have verified owned cleanup before invoking this helper.
    """
    from tools.verify_successor_full_universe import DemoAccountReadUnavailable
    try:
        return read(root), []
    except DemoAccountReadUnavailable as exc:
        diagnostic=exc.read_diagnostic
        if not (diagnostic.get('error_code') in ('ReadTimeout','ConnectTimeout','ConnectionError')
                or diagnostic.get('http_status') in (502,503,504)):
            raise
        # An independent fresh authenticated account read, never use a failed
        # or partial response. A second failure propagates and keeps pause.
        account=read(root)
        return account, [dict(diagnostic, recovery='NEW_AUTHENTICATED_FINAL_READ')]


def scheduled_engineering_close(now_ms):
    """Choose a real 5m close with at least 30s pre-check headroom."""
    return ((now_ms+30000)//300000+1)*300000


def flat_capacity_boundary(gateway, active):
    """Fresh global flat proof with bounded GET-only retry, never order writes.

    Ten-capacity tests have no pre-existing inventory. Three global reads replace
    twenty serial symbol reads, without weakening the empty-account requirement.
    """
    from execution_layer_v4.successor_demo_gateway_v2 import data, milliseconds
    values,_=gateway.parallel(dict(account=gateway.client.account,
        orders=gateway.client.open_orders,algos=gateway.client.open_algo_orders),
        deadline_ms=milliseconds()+7400)
    decoded={}
    for key in ('account','orders','algos'):
        try:decoded[key]=data(values[key])
        except ValueError as exc:
            raise ValueError('capacity_boundary_'+key+':'+str(exc)[:96]) from None
    account,orders,algos=(decoded[k] for k in ('account','orders','algos'))
    if isinstance(algos,dict):
        if 'orders' not in algos:raise ValueError('global_algo_schema_required')
        algos=algos['orders']
    if not isinstance(account,dict) or not isinstance(account.get('positions'),list):
        raise ValueError('fresh_account_positions_required')
    if any(Decimal(str(row['positionAmt']))!=0 for row in account['positions']):
        raise ValueError('ten_capacity_requires_empty_initial_account')
    if (not isinstance(orders,list) or not isinstance(algos,list)
            or orders or algos or active):
        raise ValueError('global_orders_and_owners_must_be_empty')
    return []


def batch_passed(plans, attempts, cleanup, active, boundary, capacity10, *, unicode_identity=False, single_limit=False, nonfill=False, loaded8=False, loaded_expected=None):
    if loaded_expected is not None and (type(loaded_expected) is not int or not 1<=loaded_expected<=9
            or capacity10 or loaded8 or unicode_identity or single_limit or nonfill):return False
    one_count=sum((unicode_identity,single_limit,nonfill))
    if one_count>1 or (one_count and (capacity10 or loaded8)) or capacity10 and loaded8:return False
    expected=loaded_expected if loaded_expected is not None else 1 if one_count else (10 if capacity10 else 8 if loaded8 else 2)
    keys={p['candidate_id'] for p in plans}
    return (len(plans)==len(keys)==len(attempts)==len(cleanup)==expected
        and {a['candidate_id'] for a in attempts}==keys
        and {c['candidate_id'] for c in cleanup}==keys
        and all(a['status']=='PROTECTED_OPEN' for a in attempts)
        and all(c['result']['status']=='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED' for c in cleanup)
        and not any(r['candidate_id'] in keys for r in active)
        and (not (capacity10 or loaded8 or one_count or loaded_expected is not None) or all(a['finished_at_ms']<=boundary-1+15000 for a in attempts)))


def preplan_abort_safe_to_recheck(proof, plans, attempts, cleanup):
    """A failed GET before any plan only permits a NEW protected-boundary read.

    This is not restoration authority: source, fresh account/owned protection,
    unchanged paused policy and test cleanup are still checked below.
    """
    return (proof.get('test_kind') == 'SYNTHETIC_DEMO_ENGINEERING_ONLY'
        and proof.get('status') == 'BATCH_FAILED_ENTRIES_PAUSED'
        and proof.get('failure_phase') == 'PRE_BOUNDARY_FRESH_ACCOUNT'
        and proof.get('error_code') == 'authenticated_demo_account_unavailable'
        and proof.get('capacity_target') == 2
        and proof.get('symbols') == list(SYMBOLS)
        and bool(proof.get('before_boundary'))
        and not any((plans, attempts, cleanup,
                     proof.get('plans'), proof.get('attempts'), proof.get('cleanup'))))


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_stage(root,backup):
    if backup.resolve().parent!=(root/'backups').resolve():
        raise ValueError('exact_staging_backup_required')
    proof=json.loads((backup/'proof.json').read_text())
    if (proof.get('passed') is not True or proof.get('tests')!=263 or proof.get('skips')!=0
            or proof.get('exchange_writes')!=0 or proof.get('canonical_code_changed') is not False
            or set(proof.get('hashes',{}))!=set(FILES) or set(proof.get('baseline',{}))!=BASELINE):
        raise ValueError('exact263_staged_contract_required')
    for rel,expected in proof['baseline'].items():
        if sha(root/rel)!=expected:raise ValueError('canonical_preimage_drift')
    for rel,expected in proof['hashes'].items():
        if sha(backup/'staged-sources'/Path(rel).name)!=expected:
            raise ValueError('archived_staged_source_drift')
    return proof


def load_staged(root,backup):
    proof=validate_stage(root,backup)
    for rel in FILES[:3]:
        name=rel[:-3].replace('/','.');parent,attr=name.rsplit('.',1)
        owner=importlib.import_module(parent)
        module=ModuleType(name);module.__package__=parent;module.__file__=str(root/rel)
        sys.modules[name]=module;setattr(owner,attr,module)
        exec(compile((backup/'staged-sources'/Path(rel).name).read_bytes(),str(root/rel),'exec'),module.__dict__)
    return importlib.import_module('execution_layer_v4.successor_demo_consumer_v2'),proof


def validate_dns_installed(root,backup,child,successors=()):
    from tools.collect_successor_exit_integration_proof import demo_dns_valid
    stage=json.loads((backup/'staging-proof.json').read_text())
    enabled=json.loads((backup/'enabled.json').read_text())
    parent=Path(child.get('predecessor_backup') or '.')
    entry_parent=root/'backups'/str(stage.get('suite_parent_backup') or '')
    if (parent.resolve().parent!=(root/'backups').resolve()
            or entry_parent.resolve().parent!=(root/'backups').resolve()):
        raise ValueError('exact_dns_transport_and_entry_parents_required')
    prior=json.loads((parent/'proof.json').read_text())
    if not demo_dns_valid(root,child,stage,enabled,prior):
        raise ValueError('exact_enabled133_dns_contract_required')
    entry=json.loads((entry_parent/'proof.json').read_text())
    if entry.get('initial_config_get_failure_isolated') is not True:
        raise ValueError('exact_dns_entry117_parent_required')
    original=validate_installed(root,entry_parent,(child,)+tuple(successors))
    return dict(stage,hashes={**original['hashes'],**child['installed_hashes']})


def validate_installed(root,backup,successors=()):
    if backup.resolve().parent!=(root/'backups').resolve():raise ValueError('exact_installed_backup_required')
    if (backup/'proof.json').exists():
        child=json.loads((backup/'proof.json').read_text())
        if child.get('definitive_entry_rejection') is True:
            from tools.successor_entry_rejection_seal import validate_rejection_installed
            return validate_rejection_installed(root,backup,child,validate_installed,successors)
        if child.get('external_recovery_atomic') is True:
            from tools.successor_external_recovery_seal import validate_external_recovery_installed
            return validate_external_recovery_installed(root,backup,child,validate_installed,successors)
        if child.get('bounded_single_flight_dns') is True:
            return validate_dns_installed(root,backup,child,successors)
        if child.get('initial_config_get_failure_isolated') is True:
            from tools.collect_successor_exit_integration_proof import config_read_isolation_valid,fold_exact_successor
            stage=json.loads((backup/'staging-proof.json').read_text());parent=Path(child.get('predecessor_backup') or '.')
            if parent.resolve().parent!=(root/'backups').resolve():raise ValueError('exact_config_read_parent_required')
            prior=json.loads((parent/'proof.json').read_text())
            if not config_read_isolation_valid(root,child,stage,prior,successors):raise ValueError('exact117_config_read_contract_required')
            effective=child
            for successor in successors:effective=fold_exact_successor(effective,successor)
            original=validate_installed(root,parent,(effective,)+tuple(successors))
            return dict(stage,hashes={**original['hashes'],**child['installed_hashes']})
        if child.get('entry_and_market_lot_intersection') is True:
            from tools.collect_successor_exit_integration_proof import protection_lot_valid,fold_exact_successor
            stage=json.loads((backup/'staging-proof.json').read_text())
            parent=Path(child.get('predecessor_backup') or '.')
            if parent.resolve().parent!=(root/'backups').resolve():raise ValueError('exact_lot_early_parent_required')
            prior=json.loads((parent/'proof.json').read_text())
            if not protection_lot_valid(root,child,stage,prior,successors):raise ValueError('exact111_protection_lot_contract_required')
            effective=child
            for successor in successors:effective=fold_exact_successor(effective,successor)
            original=validate_installed(root,parent,(effective,)+tuple(successors))
            return dict(stage,hashes={**original['hashes'],**child['installed_hashes']})
        if child.get('early_entry_identity_get') is True:
            from tools.collect_successor_exit_integration_proof import early_preflight_valid,fold_exact_successor
            stage=json.loads((backup/'staging-proof.json').read_text())
            enabled=json.loads((backup/'enabled.json').read_text())
            parent=Path(child.get('predecessor_backup') or '.')
            if parent.resolve().parent!=(root/'backups').resolve():raise ValueError('exact_early_zero_parent_required')
            prior=json.loads((parent/'proof.json').read_text())
            if not early_preflight_valid(root,child,stage,enabled,prior,successors):raise ValueError('exact_enabled101_early_contract_required')
            effective=child
            for successor in successors:effective=fold_exact_successor(effective,successor)
            original=validate_installed(root,parent,(effective,)+tuple(successors))
            return dict(stage,hashes={**original['hashes'],**child['installed_hashes']})
        if child.get('unconfigured_demo_leverage_zero_requires_explicit_write') is True:
            from tools.collect_successor_exit_integration_proof import configure_zero_valid,fold_exact_successor
            stage=json.loads((backup/'staging-proof.json').read_text())
            enabled=json.loads((backup/'enabled.json').read_text())
            parent=Path(child.get('predecessor_backup') or '.')
            if parent.resolve().parent!=(root/'backups').resolve():raise ValueError('exact_zero_idle_parent_required')
            prior=json.loads((parent/'proof.json').read_text())
            if not configure_zero_valid(root,child,stage,enabled,prior,successors):raise ValueError('exact_enabled95_zero_contract_required')
            effective=child
            for successor in successors:effective=fold_exact_successor(effective,successor)
            original=validate_installed(root,parent,(effective,)+tuple(successors))
            return dict(stage,hashes={**original['hashes'],**child['installed_hashes']})
        if child.get('idle_connection_retired_before_request') is True:
            from tools.collect_successor_exit_integration_proof import session_idle_valid
            stage=json.loads((backup/'staging-proof.json').read_text())
            enabled=json.loads((backup/'enabled.json').read_text())
            parent=Path(child.get('predecessor_backup') or '.')
            if parent.resolve().parent!=(root/'backups').resolve():
                raise ValueError('exact_idle_configuration_parent_required')
            configured=json.loads((parent/'proof.json').read_text())
            if not session_idle_valid(root,child,stage,enabled,configured,successors):
                raise ValueError('exact_enabled88_idle_contract_required')
            original=validate_installed(root,parent,successors)
            return dict(stage,hashes={**original['hashes'],**child['installed_hashes']})
        if child.get('fresh_exact_config_read_required') is True:
            from tools.collect_successor_exit_integration_proof import configure_exact_valid,entry_preflight_valid,parallel_batch_valid,fold_exact_successor
            stage=json.loads((backup/'staging-proof.json').read_text())
            enabled=json.loads((backup/'enabled.json').read_text())
            gateway_parent=Path(child.get('predecessor_backup') or '.')
            if gateway_parent.resolve().parent!=(root/'backups').resolve():
                raise ValueError('exact_configuration_gateway_parent_required')
            rules=json.loads((gateway_parent/'install.json').read_text())
            preflights=sorted((root/'backups').glob('successor_entry_preflight_20*/proof.json'))
            if not preflights:raise ValueError('exact_configuration_preflight_required')
            preflight=json.loads(preflights[-1].read_text())
            preflight_stage=json.loads((preflights[-1].parent/'staging-proof.json').read_text())
            preflight_enabled=json.loads((preflights[-1].parent/'enabled.json').read_text())
            batch_parent=Path(preflight.get('predecessor_backup') or '.')
            if batch_parent.resolve().parent!=(root/'backups').resolve():
                raise ValueError('exact_configuration_batch_parent_required')
            installed=json.loads((batch_parent/'install.json').read_text())
            parent_stage=json.loads((batch_parent/'staging-proof.json').read_text())
            parent_enabled=json.loads((batch_parent/'enabled.json').read_text())
            effective=child
            for successor in successors:effective=fold_exact_successor(effective,successor)
            preflight_effective=preflight
            for successor in successors:preflight_effective=fold_exact_successor(preflight_effective,successor)
            if (Path(installed.get('predecessor_backup') or '.')!=gateway_parent
                    or not configure_exact_valid(root,child,stage,enabled,rules,successors)
                    or not entry_preflight_valid(root,preflight,preflight_stage,preflight_enabled,installed,successors)
                    or not parallel_batch_valid(root,installed,parent_stage,parent_enabled,(preflight_effective,effective)+tuple(successors))):
                raise ValueError('exact_enabled74_configuration_contract_required')
            return dict(stage,hashes={**installed['hashes'],**preflight['installed_hashes'],**child['installed_hashes']})
        if child.get('exact_identity_get_outside_admission') is True:
            from tools.collect_successor_exit_integration_proof import entry_preflight_valid,parallel_batch_valid
            stage=json.loads((backup/'staging-proof.json').read_text())
            enabled=json.loads((backup/'enabled.json').read_text())
            parent=Path(child.get('predecessor_backup') or '.')
            if parent.resolve().parent!=(root/'backups').resolve():
                raise ValueError('exact_preflight_parent_required')
            installed=json.loads((parent/'install.json').read_text())
            parent_stage=json.loads((parent/'staging-proof.json').read_text())
            parent_enabled=json.loads((parent/'enabled.json').read_text())
            if (not entry_preflight_valid(root,child,stage,enabled,installed)
                    or not parallel_batch_valid(root,installed,parent_stage,parent_enabled,(child,))):
                raise ValueError('exact_enabled63_preflight_contract_required')
            # Report every unchanged batch dependency as well as the child;
            # never make a narrower three-file claim for a six-file runtime.
            return dict(stage,hashes={**installed['hashes'],**child['installed_hashes']})
    installed=json.loads((backup/'install.json').read_text())
    stage=json.loads((backup/'staging-proof.json').read_text())
    enabled=json.loads((backup/'enabled.json').read_text())
    if (installed.get('passed') is not True or installed.get('installed_tests')!=53
            or installed.get('staging_tests')!=263 or installed.get('skips')!=0
            or installed.get('parallel_batch') is not True
            or stage.get('passed') is not True or stage.get('tests')!=263 or stage.get('skips')!=0
            or installed.get('hashes')!=stage.get('hashes') or set(stage.get('hashes',{}))!=set(FILES)
            or enabled.get('policy_restored_exact') is not True):
        raise ValueError('exact_enabled53_installed_contract_required')
    for rel,expected in installed['hashes'].items():
        if sha(root/rel)!=expected:raise ValueError('installed_source_drift')
    return stage


def recovery_child(root,report_path,output_path):
    """New OS process, existing ledger, authenticated GETs, NO exchange writes.

    Parent holds the existing V4 write lock until this process exits. Child
    never acquires a second lock or grants entry authority. If a protection
    cannot be reconstructed read-only, fail and leave cleanup to the parent.
    """
    from execution_layer_v4.successor_demo_consumer_v2 import atomic,write_lock
    from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway,milliseconds
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.src.successor_dispatch_v2 import DemoDispatcher
    if report_path.resolve().parent!=(root/'research_lab/reports').resolve():
        raise ValueError('exact_parent_report_required')
    if output_path.parent!=report_path.parent or output_path.exists():
        raise ValueError('new_recovery_report_required')
    proof=json.loads(report_path.read_text());keys={p['candidate_id'] for p in proof['plans']}
    if (proof.get('test_kind')!='SYNTHETIC_DEMO_ENGINEERING_ONLY'
            or proof.get('economic_validation') is not False or len(keys)!=2
            or any(p.get('synthetic_test') is not True or p['symbol'] not in SYMBOLS for p in proof['plans'])):
        raise ValueError('exact_synthetic_test_recovery_only')
    if proof.get('recovery_owner_pid')!=os.getppid() or proof.get('status')!='BATCH_DRAINED':
        raise ValueError('live_parent_recovery_delegation_required')
    validate_installed(root,Path(proof['stage_backup']))
    policy=json.loads((root/'execution_layer_v4/config/successor_demo_activation_v2.json').read_text())
    if policy.get('orders_enabled') is not False:raise ValueError('natural_entries_must_be_paused')
    with write_lock() as acquired:
        if acquired:raise ValueError('parent_shared_write_lock_required')
    gateway=DemoGateway(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    request=gateway.client._request;reads=[];writes=[]
    def read_only(method,base,path,*args,**kwargs):
        if method.upper()!='GET':
            writes.append(dict(method=method,path=path))
            raise RuntimeError('recovery_probe_exchange_write_forbidden')
        reads.append(dict(method=method,path=path))
        return request(method,base,path,*args,**kwargs)
    gateway.client._request=read_only
    ledger=SuccessorReservations(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')
    dispatcher=DemoDispatcher(ledger,gateway,root/'execution_layer_v4/runtime/order_intents.jsonl',milliseconds)
    rows=[r for r in ledger.active() if r['candidate_id'] in keys]
    if len(rows)!=2 or any(r['state']!='FILLED' or not r.get('verified_protection') for r in rows):
        raise ValueError('two_owned_protected_rows_required')
    intents={r['candidate_id']:r['intent'] for r in rows}
    results=[dict(candidate_id=r['candidate_id'],result=dispatcher.recover(r)) for r in rows]
    after=[r for r in ledger.active() if r['candidate_id'] in keys]
    passed=(not writes and all(r['result'].get('status')=='PROTECTED_OPEN' for r in results)
        and {r['candidate_id']:r['intent'] for r in after}==intents)
    atomic(output_path,dict(passed=passed,pid=os.getpid(),parent_pid=os.getppid(),
        test_kind='FRESH_OS_PROCESS_DURABLE_RECOVERY',results=results,exchange_reads=len(reads),
        exchange_write_attempts=writes,immutable_intents_preserved=passed,at_ms=milliseconds()))
    gateway.pool.shutdown(wait=True)
    if not passed:raise SystemExit(1)


def make_plan(consumer,symbol,side,boundary,quote,tick,now,*,approved_symbols=None,unicode_identity=False):
    from research_lab.cpc_successor_v1.signal_plan_v2 import ENGINE,SCHEMA,candidate_identity,digest
    allowed=((UNICODE_IDENTITY_SYMBOL,) if unicode_identity else TEN_SYMBOLS+('SKRUSDT',)) if approved_symbols is None else (
        controlled_symbols(True,True,','.join(approved_symbols)))
    if side not in ('long','short') or symbol not in allowed:
        raise ValueError('approved_controlled_pair_required')
    entry=Decimal(quote['best_ask' if side=='long' else 'best_bid']);tick=Decimal(tick)
    if tick<=0 or entry<=0:raise ValueError('positive_controlled_prices_required')
    stop=(entry*Decimal('.99' if side=='long' else '1.01')/tick).to_integral_value(
        rounding=ROUND_DOWN if side=='long' else ROUND_UP)*tick
    target=(entry*Decimal('1.02' if side=='long' else '.98')/tick).to_integral_value(
        rounding=ROUND_UP if side=='long' else ROUND_DOWN)*tick
    plan=dict(schema_version=SCHEMA,engine=ENGINE,timeframe='5m',runtime_authority='NONE',
        execution_authority='NONE',eligible_for_execution=False,executable=False,orders_enabled=False,
        economic_validation=False,symbol=symbol,side=side,close_time=boundary-1,prepared_at_ms=now,
        expires_at_ms=boundary-1+15000,candidate_id=candidate_identity(symbol,side,boundary-1),
        join_evidence_id=digest(['controlled-parallel-demo',boundary,symbol]),source_evidence_id=digest(quote),
        membership_sha256=consumer.membership,entry_policy_sha256=consumer.entry_policy,
        entry_reference=str(entry),stop_price=str(stop),target_price=str(target),
        frozen_breakout_level=str(entry*Decimal('.995' if side=='long' else '1.005')),
        target_mode='FIXED_PRICE_NOT_RECOMPUTED_FROM_FILL',risk_allocation='UNBOUND',synthetic_test=True)
    plan['plan_hash']=digest(plan)
    return plan


def validate_nonfill_observation(enabled,seconds):
    if type(seconds) is not int or seconds not in (40,90) or not enabled and seconds!=40:
        raise ValueError('bounded_nonfill_only_observation_required')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--staged-backup',type=Path)
    source.add_argument('--installed-backup',type=Path)
    parser.add_argument('--restart-probe',action='store_true')
    parser.add_argument('--capacity10',action='store_true',help='Ten approved symbols, only with empty initial account and installed code')
    parser.add_argument('--loaded8-profile',action='store_true',help='Eight engineering entries with exactly two initial protected natural owners; NOT ten fresh acceptance')
    parser.add_argument('--loaded-capacity10',action='store_true',help='Fill remaining slots to ten; require fresh exact ten protected owners before cleanup; NOT ten fresh entries')
    parser.add_argument('--symbols',help='Exact ten/eight engineering symbols selected from current compatible quotes; gates unchanged')
    parser.add_argument('--validate-only',action='store_true',help='Verify installed/staged source ancestry only; no account/config/order calls')
    parser.add_argument('--protection-lot-probe',action='store_true',help='Exact installed111 SKR/ETH pair; preserve incident pause')
    parser.add_argument('--unicode-identity-probe',type=Path,help='Exact installed identity receipt; one controlled Unicode short, preserve natural inventory')
    parser.add_argument('--single-limit-probe',type=Path,help='Exact installed identity receipt; one protected ETH frozen LIMIT target, natural policy untouched')
    parser.add_argument('--nonfill-probe',type=Path,help='Exact identity receipt; protected ETH short plus exact supplemental LIMIT child test')
    parser.add_argument('--nonfill-observation-seconds',type=int,choices=(40,90),default=40)
    args=parser.parse_args()
    validate_nonfill_observation(bool(args.nonfill_probe),args.nonfill_observation_seconds)
    symbols=controlled_symbols(args.capacity10,bool(args.installed_backup),args.symbols,loaded8=args.loaded8_profile,loaded_capacity=args.loaded_capacity10)
    if args.loaded_capacity10 and any((args.restart_probe,args.protection_lot_probe,args.unicode_identity_probe,args.single_limit_probe,args.nonfill_probe,args.validate_only)):
        raise ValueError('isolated_loaded_capacity_only')
    if args.loaded8_profile:
        if (not args.installed_backup or args.capacity10 or args.restart_probe
                or args.protection_lot_probe or args.unicode_identity_probe or args.single_limit_probe or args.nonfill_probe):
            raise ValueError('isolated_loaded8_installed_profile_required')
    if args.unicode_identity_probe:
        if not args.installed_backup or args.capacity10 or args.restart_probe or args.protection_lot_probe or args.symbols:
            raise ValueError('isolated_one_unicode_identity_probe_required')
        symbols=(UNICODE_IDENTITY_SYMBOL,)
    if args.single_limit_probe:
        if not args.installed_backup or args.capacity10 or args.restart_probe or args.protection_lot_probe or args.symbols or args.unicode_identity_probe:
            raise ValueError('isolated_one_limit_probe_required')
        symbols=('ETHUSDT',)
    if args.nonfill_probe:
        if not args.installed_backup or args.capacity10 or args.restart_probe or args.protection_lot_probe or args.symbols or args.unicode_identity_probe or args.single_limit_probe:
            raise ValueError('isolated_one_nonfill_probe_required')
        symbols=('ETHUSDT',)
    if args.capacity10 and args.restart_probe:raise ValueError('ten_capacity_not_two_symbol_restart_probe')
    source_backup=args.installed_backup or args.staged_backup
    if args.installed_backup:
        stage=validate_installed(ROOT,args.installed_backup)
        module=importlib.import_module('execution_layer_v4.successor_demo_consumer_v2')
        validate_source=lambda:validate_installed(ROOT,args.installed_backup)
    else:
        if args.restart_probe:raise ValueError('restart_probe_requires_installed_source')
        module,stage=load_staged(ROOT,args.staged_backup)
        validate_source=lambda:validate_stage(ROOT,args.staged_backup)
    identity_receipt=args.unicode_identity_probe or args.single_limit_probe or args.nonfill_probe
    if identity_receipt:
        parent_validate=validate_source
        def validate_source():
            parent_validate()
            return validate_unicode_identity(ROOT,identity_receipt)
        stage=dict(stage,hashes={**stage['hashes'],**validate_source()})
    if args.validate_only:
        print(json.dumps(dict(status='SOURCE_ONLY_VALIDATED',files=len(stage['hashes']),exchange_calls=0)))
        return
    from tools.successor_writer_namespace import require_manager_namespace
    require_manager_namespace()
    if args.protection_lot_probe:
        receipt=json.loads((source_backup/'proof.json').read_text())
        symbols=protection_lot_probe_symbols(capacity10=args.capacity10,restart=args.restart_probe,
            requested=args.symbols,installed=bool(args.installed_backup),receipt=receipt)
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.verify_successor_full_universe import account_evidence
    from tools.successor_protected_refresh_boundary import verified_boundary
    from tools.test_successor_full_universe_demo import cleanup_owned_test
    from tools.successor_demo_probe_warmup import warm_quote
    from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway,data,milliseconds
    original_start=DemoGateway.start_quotes
    # Process-local controlled quote stream, not another full-universe consumer.
    with patch.object(DemoGateway,'start_quotes',lambda self,unused:original_start(self,symbols)):
        consumer=module.Consumer(ROOT)
    policy_path=ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json'
    original=consumer.activation()
    if (original.get('orders_enabled') is not (False if args.protection_lot_probe else True)
            or original.get('mode')!='ACTIVE_DEMO'):
        raise ValueError('original_active_demo_required')
    for symbol in symbols:
        warm_quote(consumer.gateway,symbol)
    ticks=warm_ticks(consumer.gateway.client,symbols)
    boundary=(milliseconds()//300000+1)*300000
    backup=ROOT/'backups'/('successor_parallel_demo_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    used=backup/'used-tools';used.mkdir()
    for name in ('test_successor_parallel_demo.py','test_successor_parallel_demo_safety.py','run_successor_parallel_demo_staged.py') + (('successor_limit_nonfill_probe.py',) if args.nonfill_probe else ()):
        shutil.copy2(Path(__file__).with_name(name),used/name)
    import tools.test_successor_full_universe_demo as cleanup_contract
    shutil.copy2(Path(cleanup_contract.__file__), used/'test_successor_full_universe_demo.py')
    report=ROOT/'research_lab/reports'/(backup.name+'.json')
    proof=dict(status='PREPARING',test_kind='SYNTHETIC_DEMO_ENGINEERING_ONLY',economic_validation=False,
        stage_backup=str(source_backup),stage_hashes=stage['hashes'],symbols=list(symbols),
        capacity_target=len(symbols),engineering_tools_hashes={p.name:sha(p) for p in used.iterdir()},
        loaded8_profile=args.loaded8_profile,
        loaded_capacity10=args.loaded_capacity10, loaded_total_capacity_proven=False,
        protection_lot_probe=args.protection_lot_probe,
        unicode_identity_probe=bool(args.unicode_identity_probe),
        single_limit_probe=bool(args.single_limit_probe),
        nonfill_probe=bool(args.nonfill_probe),
        nonfill_observation_seconds=args.nonfill_observation_seconds if args.nonfill_probe else None,
        boundary_ms=boundary,canonical_code_changed=False,ten_entry_capacity_proven=False)
    module.atomic(backup/'activation.json',original);module.atomic(report,proof)
    with maintenance_lock():
        try:
            validate_source()
            if consumer.activation()!=original:raise ValueError('activation_changed_before_pause')
            before=(flat_capacity_boundary(consumer.gateway,consumer.ledger.active()) if args.capacity10 or args.protection_lot_probe
                else verified_boundary(consumer.ledger.active(),account_evidence(ROOT)))
            if args.capacity10 and before:raise ValueError('ten_capacity_requires_empty_initial_account')
            if args.loaded8_profile and len(before)!=2:
                raise ValueError('loaded8_requires_two_protected_initial_owners')
            if args.loaded_capacity10 and (consumer.limits['max_open_positions']!=10 or len(before)+len(symbols)!=10):
                raise ValueError('exact_ten_total_initial_capacity_required')
            if len(before)+len(symbols)>consumer.limits['max_open_positions']:
                raise ValueError('controlled_batch_capacity_unavailable')
            for symbol in symbols:
                if any(row['symbol']==symbol for row in before):raise ValueError('test_symbol_already_owned')
                if not args.capacity10 and (data(consumer.gateway.client.open_orders(symbol)) or data(consumer.gateway.client.open_algo_orders(symbol))):
                    raise ValueError('test_symbol_orders_must_be_empty')
        except Exception as exc:
            module.atomic(report,pre_pause_failure(proof,exc,consumer.activation()==original))
            raise
        module.atomic(policy_path,dict(original,orders_enabled=False))
        # Pre-pause ownership checks can consume the previously selected close.
        # Schedule AFTER those checks, leaving a full fresh-boundary read window.
        # This changes test scheduling only; plan expiry remains close + 15s.
        scheduled_at=milliseconds()
        boundary=scheduled_engineering_close(scheduled_at)
        proof['boundary_ms']=boundary
        proof['boundary_scheduled_after_prechecks_at_ms']=scheduled_at
        proof.update(status='PAUSED_WAITING_REAL_CLOSE',before_boundary=before)
        module.atomic(report,proof)
    print(json.dumps(dict(report=str(report),boundary_ms=boundary,status=proof['status'])),flush=True)
    while milliseconds()<boundary-8000:time.sleep(.2)
    plans=[];cleanup=[]
    # Existing protection continues on exchange while waiting. Inside this lock
    # only our exact test identities can write; other owners resume after drain.
    with maintenance_lock():
        try:
            proof['phase']='PRE_BOUNDARY_FRESH_ACCOUNT'
            module.atomic(report,proof)
            if consumer.activation()!=dict(original,orders_enabled=False):raise ValueError('paused_policy_drift')
            validate_source()
            if args.capacity10 or args.protection_lot_probe:flat_capacity_boundary(consumer.gateway,consumer.ledger.active())
            else:
                fresh_before=verified_boundary(consumer.ledger.active(),account_evidence(ROOT),{r['candidate_id'] for r in before})
                if args.loaded_capacity10 and {r['candidate_id'] for r in fresh_before}!={r['candidate_id'] for r in before}:
                    raise ValueError('loaded_initial_inventory_changed')
            while milliseconds()<boundary:time.sleep(.1)
            proof['phase']='PLAN_CREATION'
            for index,symbol in enumerate(symbols):
                quote=consumer.gateway.market(symbol,deadline_ms=boundary+14000)
                # Warm tick is only synthetic plan geometry. Actual binding
                #still reads fresh rules/account AFTER plan creation below.
                plans.append(make_plan(consumer,symbol,'short' if args.unicode_identity_probe or args.nonfill_probe else ('long' if index%2==0 else 'short'),boundary,
                    quote,ticks[symbol],milliseconds(),approved_symbols=symbols if args.capacity10 else None,
                    unicode_identity=bool(args.unicode_identity_probe)))
            proof.update(plans=plans,status='BATCH_STARTED');module.atomic(report,proof)
            proof['phase']='BATCH_DISPATCH'
            jobs=consumer.start_initial_reads(plans)
            policy=dict(original,mode='CONTROLLED_DEMO_TEST',orders_enabled=True)
            if args.single_limit_probe:policy['tp_order_type']='TAKE_PROFIT'
            consumer.dispatch_ready_batch(plans,policy,jobs,synthetic_test=True)
            proof.update(status='BATCH_DRAINED',attempts=consumer.recent_attempts[:len(plans)],
                batch=consumer.last_batch,recovery_owner_pid=os.getpid())
            module.atomic(report,proof)
            if args.loaded_capacity10:
                proof['phase']='VERIFY_TEN_PROTECTED_OWNERS'
                peak=verified_boundary(consumer.ledger.active(),account_evidence(ROOT),
                    {r['candidate_id'] for r in before}|{p['candidate_id'] for p in plans})
                if len(peak)!=10:raise ValueError('ten_simultaneously_protected_owners_not_observed')
                proof['ten_protected_owner_snapshot']=peak
                module.atomic(report,proof)
            if args.nonfill_probe:
                proof['phase']='SUPPLEMENTAL_LIMIT_NONFILL'
                from tools.successor_limit_nonfill_probe import run as nonfill_run
                for event in nonfill_run(consumer,plans[0],observation_seconds=args.nonfill_observation_seconds):
                    proof['supplemental']=event
                    module.atomic(report,proof)
            if args.restart_probe:
                recovered=[]
                for index in range(2):
                    child_output=report.with_name(report.stem+'_recovery'+str(index)+'.json')
                    child=subprocess.run(['python3',str(Path(__file__).with_name('run_successor_parallel_demo_staged.py')),
                        '--recovery-child',str(report),str(child_output)],cwd=ROOT,
                        capture_output=True,text=True,timeout=60)
                    if child.returncode or not child_output.exists():
                        raise ValueError('fresh_process_recovery_failed_no_restart_claim')
                    result=json.loads(child_output.read_text())
                    if not result.get('passed') or result.get('exchange_write_attempts'):
                        raise ValueError('fresh_process_recovery_not_read_only_verified')
                    recovered.append(result)
                if recovered[0]['pid']==recovered[1]['pid']:raise ValueError('distinct_recovery_processes_required')
                proof['fresh_process_recoveries']=recovered
        except Exception as exc:
            proof.update(status='BATCH_FAILED_ENTRIES_PAUSED',error_type=type(exc).__name__,
                failure_phase=proof.get('phase'),plans=plans,
                attempts=[a for a in consumer.recent_attempts if a.get('candidate_id') in {p['candidate_id'] for p in plans}],
                error_code=str(exc)[:160] if isinstance(exc,ValueError) else 'UNEXPECTED_ERROR')
            if getattr(exc,'read_diagnostic',None) is not None:
                proof['failed_read_diagnostic']=exc.read_diagnostic
        finally:
            # No blind retries and no cleanup of unrelated inventory. Keep each
            # cancellation-attempt set even if this helper raises.
            for plan in plans:
                instance=SimpleNamespace(full_test_plan=plan,ledger=consumer.ledger,gateway=consumer.gateway,
                    full_test_cancel_attempts=set())
                try:result=cleanup_owned_test(instance)
                except Exception as exc:result=dict(status='CLEANUP_UNCERTAIN_NO_RETRY',error_type=type(exc).__name__)
                cleanup.append(dict(candidate_id=plan['candidate_id'],result=result))
            proof['cleanup']=cleanup;module.atomic(report,proof)
        keys={p['candidate_id'] for p in plans}
        attempts=[a for a in consumer.recent_attempts if a.get('candidate_id') in keys]
        ok=batch_passed(plans,attempts,cleanup,consumer.ledger.active(),boundary,args.capacity10,
            unicode_identity=bool(args.unicode_identity_probe),single_limit=bool(args.single_limit_probe),nonfill=bool(args.nonfill_probe),loaded8=args.loaded8_profile,
            loaded_expected=len(symbols) if args.loaded_capacity10 else None)
        if args.loaded_capacity10:ok=ok and len(proof.get('ten_protected_owner_snapshot',[]))==10
        supplemental_clean=bool(proof.get('supplemental',{}).get('cleanup_verified'))
        if args.nonfill_probe:ok=ok and supplemental_clean and proof.get('supplemental',{}).get('nonfill_verified') is True
        if args.single_limit_probe:
            from decimal import Decimal
            import sqlite3
            for plan in plans:
                with sqlite3.connect('file:'+str(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')+'?mode=ro',uri=True) as db:
                    saved=db.execute('SELECT payload FROM reservations WHERE candidate=?',(plan['candidate_id'],)).fetchone()
                reserved=json.loads(saved[0]) if saved else {}
                targets=[x for x in (reserved or {}).get('verified_protection',[]) if x.get('orderType')=='TAKE_PROFIT']
                ok=ok and len(targets)==1 and targets[0].get('timeInForce')=='GTC' and Decimal(str(targets[0]['price']))==Decimal(str(targets[0]['triggerPrice']))
            proof['actual_triggered_fill_proven']=False
        if args.protection_lot_probe:
            ok=ok and all(a['finished_at_ms']<=boundary-1+15000 for a in attempts)
        if args.restart_probe:ok=ok and len(proof.get('fresh_process_recoveries',[]))==2
        safe_restore=ok or preplan_abort_safe_to_recheck(proof,plans,attempts,cleanup) or ((args.capacity10 or args.loaded8_profile or args.loaded_capacity10) and len(cleanup)==len(plans)
            and all(c['result']['status'] in ('OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED','NO_ACTIVE_OWNED_TEST_RESERVATION') for c in cleanup)
            and not any(r['candidate_id'] in keys for r in consumer.ledger.active()))
        if args.nonfill_probe and not ok:
            safe_restore=(supplemental_clean and len(plans)==len(cleanup)==1
                and cleanup[0]['result']['status']=='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED'
                and not any(r['candidate_id'] in keys for r in consumer.ledger.active()))
        if safe_restore:
            validate_source()
            proof['phase']='FINAL_FRESH_EMPTY_BOUNDARY';module.atomic(report,proof)
            if args.capacity10 or args.protection_lot_probe:
                after=flat_capacity_boundary(consumer.gateway,consumer.ledger.active())
            else:
                final_account, read_recovery=final_account_after_cleanup(ROOT,account_evidence)
                proof['final_account_read_recovery']=read_recovery
                module.atomic(report,proof)
                after=verified_boundary(consumer.ledger.active(),final_account,{r['candidate_id'] for r in before})
            if consumer.activation()!=dict(original,orders_enabled=False):raise ValueError('policy_drift_no_restore')
            module.atomic(policy_path,original)
            status=('TEN_SYMBOL_REAL_DEMO_BATCH_PROTECTION_CLOSE_VERIFIED' if ok else 'CAPACITY_SHORTFALL_CLEANUP_VERIFIED') if args.capacity10 else 'TWO_SYMBOL_REAL_DEMO_BATCH_PROTECTION_CLOSE_VERIFIED'
            if ok and args.unicode_identity_probe:status='UNICODE_REAL_DEMO_PROTECTION_CLOSE_VERIFIED'
            if ok and args.single_limit_probe:status='FROZEN_LIMIT_REAL_DEMO_PLACEMENT_CLOSE_VERIFIED'
            if ok and args.nonfill_probe:status='TRIGGERED_LIMIT_NONFILL_PRODUCTION_VERIFIED_CLEANUP'
            if not ok and not args.capacity10:
                status='NONFILL_NOT_PROVEN_OWNED_CLEANUP_POLICY_RESTORED' if args.nonfill_probe else 'PREPLAN_ABORT_NO_ORDERS_POLICY_RESTORED'
            if args.loaded8_profile:
                status='LOADED_EIGHT_PROFILE_VERIFIED' if ok else 'LOADED_EIGHT_SHORTFALL_CLEANUP_VERIFIED'
            if args.loaded_capacity10:
                status='TEN_TOTAL_PROTECTED_CAPACITY_VERIFIED' if ok else 'LOADED_TEN_TOTAL_SHORTFALL_CLEANUP_VERIFIED'
            proof.update(status=status,after_boundary=after,ten_entry_capacity_proven=bool(args.capacity10 and ok),
                loaded_total_capacity_proven=bool(args.loaded_capacity10 and ok),
                original_policy_restored_exact=True)
        proof['finished_at_ms']=milliseconds();module.atomic(report,proof)
        print(json.dumps(dict(report=str(report),status=proof['status'],policy_restored=bool(proof.get('original_policy_restored_exact')))),flush=True)
        if not ok:raise SystemExit(1)


if __name__=='__main__':main()
