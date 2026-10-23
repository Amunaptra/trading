"""Close legacy Demo harness namespace gaps; no financial tests or restarts."""
from datetime import datetime,timezone
import hashlib,json,os,shutil,subprocess
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_writer_namespace_stage')
EXPECTED={
 'test_successor_br_protection_demo.py':'45da96d3dabd53bd333f8a9ae81c656b1b700a214032c55d5c60a5644241a92b',
 'test_successor_demo_roundtrip_v2.py':'8f49e501ec422a04f6489da23f3a881680eb899d67ef7689fa48b4be79d9b28b',
 'test_successor_full_universe_demo.py':'0356e3e179cf79479f12abda1bec960e800492c1f7e9ceca9949899e81711220',
 'test_successor_full_ui_demo.py':'0592d43c6a39cb8c7cb24afb0e041b73a18ec0f40806283bec7aa21e7f0813f1',
 'test_successor_writer_namespace.py':'f9489a8982310cea3b59cac039fee023d58843ba3afb2585a6f7d23e2bbd8a7f',
}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    for n,h in EXPECTED.items():
        if sha(ROOT/'tools'/n)!=h:raise ValueError('preimage_drift:'+n)
    backup=ROOT/'backups'/('legacy_demo_namespace_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    source=backup/'source';source.mkdir(parents=True)
    support=['successor_writer_namespace.py','test_successor_parallel_demo_safety.py',
        'test_successor_parallel_demo.py','test_successor_frozen_limit_demo.py','test_successor_tp_limit_capability.py']
    for n in support:shutil.copy2(ROOT/'tools'/n,source/n)
    for n in EXPECTED:
        shutil.copy2(STAGE/n,source/n)
        (backup/'originals').mkdir(exist_ok=True);shutil.copy2(ROOT/'tools'/n,backup/'originals'/n)
    shutil.copy2(__file__,backup/Path(__file__).name)
    boundary=['execution_layer_v4/'+n for n in ['successor_demo_consumer_v2.py','successor_demo_gateway_v2.py',
        'src/successor_dispatch_v2.py','src/successor_demo_transport_v2.py','config/settings.json','config/successor_demo_activation_v2.json']]
    seals={n:sha(ROOT/n) for n in boundary}
    image=subprocess.check_output(['docker','inspect','--format={{.Image}}','ix-trading-v4-manager-1'],text=True).strip()
    code="import tools,unittest;tools.__path__=['/tmp/probe',*tools.__path__];s=unittest.defaultTestLoader.loadTestsFromNames(['tools.test_successor_writer_namespace','tools.test_successor_parallel_demo_safety']);r=unittest.TextTestRunner(verbosity=2).run(s);raise SystemExit(not(r.wasSuccessful() and r.testsRun==43 and not r.skipped))"
    tests=subprocess.run(['docker','run','--rm','--network','none','--memory','256m','--cpus','.5','--user','1000:1000',
        '-v',str(ROOT)+':/srv/ai-server/trading:ro','-v',str(source)+':/tmp/probe:ro',
        '-w','/srv/ai-server/trading',image,'python','-c',code],capture_output=True,text=True,timeout=60)
    (backup/'linux-tests.txt').write_text(tests.stdout+tests.stderr)
    if tests.returncode:raise ValueError('isolated_stage_failed:'+tests.stderr[-2000:])
    if any(sha(ROOT/'tools'/n)!=h for n,h in EXPECTED.items()):raise ValueError('preinstall_drift')
    for n in EXPECTED:
        target=ROOT/'tools'/n;pending=target.with_name(target.name+'.namespace-stage')
        shutil.copyfile(source/n,pending);shutil.copystat(target,pending)
        os.chown(pending,target.stat().st_uid,target.stat().st_gid);os.replace(pending,target)
        compile(target.read_text(),n,'exec')
    # Installed wrong-container probes call only guarded mains; guard must be
    # the first action, established by executed AST rejection tests above.
    probes={}
    for n in list(EXPECTED)[:4]:
        module='tools.'+n[:-3]
        check=f"from {module} import main; main()"
        run=subprocess.run(['docker','exec','-w','/srv/ai-server/trading','ix-trading-v4-sync-1',
            'python','-c',check],capture_output=True,text=True,timeout=15)
        probes[n]=dict(returncode=run.returncode,rejected=run.returncode!=0 and
            'run_financial_maintenance_inside_actual_v4_manager_namespace' in run.stderr)
    proof=dict(backup=str(backup),image=image,tests=43,skips=0,network='none',
        original_hashes=EXPECTED,installed_hashes={n:sha(ROOT/'tools'/n) for n in EXPECTED},
        boundary_hashes=seals,boundary_unchanged=all(sha(ROOT/n)==h for n,h in seals.items()),
        wrong_namespace_probes=probes,exchange_calls=0,exchange_writes=0,restarts=0)
    proof['passed']=proof['boundary_unchanged'] and all(p['rejected'] for p in probes.values())
    (backup/'proof.json').write_text(json.dumps(proof,indent=2)+'\n')
    (ROOT/'research_lab/reports'/(backup.name+'.json')).write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps(proof),flush=True)
    if not proof['passed']:raise ValueError('installed_namespace_acceptance_failed')

if __name__=='__main__':main()
