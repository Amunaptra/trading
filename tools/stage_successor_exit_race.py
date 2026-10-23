"""Current-image no-network exit race regressions; never installs live code."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_exit_race_stage')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    backup=ROOT/'backups'/('successor_exit_race_staging_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    source=backup/'sources';source.mkdir(parents=True)
    name='test_successor_exit_race_v2.py'
    shutil.copy2(STAGE/name,source/name)
    shutil.copy2(STAGE/Path(__file__).name,backup/Path(__file__).name)
    files=('execution_layer_v4/successor_demo_gateway_v2.py',
           'execution_layer_v4/src/successor_dispatch_v2.py',
           'execution_layer_v4/src/successor_exit_execution_v2.py',
           'execution_layer_v4/src/successor_reservations_v2.py')
    before={rel:sha(ROOT/rel) for rel in files}
    image=subprocess.run(['sudo','docker','inspect','--format','{{.Image}}','ix-trading-v4-manager-1'],
        capture_output=True,text=True,check=True,timeout=15).stdout.strip()
    if not re.fullmatch(r'sha256:[0-9a-f]{64}',image):
        raise ValueError('current_manager_image_required')
    code=("import execution_layer_v4.tests as t,unittest;t.__path__=['/tmp/probe',*t.__path__];"
          "s=unittest.defaultTestLoader.loadTestsFromNames(['execution_layer_v4.tests.test_successor_exit_race_v2',"
          "'execution_layer_v4.tests.test_successor_partial_exit_v2','execution_layer_v4.tests.test_successor_exit_execution_v2']);"
          "r=unittest.TextTestRunner(verbosity=2).run(s);raise SystemExit(0 if r.wasSuccessful() and not r.skipped and r.testsRun==22 else 1)")
    run=subprocess.run(['sudo','docker','run','--rm','--network','none','--memory','256m',
        '--cpus','.5','--user','1000:1000','-v',str(ROOT)+':/srv/ai-server/trading:ro',
        '-v',str(source)+':/tmp/probe:ro','-w','/srv/ai-server/trading',image,'python','-c',code],
        capture_output=True,text=True,timeout=60)
    (backup/'tests.txt').write_text(run.stdout+run.stderr)
    proof=dict(passed=run.returncode==0 and before=={rel:sha(ROOT/rel) for rel in files},
        tests=22 if 'Ran 22 tests' in run.stderr else None,network='none',image=image,
        financial_source_hashes=before,test_sha256=sha(source/name),
        canonical_code_changed=False,exchange_calls=0,financial_writes=0,
        evidence_tier='DETERMINISTIC_RACE_MODEL_NOT_ACTUAL_DEMO',
        actual_partial_exit_proven=False,actual_stop_race_proven=False,
        overall_goal_complete=False,backup=str(backup))
    report=ROOT/'research_lab/reports'/(backup.name+'.json')
    report.write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps(dict(report=str(report),**proof)),flush=True)
    if not proof['passed']:raise SystemExit(1)


if __name__=='__main__':
    main()
