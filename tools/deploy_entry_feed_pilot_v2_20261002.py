"""Scoped pilot deploy helper, executed with sudo on .197. No existing app update."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

ROOT=Path('/mnt/SlotEng/Project/trading')
APP='trading-entry-v2'
SOURCES=[
 'research_lab/cpc_successor_v1/entry_context_v2.py',
 'research_lab/cpc_successor_v1/run_entry_market_probe_v2.py',
 'research_lab/cpc_successor_v1/run_entry_feed_v2.py',
 'research_lab/cpc_successor_v1/tests/test_entry_feed_v2.py',
 'research_lab/config/cpc_successor_entry_feed_pilot_v2.json',
 'deploy/truenas/cpc_successor_entry_feed_pilot_v2_app.json']
DOCS=['docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md',
 'docs/arch/cpc_successor_v1/ENTRY_ADMISSION_V2_IMPLEMENTATION.md',
 'docs/arch/cpc_successor_v1/CPC_SUCCESSOR_ARCHITECTURE_MAP_V1.md',
 'docs/arch/cpc_successor_v1/ENTRY_FEED_PILOT_V2_IMPLEMENTATION.md']
DEPENDENCIES=['research_lab/config/cpc_successor_entry_window_v2.json',
 'research_lab/cpc_successor_v1/entry_window_v2.py',
 'research_lab/cpc_successor_v1/entry_admission_v2.py']
PROTECTED=['ix-trading-collector-1','ix-trading-shared-public-capture-1',
 'ix-trading-v4-manager-1','ix-trading-v4-sync-1',
 'ix-trading-successor-capture-1','ix-trading-successor-sweep-1']
def output(args):return subprocess.check_output(args,text=True)
def call(method,*args):return json.loads(output(['midclt','call',method,*args]))
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
def starts():return output(['docker','inspect',*PROTECTED,'--format','{{.Name}} {{.State.StartedAt}} {{.RestartCount}}'])
def main():
 p=argparse.ArgumentParser();p.add_argument('mode',choices=['backup','install','activate','verify']);p.add_argument('--backup',type=Path);p.add_argument('--stage',type=Path);p.add_argument('--docs',action='store_true');a=p.parse_args()
 if a.mode=='backup':
  if any(row['name']==APP for row in call('app.query')):raise RuntimeError('pilot_app_already_exists')
  available=int(next(s.split()[1] for s in Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:')))
  if available<2097152:raise RuntimeError('less_than_2GiB_available')
  b=ROOT/'backups'/('entry_feed_pilot_v2_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir(exist_ok=False)
  names=SOURCES+DOCS
  with tarfile.open(b/'source-before.tar','w') as archive:
   for name in names:
    if (ROOT/name).exists():archive.add(ROOT/name,arcname=name)
  (b/'before-hashes.json').write_text(json.dumps({n:digest(ROOT/n) for n in names},indent=2))
  (b/'dependencies.json').write_text(json.dumps({n:digest(ROOT/n) for n in DEPENDENCIES},indent=2))
  (b/'protected-starts.txt').write_text(starts())
  (b/'new-files.json').write_text(json.dumps([n for n in names if not (ROOT/n).exists()],indent=2))
  print(json.dumps({'backup':str(b),'available_kib':available}));return
 b=a.backup
 if b is None or b.parent.resolve()!= (ROOT/'backups').resolve():raise RuntimeError('exact_backup_required')
 prior=json.loads((b/'before-hashes.json').read_text())
 installed_path=b/'installed-hashes.json'
 installed=json.loads(installed_path.read_text()) if installed_path.exists() else {}
 if a.mode=='install':
  if a.stage is None or not a.stage.is_dir():raise RuntimeError('stage_required')
  names=DOCS if a.docs else SOURCES
  for n in names:
   if not (a.stage/n).is_file():raise RuntimeError('staged_missing:'+n)
   if digest(ROOT/n) not in (installed.get(n,prior[n]),digest(a.stage/n)):raise RuntimeError('concurrent_edit:'+n)
  for n in names:
   (ROOT/n).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(a.stage/n,ROOT/n)
   installed[n]=digest(ROOT/n)
  installed_path.write_text(json.dumps(installed,indent=2))
  print(json.dumps({'installed':names}));return
 if starts() != (b/'protected-starts.txt').read_text():raise RuntimeError('protected_starts_changed')
 for n,h in json.loads((b/'dependencies.json').read_text()).items():
  if digest(ROOT/n)!=h:raise RuntimeError('dependency_changed:'+n)
 if a.mode=='activate':
  if any(row['name']==APP for row in call('app.query')):raise RuntimeError('pilot_app_already_exists')
  for n in ('research_lab/runtime/entry_v2_pilot/empty-v4','data_lake/cpc_successor/entry_v2_pilot'):(ROOT/n).mkdir(parents=True,exist_ok=True)
  payload=json.loads((ROOT/'deploy/truenas/cpc_successor_entry_feed_pilot_v2_app.json').read_text())
  job=call('app.create',json.dumps(payload));(b/'create-job.json').write_text(json.dumps(job));print(json.dumps({'create_job':job}))
 else:print(json.dumps({'protected_starts_unchanged':True,'dependency_hashes_unchanged':True}))
if __name__=='__main__':main()
