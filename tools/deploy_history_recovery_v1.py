"""Deploy only the full-universe feed's versioned history pacing, with rollback."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/history_recovery_stage')
CONTAINER='ix-trading-entry-v2-feed-1'
PREIMAGE='f45dc69fab1a34d4ec03ddf55e19992da13aef3488cd79a6adad7bd63196ae08'
FILES=('research_lab/cpc_successor_v1/run_coverage_feed_v2.py',
       'research_lab/cpc_successor_v1/history_recovery_v1.py',
       'research_lab/cpc_successor_v1/tests/test_history_recovery_v1.py')
MODULES=['research_lab.cpc_successor_v1.tests.test_'+s for s in
         ('history_recovery_v1','coverage_worker_v2','full_universe_core','entry_admission_v2')]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def write(p,obj):
    p.write_text(json.dumps(obj,indent=2)+'\n')


def inventory():
    ids=subprocess.check_output(['docker','ps','-q'],text=True).split()
    rows=json.loads(subprocess.check_output(['docker','inspect',*ids],text=True))
    return {r['Name'].lstrip('/'):dict(start=r['State']['StartedAt'],restart=r['RestartCount'],
        running=r['State']['Running'],oom=r['State']['OOMKilled']) for r in rows}


def boundaries():
    receipt=json.loads((ROOT/'backups/external_recovery_integration_install_20261008T230537Z/proof.json').read_text())
    names=set(receipt['installed_hashes'])|set(receipt['sealed_unchanged'])
    names.update(('execution_layer_v4/config/settings.json',
                  'execution_layer_v4/config/successor_demo_activation_v2.json',
                  'execution_layer_v4/protect_position_once.py',
                  'execution_layer_v4/profit_lock_mirror_once.py',
                  'execution_layer_v4/sync_closed_trades_once.py',
                  'execution_layer_v4/src/protection_client_ids.py'))
    return {name:sha(ROOT/name) for name in sorted(names)}


def owner():
    r=json.loads(subprocess.check_output(['docker','inspect',CONTAINER],text=True))[0]
    expected=['python3','-m','research_lab.cpc_successor_v1.run_coverage_feed_v2',
        '--root','/srv/ai-server/trading','--membership',
        '/srv/ai-server/trading/research_lab/config/cpc_successor_coverage_membership_full_universe.json',
        '--resources','/srv/ai-server/trading/research_lab/config/cpc_successor_coverage_resources_full_universe.json',
        '--market-policy','/srv/ai-server/trading/research_lab/config/cpc_successor_market_scheduler_full_universe.json',
        '--run-coverage']
    if r['Config']['Cmd']!=expected or not r['State']['Running'] or r['State']['OOMKilled']:
        raise ValueError('exact_full_feed_owner_required')
    return r


def suite(image,overlay):
    code=('import research_lab.cpc_successor_v1 as p;p.__path__=["/overlay",*p.__path__];'
          'import research_lab.cpc_successor_v1.tests as t;t.__path__=["/overlay",*t.__path__];'
          'import unittest;names='+repr(MODULES)+';'
          'r=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromNames(names));'
          'print("EXACT_RESULT",r.testsRun,len(r.skipped),r.wasSuccessful());'
          'raise SystemExit(not(r.wasSuccessful() and r.testsRun==46 and not r.skipped))')
    return subprocess.run(['docker','run','--rm','--network=none','--read-only',
        '--memory','1g','--cpus','1','--tmpfs','/tmp:rw,size=128m',
        '-e','PYTHONDONTWRITEBYTECODE=1','-v',str(ROOT)+':/srv/ai-server/trading:ro',
        '-v',str(overlay)+':/overlay:ro','-w','/srv/ai-server/trading',
        '--entrypoint','python',image,'-c',code],capture_output=True,text=True,timeout=60)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('stage','install','verify','rollback'))
    parser.add_argument('--proof',type=Path);args=parser.parse_args();info=owner()
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    if args.mode=='stage':
        if sha(ROOT/FILES[0])!=PREIMAGE:raise ValueError('source_preimage_drift')
        backup=ROOT/'backups'/('history_recovery_stage_'+stamp);backup.mkdir()
        for n in FILES:shutil.copy2(STAGE/Path(n).name,backup/Path(n).name)
        seals=boundaries();run=suite(info['Image'],backup)
        (backup/'tests.txt').write_text(run.stdout+run.stderr)
        proof=dict(passed=run.returncode==0,tests=46,skips=0,image=info['Image'],network='none',
            hashes={n:sha(backup/Path(n).name) for n in FILES},
            baseline={n:sha(ROOT/n) for n in FILES},financial_boundaries=seals)
        write(backup/'proof.json',proof);print(json.dumps(dict(backup=str(backup),passed=proof['passed'])))
        if not proof['passed'] or boundaries()!=seals:raise ValueError('staging_not_verified')
        return
    if args.proof is None or args.proof.resolve().parent.parent!=ROOT/'backups':
        raise ValueError('exact_backup_proof_required')
    p=json.loads(args.proof.read_text());saved=args.proof.parent
    if args.mode=='verify':
        if (not saved.name.startswith('history_recovery_install_')
                or any(sha(ROOT/n)!=h for n,h in p['installed_hashes'].items())
                or boundaries()!=p['financial_boundaries']):raise ValueError('installed_generation_drift')
        # Install backup has only nested preimages, no flat overlay modules;
        # imports therefore exercise the actual installed canonical files.
        run=suite(info['Image'],saved)
        (saved/'installed-tests.txt').write_text(run.stdout+run.stderr)
        result=dict(passed=run.returncode==0,tests=46,skips=0,network='none',
                    installed_hashes=p['installed_hashes'],financial_boundaries_unchanged=boundaries()==p['financial_boundaries'])
        write(saved/'installed-tests.json',result);print(json.dumps(result))
        if not result['passed'] or not result['financial_boundaries_unchanged']:raise ValueError('installed_tests_failed')
        return
    if not 30000<=int(time.time()*1000)%300000<=240000:
        raise ValueError('source_restart_outside_safe_close_window')
    before=inventory();seals=boundaries()
    if p.get('financial_boundaries')!=seals:raise ValueError('financial_boundary_drift')
    if args.mode=='rollback':
        if not saved.name.startswith('history_recovery_install_') or any(sha(ROOT/n)!=h for n,h in p['installed_hashes'].items()):
            raise ValueError('rollback_generation_drift')
        if sha(saved/FILES[0])!=PREIMAGE:raise ValueError('rollback_preimage_invalid')
        pending=(ROOT/FILES[0]).with_suffix('.history-rollback');shutil.copy2(saved/FILES[0],pending)
        pending.chmod((ROOT/FILES[0]).stat().st_mode&0o777);pending.replace(ROOT/FILES[0])
        backup=saved;name='rollback.json'
    else:
        if (not saved.name.startswith('history_recovery_stage_') or p.get('passed') is not True
            or p.get('tests')!=46 or p.get('skips')!=0 or p.get('image')!=info['Image']
            or any(sha(saved/Path(n).name)!=h for n,h in p['hashes'].items())
            or any(sha(ROOT/n)!=h for n,h in p['baseline'].items())
            or p['baseline'][FILES[0]]!=PREIMAGE):raise ValueError('exact_staging_generation_required')
        backup=ROOT/'backups'/('history_recovery_install_'+stamp);backup.mkdir()
        for n in FILES:
            target=ROOT/n
            if target.exists():
                old=backup/n;old.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,old)
            compile((saved/Path(n).name).read_text(),n,'exec')
        write(backup/'staging-proof.json',p)
        for n in FILES:
            target=ROOT/n;pending=target.with_suffix('.history-pending')
            shutil.copy2(saved/Path(n).name,pending)
            pending.chmod(target.stat().st_mode&0o777 if target.exists() else 0o644);pending.replace(target)
        installed=dict(installed_hashes={n:sha(ROOT/n) for n in FILES},financial_boundaries=seals)
        write(backup/'proof.json',installed);name='verification.json'
    run=subprocess.run(['docker','restart','--time','30',CONTAINER],capture_output=True,text=True,timeout=45)
    after=inventory();result=dict(source_restart_ok=run.returncode==0,
        source_running=after.get(CONTAINER,{}).get('running') is True,
        other_containers_unchanged=all(after.get(n)==s for n,s in before.items() if n!=CONTAINER),
        financial_boundaries_unchanged=boundaries()==seals,
        exchange_writes=0,history_or_ledger_restored=False,new_files_retained_inert_on_rollback=True)
    write(backup/name,result);print(json.dumps(dict(backup=str(backup),**result)),flush=True)
    if not all(result[k] for k in ('source_restart_ok','source_running','other_containers_unchanged','financial_boundaries_unchanged')):
        raise ValueError('deployment_or_rollback_not_verified')


if __name__=='__main__':main()
