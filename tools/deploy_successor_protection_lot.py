"""Paused, authenticated-flat safety cutover; never enables Demo entries."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
from tools import deploy_management_snapshot as d

PREIMAGE={
    'execution_layer_v4/successor_demo_gateway_v2.py':'485cb4cd825e797defe41b75e1a26ffb760da6553e7de8041e132595f0d7b480',
    'execution_layer_v4/src/successor_demo_binding_v2.py':'31a4ce77c5b4b48e0b4074569863f570cb9c9e1ff679e1a8f88a14f75a46a96b',
    'execution_layer_v4/tests/test_successor_shared_rules_v2.py':'bc5a0e66a172063c31e1133bce55e64c608edc8ebdf9b8d88b13ea952fcdf85d'}
NEW='execution_layer_v4/tests/test_successor_protection_lot_v2.py'
PARENT=d.ROOT/'backups/successor_early_preflight_20261008T082021Z'
STAGE=Path('/tmp/successor_protection_lot_stage')


def acceptance_valid(probe,hashes):
    return (probe.get('test_kind')=='SYNTHETIC_DEMO_ENGINEERING_ONLY'
        and probe.get('protection_lot_probe') is True
        and probe.get('status')=='TWO_SYMBOL_REAL_DEMO_BATCH_PROTECTION_CLOSE_VERIFIED'
        and probe.get('symbols')==['SKRUSDT','ETHUSDT']
        and probe.get('stage_hashes')==hashes
        and probe.get('original_policy_restored_exact') is True
        and probe.get('after_boundary')==[]
        and len(probe.get('attempts',[]))==2
        and {a['symbol'] for a in probe['attempts']}=={'SKRUSDT','ETHUSDT'}
        and all(a['status']=='PROTECTED_OPEN'
            and a['finished_at_ms']<=probe['boundary_ms']-1+15000 for a in probe['attempts'])
        and len(probe.get('cleanup',[]))==2
        and {a['candidate_id'] for a in probe['attempts']}=={r['candidate_id'] for r in probe['cleanup']}
        and all(r['result']['status']=='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED' for r in probe['cleanup']))


def enable_after_actual_probe():
    import sqlite3
    from decimal import Decimal
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.test_successor_parallel_demo import validate_installed,flat_capacity_boundary
    from execution_layer_v4.successor_demo_consumer_v2 import Consumer,atomic
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('enable',))
    parser.add_argument('--backup',type=Path,required=True);parser.add_argument('--probe',type=Path,required=True)
    args=parser.parse_args();backup=args.backup.resolve();report=args.probe.resolve()
    if (backup.parent!=d.ROOT/'backups' or not backup.name.startswith('successor_protection_lot_20')
            or report.parent!=d.ROOT/'research_lab/reports'):
        raise ValueError('exact_backup_and_probe_paths_required')
    source=validate_installed(d.ROOT,backup)
    probe=json.loads(report.read_text())
    if not acceptance_valid(probe,source['hashes']):raise ValueError('exact_actual_lot_protection_acceptance_required')
    with maintenance_lock():
        if validate_installed(d.ROOT,backup)['hashes']!=source['hashes']:raise ValueError('source_drift')
        c=Consumer(d.ROOT);original=json.loads((PARENT/'activation.json').read_text())
        paused=json.loads((backup/'activation.json').read_text())
        if original['orders_enabled'] is not True or paused!=dict(original,orders_enabled=False) or c.activation()!=paused:
            raise ValueError('exact_original_policy_identity_required')
        flat_capacity_boundary(c.gateway,c.ledger.active())
        # Read exact terminal durable rows, not a UI claim or an order ACK.
        with sqlite3.connect(d.ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3') as db:
            for attempt in probe['attempts']:
                stored=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(attempt['candidate_id'],)).fetchone()
                if not stored or stored[0]!='CLOSED':raise ValueError('exact_test_closed_owner_required')
                row=json.loads(stored[1]);legs=row.get('verified_protection',[])
                types={leg.get('orderType',leg.get('type')) for leg in legs}
                if row.get('execution_incident') or types!={'STOP_MARKET','TAKE_PROFIT_MARKET'} or len(legs)!=2:
                    raise ValueError('two_verified_test_protections_required')
                if row['symbol']=='SKRUSDT' and not 0<Decimal(row['entry_order']['executedQty'])<=5000:
                    raise ValueError('actual_skr_market_quantity_bound_required')
        state=json.loads((d.ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
        quotes=state.get('demo_quotes',{})
        if (int(time.time()*1000)-state['generated_at_ms']>5000
                or quotes.get('connected_connection_count')!=16 or quotes.get('fresh_symbol_count',0)<=0):
            raise ValueError('fresh_full_consumer_required')
        atomic(backup/'enable-before.json',dict(paused_policy=paused,probe=str(report),source_hashes=source['hashes']))
        atomic(d.ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json',original)
        atomic(backup/'enabled.json',dict(original_policy_restored_exact=True,probe=str(report),
            exchange_flat_verified=True,at_utc=datetime.now(timezone.utc).isoformat()))
        print(json.dumps(dict(orders_enabled=True,exact_original_policy_restored=True,backup=str(backup))))


def main():
    if len(sys.argv)>1 and sys.argv[1]=='enable':
        enable_after_actual_probe();return
    parent=json.loads((PARENT/'proof.json').read_text())
    staged_parent=json.loads((PARENT/'staging-proof.json').read_text())
    if parent.get('passed') is not True or parent.get('tests')!=101 or staged_parent.get('tests')!=318:
        raise ValueError('exact_parent101_required')
    if not json.loads((PARENT/'enabled.json').read_text()).get('original_policy_restored_exact'):
        raise ValueError('exact_enabled_parent_required')
    d.STAGE=STAGE;d.LABEL='successor_protection_lot';d.FILES=list(PREIMAGE)+[NEW]
    d.EXPECTED_STAGE=328;d.EXPECTED_INSTALLED=111
    d.MODULES=staged_parent['modules']+['execution_layer_v4.tests.test_successor_protection_lot_v2']
    if sys.argv[1]=='stage':
        if any(d.sha(d.ROOT/r)!=h for r,h in PREIMAGE.items()):raise ValueError('preimage_drift')
        d.main();return
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('install',));parser.add_argument('--proof',type=Path,required=True)
    args=parser.parse_args()
    staged=json.loads(args.proof.read_text())
    if (staged.get('passed') is not True or staged.get('tests')!=328 or staged.get('skips')!=0
            or staged.get('baseline')!=PREIMAGE or set(staged.get('hashes',{}))!=set(d.FILES)):
        raise ValueError('exact328_staging_required')
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.deploy_successor_quote_shards import consumer_pids,refresh
    from tools.test_successor_parallel_demo import flat_capacity_boundary
    from execution_layer_v4.successor_demo_consumer_v2 import Consumer,atomic
    with maintenance_lock():
        c=Consumer(d.ROOT);policy=c.activation()
        if policy['orders_enabled'] is not False:raise ValueError('incident_pause_required')
        flat_capacity_boundary(c.gateway,c.ledger.active())
        before=consumer_pids()
        if len(before)!=1:raise ValueError('single_consumer_required')
        if any(d.sha(d.ROOT/r)!=h for r,h in PREIMAGE.items()):raise ValueError('preimage_drift')
        if any(d.sha(STAGE/Path(r).name)!=h for r,h in staged['hashes'].items()):raise ValueError('stage_drift')
        if (d.ROOT/NEW).exists():raise ValueError('unexpected_new_file')
        backup=d.ROOT/'backups'/('successor_protection_lot_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir();atomic(backup/'activation.json',policy);atomic(backup/'staging-proof.json',staged)
        for rel in PREIMAGE:
            saved=backup/rel;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(d.ROOT/rel,saved)
        atomic(backup/'before.json',dict(consumer_pids=before,global_flat_verified=True))
        refreshed=False
        try:
            for rel in d.FILES:
                target=d.ROOT/rel;pending=target.with_suffix('.protection-lot-pending')
                shutil.copy2(STAGE/Path(rel).name,pending)
                if target.exists():pending.chmod(target.stat().st_mode&0o777)
                pending.replace(target)
            modules=['execution_layer_v4.tests.'+n for n in (
                'test_successor_full_prefetch_v2','test_successor_consumer_batch_v2','test_successor_shared_rules_v2',
                'test_successor_batch_v2','test_successor_consumer_parallel_v2','test_successor_entry_preflight_v2',
                'test_successor_configure_exact_v2','test_successor_read_recovery_v2','test_successor_session_idle_v2',
                'test_successor_transaction_queue_v2','test_successor_early_preflight_v2','test_successor_protection_lot_v2')]
            modules+=['tools.test_successor_protected_refresh_boundary']
            result=subprocess.run(['python3','-m','unittest',*modules],cwd=d.ROOT,capture_output=True,text=True,timeout=45)
            (backup/'installed-tests.txt').write_text(result.stdout+result.stderr)
            if result.returncode or 'Ran 111 tests' not in result.stderr or 'skipped=' in result.stderr:
                raise ValueError('installed111_required')
            if c.activation()!=policy:raise ValueError('policy_drift')
            refreshed=True;old=refresh();deadline=time.monotonic()+5
            while any(Path('/proc',str(pid)).exists() for pid in old):
                if time.monotonic()>=deadline:raise ValueError('consumer_drain_failed_entries_paused')
                time.sleep(.05)
            with (d.ROOT/'execution_layer_v4/logs/successor_demo_consumer_v2.log').open('a') as log:
                child=subprocess.Popen(['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(d.ROOT)],
                    cwd=d.ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            atomic(backup/'proof.json',dict(passed=True,tests=111,skips=0,staging_tests=328,
                original_hashes=PREIMAGE,installed_hashes=staged['hashes'],predecessor_backup=str(PARENT),
                entry_and_market_lot_intersection=True,quantity_only_decreases=True,fixed_geometry_unchanged=True,
                original_deadline_unchanged=True,exchange_writes=0,orders_enabled=False,
                protected_refresh=True,global_flat_verified=True,old_pids=old,child_pid=child.pid,
                ledger_restored=False,app_restarts=0))
        except BaseException:
            if not refreshed:
                for rel in PREIMAGE:shutil.copy2(backup/rel,d.ROOT/rel)
            atomic(backup/'failure.json',dict(entries_stay_paused=True,refresh_started=refreshed))
            raise
        print(json.dumps(dict(backup=str(backup),passed=True,orders_enabled=False)))


if __name__=='__main__':main()
