"""UI-only, read-only status diagnosis cutover; no consumer/config/ledger changes."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT=Path('/mnt/SlotEng/Project/trading')
CONTAINER='ix-trading-v4-ui-1'
STAGE=Path('/tmp/successor_ui_status_stage')
FILES=('execution_layer_v4/ui/app.py','execution_layer_v4/ui/static/app.js',
       'execution_layer_v4/tests/test_ui_coverage_overview.py')
PARENT='close_publication_timing_20261006T143212Z'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def command(*args):return subprocess.check_output(args,text=True).strip()
def atomic(path,value):
    pending=path.with_suffix('.pending');pending.write_text(json.dumps(value,indent=2));pending.replace(path)


def reload_ui(*,apply=True):
    # Select only the verified Gunicorn master, never signal Docker/App/NAS.
    code="""import os,signal,json
from pathlib import Path
masters=[]
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  cmd=(p/'cmdline').read_bytes().replace(bytes([0]),b' ').decode()
  if 'gunicorn' in cmd and '--bind 0.0.0.0:8094' in cmd and 'app:app' in cmd:
   if p.name=='1':masters.append(int(p.name))
 except (OSError,UnicodeError):pass
if len(masters)!=1:raise RuntimeError('exact_gunicorn_master_required')
if APPLY:os.kill(masters[0],signal.SIGHUP)
print(json.dumps(dict(master_pid=masters[0],signal='HUP' if APPLY else 'NONE',container_restarted=False)))
"""
    return json.loads(command('sudo','docker','exec',CONTAINER,'python','-c',code.replace('APPLY',str(apply))))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('stage','install','rollback'))
    parser.add_argument('--proof',type=Path);parser.add_argument('--backup',type=Path);args=parser.parse_args()
    if args.mode=='stage':
        parent=json.loads((ROOT/'backups'/PARENT/'proof.json').read_text())
        if sha(ROOT/FILES[0])!=parent['installed_hashes'][FILES[0]]:
            raise ValueError('exact_tested_ui_parent_required')
        image=command('sudo','docker','inspect','--format','{{.Image}}',CONTAINER)
        seal=json.loads((ROOT/'backups/successor_tp_transport_20261006T115816Z/tests.json').read_text())
        modules=list(dict.fromkeys(seal['modules']+['execution_layer_v4.tests.test_ui_coverage_overview']))
        b=ROOT/'backups'/('successor_ui_status_staging_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        b.mkdir();cmd=['sudo','docker','run','--rm','--network','none','--user','1000:1000',
            '-v',str(ROOT)+':/srv/ai-server/trading:ro','-w','/srv/ai-server/trading']
        for rel in FILES:cmd+=['-v',str(STAGE/Path(rel).name)+':/srv/ai-server/trading/'+rel+':ro']
        cmd += [image,'python','-m','unittest',*modules]
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=90)
        log=r.stdout+r.stderr;(b/'tests.txt').write_text(log)
        match=re.search(r'Ran (\d+) tests',log);count=int(match[1]) if match else 0
        passed=r.returncode==0 and count==160 and 'skipped=' not in log
        proof=dict(passed=passed,tests=count,skips=0,modules=modules,image=image,
            baseline={p:sha(ROOT/p) for p in FILES},hashes={p:sha(STAGE/Path(p).name) for p in FILES},
            parent_backup=PARENT,exchange_writes=0,network='none',canonical_code_changed=False)
        atomic(b/'proof.json',proof);print(json.dumps(dict(proof=str(b/'proof.json'),**proof)),flush=True)
        if not passed:raise SystemExit(1)
        return
    if args.mode=='rollback':
        b=args.backup
        if b is None or b.resolve().parent!=ROOT/'backups':raise ValueError('exact_backup_required')
        proof=json.loads((b/'proof.json').read_text())
        for rel in FILES:
            if sha(ROOT/rel)!=proof['installed_hashes'][rel] or sha(b/rel)!=proof['original_hashes'][rel]:
                raise ValueError('rollback_drift')
        for rel in FILES:shutil.copy2(b/rel,ROOT/rel)
        print(json.dumps(reload_ui()));return
    proof=json.loads(args.proof.read_text())
    if not proof.get('passed') or proof.get('skips')!=0 or proof.get('tests')!=160:
        raise ValueError('staging_tests_required')
    for rel in FILES:
        if sha(ROOT/rel)!=proof['baseline'][rel] or sha(STAGE/Path(rel).name)!=proof['hashes'][rel]:
            raise ValueError('staging_drift')
    reload_ui(apply=False)
    unchanged={r:sha(ROOT/r) for r in ('execution_layer_v4/config/settings.json',
        'execution_layer_v4/config/successor_demo_activation_v2.json','execution_layer_v4/successor_demo_consumer_v2.py')}
    b=ROOT/'backups'/('successor_ui_status_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir()
    shutil.copy2(args.proof,b/'staging-proof.json')
    for rel in FILES:
        saved=b/rel;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,saved)
    try:
        for rel in FILES:
            target=ROOT/rel;pending=target.with_suffix('.ui-status-pending')
            shutil.copy2(STAGE/Path(rel).name,pending);pending.chmod(target.stat().st_mode&0o777);pending.replace(target)
        refresh=reload_ui()
        if any(sha(ROOT/r)!=h for r,h in unchanged.items()):raise ValueError('authority_boundary_drift')
        atomic(b/'proof.json',dict(passed=True,tests=proof['tests'],skips=0,
            original_hashes=proof['baseline'],installed_hashes=proof['hashes'],boundary_hashes=unchanged,
            parent_backup=PARENT,exchange_writes=0,container_restarts=0,refresh=refresh,
            status_errors_not_exchange_disconnect=True))
    except BaseException:
        for rel in FILES:shutil.copy2(b/rel,ROOT/rel)
        reload_ui();raise
    print(json.dumps(dict(backup=str(b),**refresh)),flush=True)


if __name__=='__main__':main()
