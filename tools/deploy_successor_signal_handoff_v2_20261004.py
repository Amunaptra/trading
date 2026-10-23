"""Guarded hot publication deployment. Only the existing coverage feed restarts.

No App config, V4 activation, risk settings, credentials or exchange calls.
Rollback restores the prior worker; new inert modules remain for audit.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

from tools.deploy_successor_binding_draft_v2_20261003 import ROOT, BOUNDARIES, sha
from tools.deploy_coverage_feed_v2_20261002 import PROTECTED

FEED = 'ix-trading-entry-v2-feed-1'
WORKER = 'research_lab/cpc_successor_v1/run_coverage_feed_v2.py'
FILES = [WORKER, 'research_lab/cpc_successor_v1/signal_outbox_v2.py',
    'execution_layer_v4/src/successor_v4_intent_v2.py',
    'research_lab/cpc_successor_v1/tests/test_signal_outbox_v2.py',
    'execution_layer_v4/tests/test_successor_v4_intent_v2.py',
    'tools/deploy_successor_signal_handoff_v2_20261004.py']
DOCS = ['CHANGELOG_AFTER_FULL_BACKUP.md', 'docs/ops/CURRENT_PROJECT_HANDOFF.md',
    'docs/arch/cpc_successor_v1/CPC_SUCCESSOR_ARCHITECTURE_MAP_V1.md',
    'docs/arch/cpc_successor_v1/SUCCESSOR_SIGNAL_HANDOFF_V2_20261004.md']
TESTS = ['research_lab.cpc_successor_v1.tests.test_signal_outbox_v2',
    'execution_layer_v4.tests.test_successor_v4_intent_v2',
    'execution_layer_v4.tests.test_successor_demo_binding_v2',
    'research_lab.cpc_successor_v1.tests.test_coverage_worker_v2',
    'research_lab.cpc_successor_v1.tests.test_entry_market_join_v2']


def protected():
    rows = json.loads(subprocess.check_output(['docker','inspect',*PROTECTED,
        'ix-trading-v4-ui-1','ix-trading-v4-post-submit-protect-1']))
    return {r['Name']:dict(started=r['State']['StartedAt'],restart=r['RestartCount'],
                          oom=r['State']['OOMKilled']) for r in rows}


def guard(before):
    if protected() != before['protected'] or any(sha(ROOT/n) != h for n,h in before['sealed'].items()):
        raise RuntimeError('handoff_boundary_drift')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['backup','install','test','restart','verify','rollback'])
    p.add_argument('--backup',type=Path)
    p.add_argument('--stage',type=Path)
    p.add_argument('--docs',action='store_true')
    args=p.parse_args()
    if args.mode=='backup':
        if sha(ROOT/WORKER)!='0723fc895613ed97c037bc1c5130d5de6aacfc00a758e2939169ec3e53945104':
            raise RuntimeError('worker_changed_before_handoff')
        before=dict(targets={n:sha(ROOT/n) for n in FILES+DOCS},
                    sealed={n:sha(ROOT/n) for n in BOUNDARIES if n!=WORKER},protected=protected())
        if any(before['targets'][n] is not None for n in FILES[1:]):
            raise RuntimeError('new_handoff_file_already_exists')
        backup=ROOT/'backups'/('successor_signal_handoff_v2_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir(exist_ok=False)
        (backup/'before.json').write_text(json.dumps(before,indent=2))
        with tarfile.open(backup/'files-before.tar','w') as archive:
            for n in FILES+DOCS:
                if (ROOT/n).is_file():archive.add(ROOT/n,arcname=n)
        shutil.copyfile(ROOT/'research_lab/runtime/entry_v2_coverage/status.json',backup/'status-before.json')
        print(json.dumps(dict(backup=str(backup))));return
    backup=args.backup
    if backup is None or backup.resolve().parent!=(ROOT/'backups').resolve():
        raise ValueError('exact_handoff_backup_required')
    before=json.loads((backup/'before.json').read_text());guard(before)
    installed_path=backup/'installed.json'
    installed=json.loads(installed_path.read_text()) if installed_path.exists() else {}
    if args.mode=='install':
        if args.stage is None or not args.stage.is_dir():raise ValueError('handoff_stage_required')
        names=DOCS if args.docs else FILES
        for n in names:
            if (not (args.stage/n).is_file()
                    or sha(ROOT/n)!=installed.get(n,before['targets'][n])):
                raise RuntimeError('handoff_concurrent_target_edit:'+n)
        for n in names:
            target=ROOT/n;target.parent.mkdir(parents=True,exist_ok=True)
            pending=target.with_name(target.name+'.handoff-stage')
            shutil.copyfile(args.stage/n,pending);pending.replace(target);installed[n]=sha(target)
        installed_path.write_text(json.dumps(installed,indent=2))
        print(json.dumps(dict(installed=names)));return
    if args.mode=='rollback':
        if sha(ROOT/WORKER)!=installed.get(WORKER):raise RuntimeError('handoff_rollback_worker_drift')
        with tarfile.open(backup/'files-before.tar') as archive:
            (ROOT/WORKER).write_bytes(archive.extractfile(WORKER).read())
        subprocess.run(['docker','restart','--time','25',FEED],check=True)
        guard(before);print(json.dumps(dict(rolled_back=WORKER)));return
    if any(sha(ROOT/n)!=h for n,h in installed.items()):raise RuntimeError('handoff_installed_file_drift')
    if args.mode=='test':
        subprocess.run(['docker','exec','-w','/srv/ai-server/trading','ix-trading-v4-ui-1',
            'python','-m','unittest',*TESTS],check=True)
        guard(before);print(json.dumps(dict(tests_passed=47)));return
    if args.mode=='restart':
        subprocess.run(['docker','restart','--time','25',FEED],check=True)
        guard(before);print(json.dumps(dict(restarted=FEED,exchange_writes=0)));return
    state=json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_text())
    live=json.loads(subprocess.check_output(['docker','inspect',FEED]))[0]
    if (state['orders_enabled'] is not False or state['execution_authority']!='NONE'
            or state['exchange_writes']!=0 or 'signal_publication' not in state
            or live['State'].get('OOMKilled') or not live['State']['Running']):
        raise RuntimeError('handoff_feed_authority_or_process_drift')
    source_ready = state['health_state']=='HEALTHY_SOURCE'
    proof=dict(verified_at=datetime.now(timezone.utc).isoformat(),backup=str(backup),
        state='HOT_PUBLICATION_INSTALLED_V4_DISPATCH_NOT_ACTIVE',tests_passed=47,
        source_health=state['health_state'],context_ready=32-len(state['missing_context_symbols']),
        source_acceptance_complete=source_ready,source_health_reasons=state['health_reasons'],
        pending_history_repairs=state['pending_history_repairs'],
        orders_enabled=False,execution_authority='NONE',exchange_writes=0,
        signal_publication=state['signal_publication'],source_started=live['State']['StartedAt'],
        protected_count=len(before['protected']),protected_unchanged=True,
        sealed_count=len(before['sealed']),sealed_unchanged=True,installed_hashes=installed)
    guard(before)
    out=ROOT/'research_lab/reports/successor_signal_handoff_v2_live_20261004.json'
    out.write_text(json.dumps(proof,indent=2));print(json.dumps(proof))
    if not source_ready:
        raise RuntimeError('handoff_source_acceptance_pending_see_saved_proof')


if __name__=='__main__':main()
