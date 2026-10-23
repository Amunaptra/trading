"""Stage and install operations-only namespace checks; zero financial API calls."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_writer_namespace_stage')
FILES = ('successor_writer_namespace.py', 'test_successor_writer_namespace.py',
         'test_successor_parallel_demo.py', 'test_successor_frozen_limit_demo.py',
         'test_successor_tp_limit_capability.py')
TESTS = ('tools.test_successor_writer_namespace', 'tools.test_successor_parallel_demo_safety')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    backup = ROOT/'backups'/('successor_writer_namespace_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    source = backup/'sources'
    source.mkdir(parents=True)
    originals = {}
    for name in FILES:
        shutil.copy2(STAGE/name, source/name)
        target = ROOT/'tools'/name
        originals[name] = sha(target) if target.exists() else None
        if target.exists():
            (backup/'originals').mkdir(exist_ok=True)
            shutil.copy2(target, backup/'originals'/name)
    shutil.copy2(ROOT/'tools/test_successor_parallel_demo_safety.py', source/'test_successor_parallel_demo_safety.py')
    shutil.copy2(STAGE/Path(__file__).name, backup/Path(__file__).name)
    protected = ['execution_layer_v4/'+s for s in ('successor_demo_consumer_v2.py',
        'successor_demo_gateway_v2.py', 'src/successor_dispatch_v2.py',
        'src/successor_demo_transport_v2.py', 'config/settings.json',
        'config/successor_demo_activation_v2.json')]
    before = {rel:sha(ROOT/rel) for rel in protected}
    image = subprocess.run(['sudo','docker','inspect','--format','{{.Image}}','ix-trading-v4-manager-1'],
                           capture_output=True,text=True,check=True,timeout=15).stdout.strip()
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', image):
        raise ValueError('exact_manager_image_required')
    code = ("import tools,unittest;tools.__path__=['/tmp/probe',*tools.__path__];"
            f"s=unittest.defaultTestLoader.loadTestsFromNames({TESTS!r});"
            "r=unittest.TextTestRunner(verbosity=2).run(s);"
            "raise SystemExit(0 if r.wasSuccessful() and not r.skipped and r.testsRun==41 else 1)")
    run = subprocess.run(['sudo','docker','run','--rm','--network','none','--memory','256m',
        '--cpus','.5','--user','1000:1000','-v',str(ROOT)+':/srv/ai-server/trading:ro',
        '-v',str(source)+':/tmp/probe:ro','-w','/srv/ai-server/trading',image,'python','-c',code],
        capture_output=True,text=True,timeout=60)
    (backup/'staging-tests.txt').write_text(run.stdout+run.stderr)
    proof = dict(backup=str(backup),image=image,staging_tests=41,network='none',
        originals=originals,hashes={name:sha(source/name) for name in FILES},
        financial_boundary_hashes=before,exchange_calls=0,container_restarts=0,
        installed=False,passed=False)
    def save():
        (backup/'proof.json').write_text(json.dumps(proof,indent=2)+'\n')
        (ROOT/'research_lab/reports'/(backup.name+'.json')).write_text(json.dumps(proof,indent=2)+'\n')
    save()
    if run.returncode != 0 or before != {rel:sha(ROOT/rel) for rel in protected}:
        raise ValueError('networknone_stage_failed_no_install')
    if originals != {name:sha(ROOT/'tools'/name) if (ROOT/'tools'/name).exists() else None for name in FILES}:
        raise ValueError('operations_preimage_drift_no_install')
    for name in FILES:
        target=ROOT/'tools'/name
        pending=target.with_name(target.name+'.namespace-pending')
        shutil.copy2(source/name,pending)
        os.replace(pending,target)
    proof['installed']=True
    # These calls read procfs only. In particular, they do not run a test's main.
    check="from tools.successor_writer_namespace import require_manager_namespace; print(require_manager_namespace())"
    probes={}
    for container in ('ix-trading-v4-manager-1','ix-trading-v4-sync-1'):
        result=subprocess.run(['sudo','docker','exec','-w','/srv/ai-server/trading',container,
            'python','-c',check],capture_output=True,text=True,timeout=15)
        probes[container]=dict(returncode=result.returncode,
            accepted=result.returncode==0 and result.stdout.strip().isdigit(),
            rejected_namespace='run_financial_maintenance_inside_actual_v4_manager_namespace' in result.stderr)
    proof['readonly_namespace_probes']=probes
    proof['passed']=(probes['ix-trading-v4-manager-1']['accepted']
        and probes['ix-trading-v4-sync-1']['rejected_namespace']
        and before=={rel:sha(ROOT/rel) for rel in protected}
        and proof['hashes']=={name:sha(ROOT/'tools'/name) for name in FILES})
    save()
    print(json.dumps(proof),flush=True)
    if not proof['passed']:
        raise ValueError('operations_installed_but_namespace_acceptance_incomplete')


if __name__=='__main__':
    main()
