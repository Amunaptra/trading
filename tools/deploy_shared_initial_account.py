"""Install tested preparation; flat or verified protected paused refresh boundary."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import shutil
import subprocess
import time
from tools.deploy_successor_quote_shards import ROOT,POLICY,sha,refresh

LABEL='shared_initial_account'


def verified_batch_probe(root,proof):
    """Require actual two-symbol protected/flat acceptance for THIS source set."""
    for path in reversed(sorted((root/'research_lab/reports').glob('successor_parallel_demo_20*.json'))):
        item=json.loads(path.read_text())
        if item.get('stage_hashes')!=proof.get('hashes'):continue
        attempts=item.get('attempts',[]);cleanup=item.get('cleanup',[])
        if (item.get('status')=='TWO_SYMBOL_REAL_DEMO_BATCH_PROTECTION_CLOSE_VERIFIED'
                and item.get('test_kind')=='SYNTHETIC_DEMO_ENGINEERING_ONLY'
                and item.get('economic_validation') is False
                and item.get('canonical_code_changed') is False
                and item.get('original_policy_restored_exact') is True
                and len(attempts)==2 and all(a.get('status')=='PROTECTED_OPEN' for a in attempts)
                and len(cleanup)==2 and all(c.get('result',{}).get('status')=='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED' for c in cleanup)):
            return str(path)
    raise ValueError('actual_same_source_demo_batch_acceptance_required')


def main():
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.verify_successor_full_universe import account_evidence
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('install','enable','rollback'))
    parser.add_argument('--proof',type=Path);parser.add_argument('--backup',type=Path)
    parser.add_argument('--allow-protected-refresh',action='store_true');args=parser.parse_args()
    active=lambda:SuccessorReservations(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').active()
    from tools.successor_protected_refresh_boundary import verified_boundary
    boundary_files=('tools/successor_protected_refresh_boundary.py','tools/test_successor_protected_refresh_boundary.py')
    def boundary(protected=False,allowed=None):
        rows=active();account=account_evidence(ROOT)
        if protected:return verified_boundary(rows,account,allowed)
        if rows or account['account_positions_count']:raise ValueError('open_position_no_consumer_refresh')
        return []
    def refresh_and_start():
        ids=refresh()
        deadline=time.monotonic()+5
        while any(Path('/proc',str(pid)).exists() for pid in ids):
            if time.monotonic()>=deadline:raise ValueError('old_consumer_did_not_exit_entries_remain_paused')
            time.sleep(.05)
        # Same exact module/root/container and its singleton lock. A concurrent
        # established-manager start is harmless: only one can own that lock.
        with (ROOT/'execution_layer_v4/logs/successor_demo_consumer_v2.log').open('a') as log:
            child=subprocess.Popen(['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)],
                cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        return dict(old=ids,requested_child=child.pid)
    if args.mode=='install':
        proof=json.loads(args.proof.read_text())
        if not proof.get('passed') or proof.get('tests') not in (147,150,236,244,263) or proof.get('skips')!=0:raise ValueError('exact_actual_staging_tests_required')
        parallel_batch=proof['tests']==263
        rules_shared=proof['tests']==244
        expanded=proof['tests'] in (236,244,263)
        isolated=proof['tests'] in (150,236,244,263)
        installed_tests=53 if parallel_batch else (34 if rules_shared else (26 if expanded else (20 if isolated else 17)))
        predecessor=None;batch_probe=None
        if parallel_batch:
            batch_probe=verified_batch_probe(ROOT,proof)
            from tools.collect_successor_exit_integration_proof import shared_rules_valid
            parents=sorted((ROOT/'backups').glob('successor_shared_rules_20*/install.json'))
            if not parents:raise ValueError('tested_shared_rules_predecessor_required')
            parent=parents[-1];previous=json.loads(parent.read_text())
            previous_stage=json.loads((parent.parent/'staging-proof.json').read_text())
            previous_enabled=json.loads((parent.parent/'enabled.json').read_text())
            consumer='execution_layer_v4/successor_demo_consumer_v2.py'
            dispatch='execution_layer_v4/src/successor_dispatch_v2.py'
            original_seal=json.loads((ROOT/'backups/successor_tp_transport_20261006T115816Z/tests.json').read_text())
            if (not shared_rules_valid(ROOT,previous,previous_stage,previous_enabled)
                    or proof['baseline'].get(consumer)!=previous['hashes'].get(consumer)
                    or proof['baseline'].get(dispatch)!=original_seal['hashes'].get(dispatch)):
                raise ValueError('exact_batch_predecessor_chain_required')
            verified=subprocess.run(['python3','-m','tools.collect_successor_exit_integration_proof'],
                cwd=ROOT,capture_output=True,text=True)
            if verified.returncode:raise ValueError('preinstall_live_integration_required')
            predecessor=str(parent.parent)
        elif isolated:
            parents=sorted((ROOT/'backups').glob('successor_read_isolation_20*/install.json' if rules_shared else 'shared_initial_account_*/install.json'))
            if not parents:raise ValueError('tested_predecessor_required')
            parent=parents[-1];previous=json.loads(parent.read_text())
            previous_stage=json.loads((parent.parent/'staging-proof.json').read_text())
            parent_count,parent_stage=(26,236) if rules_shared else ((20,150) if expanded else (17,147))
            if (previous.get('passed') is not True or previous.get('installed_tests')!=parent_count
                    or previous.get('staging_tests')!=parent_stage or previous.get('skips')!=0
                    or previous_stage.get('passed') is not True or previous_stage.get('tests')!=parent_stage
                    or previous_stage.get('skips')!=0
                    or previous_stage.get('hashes')!=previous.get('hashes')
                    or ({rel:proof['baseline'].get(rel) for rel in previous['hashes']} if rules_shared else proof['baseline'])!=previous['hashes']):
                raise ValueError('tested_predecessor_chain_required')
            if rules_shared:
                from tools.collect_successor_exit_integration_proof import shared_preimage
                if shared_preimage(ROOT,previous,previous_stage) is None:
                    raise ValueError('tested_read_predecessor_ancestry_required')
                # Existing collector proves gateway/stop-journal ancestry before
                # any code/policy mutation. No hash whitelist or test bypass.
                verified=subprocess.run(['python3','-m','tools.collect_successor_exit_integration_proof'],
                    cwd=ROOT,capture_output=True,text=True)
                if verified.returncode:raise ValueError('preinstall_live_integration_required')
            predecessor=str(parent.parent)
        stage=Path('/tmp/successor_shared_rules_stage' if rules_shared else '/tmp/successor_read_isolation_stage')
        sources={'execution_layer_v4/successor_demo_consumer_v2.py':stage/'successor_demo_consumer_v2.py' if expanded else Path('/tmp/shared_account_consumer.py'),
            'execution_layer_v4/tests/test_successor_full_prefetch_v2.py':stage/'test_successor_full_prefetch_v2.py' if expanded else Path('/tmp/shared_account_prefetch_tests.py')}
        if rules_shared:
            sources.update({'execution_layer_v4/successor_demo_gateway_v2.py':stage/'successor_demo_gateway_v2.py',
                'execution_layer_v4/tests/test_successor_shared_rules_v2.py':stage/'test_successor_shared_rules_v2.py'})
            if set(proof['hashes'])!=set(sources) or set(proof['baseline'])!=set(sources)-{'execution_layer_v4/tests/test_successor_shared_rules_v2.py'}:
                raise ValueError('exact_shared_rules_file_inventory_required')
        if parallel_batch:
            stage=Path('/tmp/successor_batch_stage')
            from tools.test_successor_parallel_demo import FILES,BASELINE
            sources={rel:stage/Path(rel).name for rel in FILES}
            if set(proof['hashes'])!=set(sources) or set(proof['baseline'])!=BASELINE:
                raise ValueError('exact_batch_file_inventory_required')
        for rel,p in sources.items():
            wrong_before=sha(ROOT/rel)!=proof['baseline'][rel] if rel in proof['baseline'] else (ROOT/rel).exists()
            if wrong_before or sha(p)!=proof['hashes'][rel]:raise ValueError('tested_preimage_or_stage_drift')
        boundary_tests=subprocess.run(['python','-m','unittest','tools.test_successor_protected_refresh_boundary'],
            cwd=ROOT,capture_output=True,text=True)
        if boundary_tests.returncode or 'Ran 8 tests' not in boundary_tests.stderr or 'skipped=' in boundary_tests.stderr:
            raise ValueError('protected_boundary_actual_tests_required')
        with maintenance_lock():
            before=boundary(args.allow_protected_refresh)
            for rel,p in sources.items():
                wrong_before=sha(ROOT/rel)!=proof['baseline'][rel] if rel in proof['baseline'] else (ROOT/rel).exists()
                if wrong_before or sha(p)!=proof['hashes'][rel]:raise ValueError('locked_preimage_or_stage_drift')
            original=json.loads(POLICY.read_text())
            if original.get('orders_enabled') is not True:raise ValueError('original_active_policy_required')
            b=ROOT/'backups'/(LABEL+'_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir()
            atomic(b/'activation.json',original);atomic(b/'staging-proof.json',proof)
            (b/'boundary-tests.txt').write_text(boundary_tests.stdout+boundary_tests.stderr)
            for rel in sources:
                if (ROOT/rel).exists():
                    saved=b/rel;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,saved)
            atomic(POLICY,dict(original,orders_enabled=False))
            for rel,p in sources.items():
                dest=ROOT/rel;pending=dest.with_suffix('.shared-pending');shutil.copy2(p,pending);pending.replace(dest)
            installed_at_ms=int(time.time()*1000)
            # Recovery metadata must exist even if a child fails to drain/start.
            atomic(b/'install.json',dict(passed=False,installed_tests=0,staging_tests=proof['tests'],skips=0,
                initial_read_failure_isolation=isolated,all_candidate_reads_isolated=expanded,predecessor_backup=predecessor,
                shared_rules_cohort=rules_shared,
                parallel_batch=parallel_batch,
                controlled_batch_acceptance=batch_probe,
                hashes={rel:sha(ROOT/rel) for rel in sources},orders_enabled=False,
                protected_refresh=args.allow_protected_refresh,before_boundary=before,installed_at_ms=installed_at_ms,
                boundary_hashes={rel:sha(ROOT/rel) for rel in boundary_files}))
            print(json.dumps(dict(status='PAUSED_TESTED_CODE_INSTALLED',backup=str(b))),flush=True)
            pid=refresh_and_start()
        modules=['execution_layer_v4.tests.test_successor_full_prefetch_v2',
            'execution_layer_v4.tests.test_successor_consumer_batch_v2','tools.test_successor_protected_refresh_boundary']
        if rules_shared or parallel_batch:modules.append('execution_layer_v4.tests.test_successor_shared_rules_v2')
        if parallel_batch:modules+=['execution_layer_v4.tests.test_successor_batch_v2',
            'execution_layer_v4.tests.test_successor_consumer_parallel_v2']
        result=subprocess.run(['python','-m','unittest',*modules],cwd=ROOT,capture_output=True,text=True)
        (b/'installed-tests.txt').write_text(result.stdout+result.stderr)
        passed=result.returncode==0 and f'Ran {installed_tests} tests' in result.stderr and 'skipped=' not in result.stderr
        atomic(b/'install.json',dict(passed=passed,installed_tests=installed_tests,staging_tests=proof['tests'],skips=0,
            initial_read_failure_isolation=isolated,all_candidate_reads_isolated=expanded,predecessor_backup=predecessor,
            shared_rules_cohort=rules_shared,
            parallel_batch=parallel_batch,
            controlled_batch_acceptance=batch_probe,
            hashes={rel:sha(ROOT/rel) for rel in sources},refreshed_child=pid,orders_enabled=False,
            protected_refresh=args.allow_protected_refresh,before_boundary=before,installed_at_ms=installed_at_ms,
            boundary_hashes={rel:sha(ROOT/rel) for rel in boundary_files}))
        print(json.dumps(dict(backup=str(b),passed=passed,orders_enabled=False)),flush=True)
        if not passed:raise ValueError('installed_tests_failed_entries_stay_paused')
        return
    b=args.backup
    if b is None or b.resolve().parent!=ROOT/'backups':raise ValueError('exact_backup_required')
    with maintenance_lock():
        original=json.loads((b/'activation.json').read_text());proof=json.loads((b/'staging-proof.json').read_text())
        installed=json.loads((b/'install.json').read_text())
        if json.loads(POLICY.read_text())!=dict(original,orders_enabled=False):raise ValueError('activation_drift')
        if any(sha(ROOT/rel)!=h for rel,h in installed.get('boundary_hashes',{}).items()):raise ValueError('boundary_proof_source_drift')
        after=boundary(installed.get('protected_refresh',False),
            {r['candidate_id'] for r in installed.get('before_boundary',[])})
        for rel,h in installed['hashes'].items():
            if sha(ROOT/rel)!=h:raise ValueError('installed_code_drift')
        if args.mode=='rollback':
            for rel,h in proof['baseline'].items():
                if sha(b/rel)!=h:raise ValueError('rollback_preimage_drift')
            for rel in proof['baseline']:shutil.copy2(b/rel,ROOT/rel)
            refresh_and_start();print('Code restored,entries remain paused; no ledger restore.');return
        if not installed['passed']:raise ValueError('installed_tests_required')
        state=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
        quotes=state.get('demo_quotes',{})
        if (int(time.time()*1000)-state['generated_at_ms']>5000
                or (state.get('counters') or {}).get('started_at_ms',0)<installed.get('installed_at_ms',0)
                or quotes.get('connected_connection_count')!=16 or quotes.get('fresh_symbol_count',0)<=0
                or any(r.get('recovery_required') for r in state.get('active_reservations',[]))):
            raise ValueError('fresh_full_quotes_required')
        atomic(POLICY,original);atomic(b/'enabled.json',dict(policy_restored_exact=True,quotes=quotes,
            after_boundary=after,protected_refresh=installed.get('protected_refresh',False)))
        print('Original activation restored exactly; no TP/risk/source TTL changes.')


if __name__=='__main__':main()
