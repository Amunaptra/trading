"""Read-only UI funding disclosure; preserve financial amounts and services."""
from datetime import datetime,timezone
import hashlib,json,os,re,shutil,subprocess
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/ui_funding_basis_stage')
BASE={'execution_layer_v4/ui/app.py':'300d1940d840c379374637945785962320757020c546eb198fa28f7f5494d2a9',
      'execution_layer_v4/ui/static/app.js':'933d56e895ed65d53452790053c4c864c540187a19b308d0aaa18fd1460dfe4e'}
FILES=[*BASE,'execution_layer_v4/tests/test_ui_funding_basis.py']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    for p,h in BASE.items():
        if sha(ROOT/p)!=h:raise ValueError('preimage_drift:'+p)
    b=ROOT/'backups'/('ui_funding_basis_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir()
    sources=b/'source';sources.mkdir()
    for p in FILES:shutil.copy2(STAGE/Path(p).name,sources/Path(p).name)
    shutil.copy2(__file__,b/Path(__file__).name)
    baseline={p:sha(ROOT/p) if (ROOT/p).exists() else None for p in FILES}
    boundary=['execution_layer_v4/'+p for p in ['successor_demo_consumer_v2.py','successor_demo_gateway_v2.py',
        'src/successor_dispatch_v2.py','src/successor_demo_transport_v2.py','config/settings.json','config/successor_demo_activation_v2.json']]
    seals={p:sha(ROOT/p) for p in boundary}
    image=subprocess.check_output(['docker','inspect','--format={{.Image}}','ix-trading-v4-ui-1'],text=True).strip()
    seal=json.loads((ROOT/'backups/successor_tp_transport_20261006T115816Z/tests.json').read_text())
    modules=list(dict.fromkeys(seal['modules']+['execution_layer_v4.tests.test_ui_coverage_overview','execution_layer_v4.tests.test_ui_funding_basis']))
    cmd=['docker','run','--rm','--network','none','--memory','512m','--cpus','1','--user','1000:1000',
        '-v',str(ROOT)+':/srv/ai-server/trading:ro','-w','/srv/ai-server/trading']
    # A new file cannot be bind-created below an existing read-only bind.
    # Overlay only the cold test directory, not the production root.
    overlay=b/'test-overlay'
    shutil.copytree(ROOT/'execution_layer_v4/tests',overlay,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    shutil.copy2(sources/'test_ui_funding_basis.py',overlay/'test_ui_funding_basis.py')
    cmd+=['-v',str(overlay)+':/srv/ai-server/trading/execution_layer_v4/tests:ro']
    for p in BASE:cmd+=['-v',str(sources/Path(p).name)+':/srv/ai-server/trading/'+p+':ro']
    run=subprocess.run(cmd+[image,'python','-m','unittest',*modules],capture_output=True,text=True,timeout=90)
    log=run.stdout+run.stderr;(b/'linux-tests.txt').write_text(log)
    match=re.search(r'Ran (\d+) tests',log);count=int(match[1]) if match else 0
    if run.returncode or count<165 or 'skipped=' in log:raise ValueError('full_staging_failed:'+log[-3500:])
    for p,h in baseline.items():
        if (sha(ROOT/p) if (ROOT/p).exists() else None)!=h:raise ValueError('preinstall_drift:'+p)
    for p in FILES:
        target=ROOT/p
        if target.exists():
            saved=b/'originals'/p;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,saved)
        pending=target.with_name(target.name+'.funding-stage');shutil.copyfile(sources/Path(p).name,pending)
        reference=target if target.exists() else ROOT/'execution_layer_v4/tests/test_ui_coverage_overview.py'
        shutil.copystat(reference,pending);os.chown(pending,reference.stat().st_uid,reference.stat().st_gid)
        os.replace(pending,target)
        if p.endswith('.py'):compile(target.read_text(),p,'exec')
    from tools.deploy_successor_ui_status import reload_ui
    refresh=reload_ui()
    proof=dict(backup=str(b),tests=count,skips=0,modules=modules,image=image,network='none',
        original_hashes=baseline,installed_hashes={p:sha(ROOT/p) for p in FILES},boundary_hashes=seals,
        boundary_unchanged=all(sha(ROOT/p)==h for p,h in seals.items()),refresh=refresh,
        financial_records_changed=False,exchange_writes=0,container_restarts=0,
        funding_settlement_implemented=False)
    (b/'proof.json').write_text(json.dumps(proof,indent=2)+'\n')
    (ROOT/'research_lab/reports'/(b.name+'.json')).write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps(proof),flush=True)
    if not proof['boundary_unchanged']:raise ValueError('financial_boundary_drift')

if __name__=='__main__':main()
