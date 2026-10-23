"""Bounded read-only pilot verifier; report creation is the only write."""
from datetime import datetime, timezone
import argparse
import hashlib
import json
import re
from pathlib import Path
import subprocess

ROOT=Path('/mnt/SlotEng/Project/trading')
NAME='ix-trading-entry-v2-feed-1'
BACKUP=ROOT/'backups/entry_feed_pilot_v2_20261001T223621Z'
def run(args):return subprocess.check_output(args,text=True)
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--stamp',default='20261001T224000Z');args=parser.parse_args()
 if re.fullmatch(r'\d{8}T\d{6}Z',args.stamp) is None:raise ValueError('report_stamp_invalid')
 status=json.loads((ROOT/'research_lab/runtime/entry_v2_pilot/status.json').read_text())
 inspection=json.loads(run(['docker','inspect',NAME]))[0]
 protected=['ix-trading-collector-1','ix-trading-shared-public-capture-1',
  'ix-trading-v4-manager-1','ix-trading-v4-sync-1',
  'ix-trading-successor-capture-1','ix-trading-successor-sweep-1']
 starts=run(['docker','inspect',*protected,'--format','{{.Name}} {{.State.StartedAt}} {{.RestartCount}}'])
 assert starts==(BACKUP/'protected-starts.txt').read_text(),'protected_start_drift'
 for n,h in json.loads((BACKUP/'dependencies.json').read_text()).items():
  assert hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h,'dependency_drift:'+n
 assert inspection['HostConfig']['Memory']==536870912
 assert inspection['HostConfig']['NanoCpus']==1000000000
 assert inspection['HostConfig']['PidsLimit']==64
 assert inspection['HostConfig']['ReadonlyRootfs'] is True
 envkeys=[item.split('=',1)[0] for item in inspection['Config']['Env']]
 assert not any('SECRET' in key or 'API_KEY' in key for key in envkeys),'private_env_present'
 secret_probe=run(['docker','exec',NAME,'python3','-c',
  "from pathlib import Path; import json; p=Path('/srv/ai-server/trading/execution_layer_v4'); print(json.dumps({'masked_directory_exists':p.exists(),'files':len(list(p.rglob('*')))}))"])
 assert json.loads(secret_probe)['files']==0
 # Cold audit read for verification ONLY, never for runtime admission.
 previous=None;rows=0;closed={};evaluations=[];requests=[];losses=[];size=0
 for path in sorted((ROOT/'data_lake/cpc_successor/entry_v2_pilot').glob('date=*/events.jsonl')):
  assert path.stat().st_size<=67108864
  size+=path.stat().st_size
  for line in path.open():
   row=json.loads(line);claim=row.pop('record_sha256')
   assert row['previous_record_sha256']==previous,'predecessor_mismatch'
   actual=hashlib.sha256(json.dumps(row,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
   assert claim==actual,'row_hash_mismatch'
   previous=claim;rows+=1
   if row['kind']=='LIVE_CLOSED_RECEIPT':closed[(row['receipt']['symbol'],row['receipt']['close_time'])]=row
   elif row['kind']=='PATTERN_EVALUATION':evaluations.append(row)
   elif row['kind']=='REST_HISTORY_OBSERVATION':requests.append(row['requested_at_ms'])
   elif row['kind']=='CONNECTION_LOST':losses.append({'at_ms':row['recorded_at_ms'],'reason':row['error_code']})
 requests.sort();max_minute=max((sum(t<=x<t+60000 for x in requests) for t in requests),default=0)
 assert max_minute<=12
 latency=[];receive=[];summaries=[]
 for row in evaluations:
  source=closed[(row['symbol'],row['close_time'])]['receipt']
  receive.append(source['received_at_ms']-row['close_time'])
  latency.append(row['evaluated_at_ms']-source['received_at_ms'])
  summaries.append({'symbol':row['symbol'],'close_time':row['close_time'],
   'evaluation_after_close_ms':row['evaluated_at_ms']-row['close_time'],
   'sides':{side:{k:value.get(k) for k in ('status','reason_codes')}
    for side,value in row['results'].items()}})
 proof={'schema_version':'CPCSuccessorEntryFeedPilotVerificationV2',
  'source_hashes':{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in (
   'research_lab/cpc_successor_v1/run_entry_feed_v2.py',
   'research_lab/cpc_successor_v1/entry_context_v2.py',
   'research_lab/cpc_successor_v1/entry_admission_v2.py',
   'research_lab/cpc_successor_v1/entry_window_v2.py',
   'research_lab/config/cpc_successor_entry_feed_pilot_v2.json',
   'research_lab/config/cpc_successor_entry_window_v2.json')},
  'verified_at_utc':datetime.now(timezone.utc).isoformat(),'snapshot':status,
  'protected_starts_unchanged':True,'sealed_dependencies_unchanged':True,
  'private_environment_keys_present':False,'execution_directory_mask':json.loads(secret_probe),
  'docker':{'started_at':inspection['State']['StartedAt'],'health':inspection['State'].get('Health',{}).get('Status'),
   'oom_killed':inspection['State']['OOMKilled'],'restart_count':inspection['RestartCount'],
   'memory_limit_bytes':inspection['HostConfig']['Memory'],'cpu_limit':1,'pids_limit':64,
   'stats':run(['docker','stats','--no-stream',NAME,'--format','{{.MemUsage}} {{.CPUPerc}}']).strip()},
  'audit':{'verified_rows':rows,'last_hash':previous,'bytes':size},
  'history_gets':len(requests),'max_observed_gets_per_rolling_minute':max_minute,
  'live_closed_receipts':len(closed),'both_side_evaluations':len(evaluations),
  'receive_delay_ms_range':[min(receive),max(receive)] if receive else [],
  'receipt_to_evaluation_ms_range':[min(latency),max(latency)] if latency else [],
  'connection_losses':losses,'pattern_summary':summaries,
  'runtime_authority':'NONE','execution_authority':'NONE','economic_validation':False,
  'limitation':'ONE_LIMITED_PILOT_CLOSE_IS_NOT_FULL_UNIVERSE_OR_ECONOMIC_VALIDATION'}
 output=ROOT/('research_lab/reports/cpc_successor_entry_feed_pilot_v2_live_'+args.stamp+'.json')
 if output.exists():raise RuntimeError('proof_already_exists_do_not_overwrite')
 output.write_text(json.dumps(proof,indent=2,allow_nan=False))
 print(json.dumps({k:v for k,v in proof.items() if k not in ('snapshot','pattern_summary')},indent=2))
 print('artifact='+str(output))
if __name__=='__main__':main()
