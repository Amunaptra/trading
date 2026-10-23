"""Scoped current-market integration, ONLY app trading-entry-v2 may restart."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

ROOT=Path('/mnt/SlotEng/Project/trading');CONTAINER_ROOT=Path('/srv/ai-server/trading');APP='trading-entry-v2'
SOURCES=['research_lab/cpc_successor_v1/run_entry_feed_v2.py',
 'research_lab/cpc_successor_v1/entry_market_capture_v2.py',
 'research_lab/cpc_successor_v1/entry_market_scheduler_v2.py',
 'research_lab/cpc_successor_v1/run_entry_market_transport_probe_v2.py',
 'research_lab/cpc_successor_v1/tests/test_entry_market_scheduler_v2.py',
 'research_lab/cpc_successor_v1/tests/test_entry_feed_v2.py',
 'research_lab/config/cpc_successor_entry_feed_pilot_v2.json',
 'research_lab/config/cpc_successor_market_scheduler_v2.json',
 'deploy/truenas/cpc_successor_entry_feed_pilot_v2_app.json']
DOCS=['docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md',
 'docs/arch/cpc_successor_v1/CPC_SUCCESSOR_ARCHITECTURE_MAP_V1.md',
 'docs/arch/cpc_successor_v1/ENTRY_MARKET_SCHEDULER_V2_IMPLEMENTATION.md']
DEPENDENCIES=['research_lab/cpc_successor_v1/entry_window_v2.py',
 'research_lab/cpc_successor_v1/entry_market_join_v2.py',
 'research_lab/config/cpc_successor_entry_window_v2.json',
 'execution_layer_v4/src/binance_client.py','research_lab/alpha_program_v1/cpc_v4_gateway.py']
PROTECTED=['ix-trading-collector-1','ix-trading-shared-public-capture-1','ix-trading-v4-manager-1',
 'ix-trading-v4-sync-1','ix-trading-successor-capture-1','ix-trading-successor-sweep-1']
def output(args):return subprocess.check_output(args,text=True)
def call(method,*args):return json.loads(output(['midclt','call',method,*args]))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
def starts():return output(['docker','inspect',*PROTECTED,'--format','{{.Name}} {{.State.StartedAt}} {{.RestartCount}}'])
def main():
 parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['backup','install','activate','verify'])
 parser.add_argument('--stage',type=Path);parser.add_argument('--backup',type=Path);parser.add_argument('--docs',action='store_true');args=parser.parse_args()
 if args.mode=='backup':
  b=ROOT/'backups'/('entry_market_scheduler_v2_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir(exist_ok=False)
  with tarfile.open(b/'source-before.tar','w') as archive:
   for n in SOURCES+DOCS:
    if (ROOT/n).exists():archive.add(ROOT/n,arcname=n)
  (b/'before-hashes.json').write_text(json.dumps({n:sha(ROOT/n) for n in SOURCES+DOCS},indent=2))
  (b/'dependencies.json').write_text(json.dumps({n:sha(ROOT/n) for n in DEPENDENCIES},indent=2))
  (b/'new-files.json').write_text(json.dumps([n for n in SOURCES+DOCS if not (ROOT/n).exists()],indent=2))
  (b/'protected-starts.txt').write_text(starts())
  (b/'app-config-before.json').write_text(json.dumps(call('app.config',APP),indent=2))
  print(json.dumps({'backup':str(b)}));return
 b=args.backup
 if b is None or b.parent.resolve()!=(ROOT/'backups').resolve():raise RuntimeError('exact_backup_required')
 if starts()!=(b/'protected-starts.txt').read_text():raise RuntimeError('protected_start_drift')
 for n,h in json.loads((b/'dependencies.json').read_text()).items():
  if sha(ROOT/n)!=h:raise RuntimeError('sealed_dependency_drift:'+n)
 if args.mode=='install':
  if args.stage is None or not args.stage.is_dir():raise RuntimeError('stage_required')
  prior=json.loads((b/'before-hashes.json').read_text());installed_path=b/'installed-hashes.json'
  installed=json.loads(installed_path.read_text()) if installed_path.exists() else {}
  names=DOCS if args.docs else SOURCES
  for n in names:
   if not (args.stage/n).is_file():raise RuntimeError('missing_stage:'+n)
   if sha(ROOT/n) not in (installed.get(n,prior[n]),sha(args.stage/n)):raise RuntimeError('concurrent_edit:'+n)
  for n in names:
   (ROOT/n).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(args.stage/n,ROOT/n);installed[n]=sha(ROOT/n)
  installed_path.write_text(json.dumps(installed,indent=2));print(json.dumps({'installed':names}));return
 if args.mode=='activate':
  # Derive the existing credential bind without printing or copying credentials.
  settings=json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text())
  if settings.get('base_url','').rstrip('/')!='https://demo-fapi.binance.com':raise RuntimeError('demo_host_required')
  env=Path(settings.get('env_file',''))
  if not env.is_absolute():raise RuntimeError('credential_owner_absolute_required')
  if env.is_relative_to(CONTAINER_ROOT):relative=env.relative_to(CONTAINER_ROOT);host=ROOT/relative
  elif env.is_relative_to(ROOT):relative=env.relative_to(ROOT);host=env
  else:raise RuntimeError('credential_owner_outside_project')
  if not host.is_file() or '..' in relative.parts:raise RuntimeError('credential_owner_unavailable')
  cfg=json.loads((ROOT/'deploy/truenas/cpc_successor_entry_feed_pilot_v2_app.json').read_text())['custom_compose_config']
  cfg['services']['feed']['volumes'].append(str(host)+':'+str(env)+':ro')
  empty=ROOT/'research_lab/runtime/entry_v2_pilot/empty-v4'
  (empty/'src').mkdir(parents=True,exist_ok=True);(empty/'config').mkdir(exist_ok=True)
  if env.is_relative_to(CONTAINER_ROOT/'execution_layer_v4'):
   target=empty/env.relative_to(CONTAINER_ROOT/'execution_layer_v4')
   target.parent.mkdir(parents=True,exist_ok=True);target.touch(exist_ok=True)
  # Config file bind/parent nesting requires mountpoint files, not real settings.
  (empty/'config/settings.json').touch(exist_ok=True)
  job=call('app.update',APP,json.dumps({'custom_compose_config':cfg}))
  (b/'update-job.json').write_text(json.dumps(job));print(json.dumps({'pilot_only_update_job':job}));return
 print(json.dumps({'protected_starts_unchanged':True,'sealed_dependencies_unchanged':True}))
if __name__=='__main__':main()
