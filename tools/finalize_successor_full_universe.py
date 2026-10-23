"""Finish full scope with operator-confirmed GridLab coordination, not a global bypass."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
from tools import deploy_successor_full_universe as deploy

FILES=('test_successor_full_universe_demo.py','test_successor_full_lost_ack_demo.py',
       'test_successor_full_ui_demo.py','test_successor_full_qa_safety.py',
       'test_successor_full_read_burst.py','verify_successor_full_ui_observations.py',
       'observe_successor_full_owner_delta.py','observe_successor_full_acceptance.py',
       'publish_successor_full_docs.py','finalize_successor_full_universe.py')
REFINEMENTS={'run_coverage_feed_v2.py':'research_lab/cpc_successor_v1/run_coverage_feed_v2.py',
    'test_full_universe_core.py':'research_lab/cpc_successor_v1/tests/test_full_universe_core.py',
    'app.py':'execution_layer_v4/ui/app.py',
    'test_ui_coverage_overview.py':'execution_layer_v4/tests/test_ui_coverage_overview.py'}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirmed-gridlab-claude-work',action='store_true',required=True)
    parser.add_argument('--stage',type=Path,required=True)
    parser.add_argument('--resume-backup',type=Path)
    args=parser.parse_args()
    root=deploy.ROOT;original=root/'backups/successor_full_universe_20261005T221523Z'
    before=deploy.load(original/'before.json');installed=deploy.load(original/'installed.json')
    tested=deploy.load(original/'tests.json');owners=deploy.owners()
    delta={n for n in set(owners)|set(before['owners']) if owners.get(n)!=before['owners'].get(n)}
    if delta!={'gridlab'} or owners['gridlab']['status']!='running' or owners['gridlab']['oom']:
        raise ValueError('only_confirmed_healthy_gridlab_delta_allowed')
    if any(deploy.sha(root/n)!=h for n,h in before['sealed'].items()):raise ValueError('sealed_runtime_drift')
    drift={n for n,h in installed.items() if deploy.sha(root/n)!=h}
    if drift:
        prior=args.resume_backup
        name='tools/test_successor_full_universe_demo.py'
        if (drift!={name} or not prior or prior.resolve().parent!=(root/'backups').resolve()
                or deploy.sha(prior/Path(name).name)!=installed[name]
                or deploy.sha(root/name)!=deploy.sha(args.stage/Path(name).name)):
            raise ValueError('installed_code_drift')
    if not tested['passed'] or tested['hashes']!=installed:raise ValueError('exact_previous_tests_required')
    if deploy.call('app.config',deploy.APP)!=deploy.compose(deploy.load(original/'compose.json')):
        raise ValueError('source_compose_drift')
    if deploy.call('app.get_instance',deploy.APP)['state']!='RUNNING':raise ValueError('source_not_running')
    if deploy.load(root/deploy.POLICY)['orders_enabled'] is not False:raise ValueError('paused_required')
    proof=deploy.load(root/'research_lab/reports/successor_full_actual_ui_demo_identity_verified_20261006.json')
    if proof.get('accepted') is not True:raise ValueError('actual_ui_lost_ack_evidence_required')
    for name in FILES:
        source=args.stage/name;target=root/'tools'/name
        if not source.is_file():raise ValueError('stage_missing:'+name)
        if name not in ('test_successor_full_universe_demo.py','finalize_successor_full_universe.py') and target.exists() and deploy.sha(target)!=deploy.sha(source):
            raise ValueError('unexpected_existing_helper:'+name)
    for name,target in REFINEMENTS.items():
        if not (args.stage/name).is_file():raise ValueError('refinement_stage_missing:'+name)
        compile((args.stage/name).read_text(),name,'exec')
    backup=root/'backups'/('successor_full_finalization_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(mode=0o700)
    deploy.atomic(backup/'coordination.json',dict(original_before_sha256=deploy.sha(original/'before.json'),
        original_owners=before['owners'],current_owners=owners,original_owners_unchanged=False,
        other_owners_unchanged=True,confirmed_exception=['gridlab'],
        operator_confirmation='GridLab üzerinde Claude çalışıyor; trading işini bitir',
        other_project_actions=0))
    for name in FILES:
        target=root/'tools'/name
        if target.exists():shutil.copy2(target,backup/name)
        deploy.install_file(args.stage/name,target)
    for name,relative in REFINEMENTS.items():
        saved=backup/relative;saved.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(root/relative,saved)
        deploy.install_file(args.stage/name,root/relative)
    newhashes={n:deploy.sha(root/n) for n in installed}
    helper_hashes={'tools/'+n:deploy.sha(root/'tools'/n) for n in FILES}
    modules=list(tested['modules'])+['tools.test_successor_full_qa_safety']
    result=subprocess.run(['docker','exec','-w',deploy.CROOT,deploy.MANAGER,'python3','-m','unittest',*modules],
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    (backup/'linux-tests.txt').write_text(result.stdout)
    print(result.stdout,flush=True)
    if result.returncode:raise ValueError('final_regression_failed_entries_remain_paused')
    deploy.atomic(backup/'installed.json',newhashes)
    deploy.atomic(backup/'helpers.json',helper_hashes)
    deploy.atomic(backup/'tests.json',dict(passed=True,hashes=newhashes,modules=modules))
    # Preserve the immutable original evidence; retain exact QA-helper revision separately.
    final_owners=deploy.owners()
    if ({n:v for n,v in final_owners.items() if n!='gridlab'} !=
            {n:v for n,v in owners.items() if n!='gridlab'}
            or final_owners.get('gridlab',{}).get('status')!='running'
            or final_owners.get('gridlab',{}).get('oom')):
        raise ValueError('unconfirmed_container_change_before_enable')
    deploy.atomic(backup/'pre_enable_owners.json',final_owners)
    if any(deploy.sha(root/n)!=h for n,h in before['sealed'].items()):raise ValueError('sealed_drift_before_enable')
    if any(deploy.sha(root/n)!=h for n,h in newhashes.items()):raise ValueError('code_drift_before_enable')
    if any(deploy.sha(root/n)!=h for n,h in helper_hashes.items()):raise ValueError('helper_drift_before_enable')
    # Reload only UI workers; formatting changes in the existing source process
    # take effect on its next normal restart, avoiding a history-bootstrap reset.
    subprocess.run(['docker','exec',deploy.MANAGER,'python3','-m','py_compile',
        *[deploy.CROOT+'/'+p for p in REFINEMENTS.values()]],check=True)
    subprocess.run(['docker','exec','ix-trading-v4-ui-1','python3',
        deploy.CROOT+'/tools/refresh_successor_scope_ui.py'],check=True)
    print(deploy.child('enable',original),flush=True)
    deploy.atomic(backup/'enabled.json',dict(orders_enabled=deploy.load(root/deploy.POLICY)['orders_enabled'],
        original_owners_unchanged=False,confirmed_gridlab_coordination=True,other_owners_unchanged=True,
        original_backup=str(original),finalization_backup=str(backup),exchange_writes_by_helper=0))
    print(json.dumps(dict(backup=str(backup),orders_enabled=True,original_before_preserved=True)),flush=True)

if __name__=='__main__':main()
