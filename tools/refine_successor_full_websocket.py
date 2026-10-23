"""Apply the two-file full-scope WS refinement under the original rollback seal."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, '/mnt/SlotEng/Project/trading')
from tools.deploy_successor_full_universe import ROOT, POLICY, APP, SEALED, call, load, sha, owners, install_file, atomic

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup',type=Path,required=True)
    args=parser.parse_args(); backup=args.backup
    if backup.resolve().parent != (ROOT/'backups').resolve():
        raise ValueError('exact_backup_required')
    before=load(backup/'before.json'); installed=load(backup/'installed.json')
    if (call('app.get_instance',APP)['state']!='STOPPED'
            or load(ROOT/POLICY).get('orders_enabled') is not False
            or owners()!=before['owners']
            or any(sha(ROOT/n)!=before['sealed'][n] for n in SEALED)
            or any(sha(ROOT/n)!=seal for n,seal in installed.items())):
        raise ValueError('paused_stopped_exact_installed_ownership_required')
    names={'research_lab/cpc_successor_v1/run_coverage_feed_v2.py':Path('/tmp/full_run_coverage_feed_v2.py'),
           'research_lab/cpc_successor_v1/tests/test_full_universe_core.py':Path('/tmp/full_test_full_universe_core.py')}
    if (backup/'websocket-refinement.json').exists():
        raise ValueError('refinement_already_applied')
    for name,path in names.items():
        if name not in installed or not path.is_file():raise ValueError('exact_refinement_stage_required')
        compile(path.read_text(),str(path),'exec')
    atomic(backup/'websocket-refinement.json',dict(previous_installed=installed,
        changed={name:sha(path) for name,path in names.items()},ledger_preserved=True))
    for name,path in names.items():install_file(path,ROOT/name)
    atomic(backup/'installed.json',{name:sha(ROOT/name) for name in installed})
    atomic(backup/'tests.json',dict(passed=False,reason='websocket_refinement_requires_linux_retest'))
    print('full_only_websocket_refinement_installed_entries_paused_retest_required')

if __name__=='__main__':main()
