"""Read-only deployment/source verification; only new dated proof is written."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT=Path('/mnt/SlotEng/Project/trading')
BACKUP=ROOT/'backups/entry_market_scheduler_v2_20261001T231205Z'
NAME='ix-trading-entry-v2-feed-1'
PROTECTED=['ix-trading-collector-1','ix-trading-shared-public-capture-1',
 'ix-trading-v4-manager-1','ix-trading-v4-sync-1',
 'ix-trading-successor-capture-1','ix-trading-successor-sweep-1']

def run(args):return subprocess.check_output(args,text=True)
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
 p=argparse.ArgumentParser();p.add_argument('--stamp',required=True);a=p.parse_args()
 if re.fullmatch(r'\d{8}T\d{6}Z',a.stamp) is None:raise ValueError('stamp_invalid')
 target=ROOT/('research_lab/reports/cpc_successor_entry_market_scheduler_v2_live_'+a.stamp+'.json')
 if target.exists():raise ValueError('proof_already_exists')
 starts=run(['docker','inspect',*PROTECTED,'--format','{{.Name}} {{.State.StartedAt}} {{.RestartCount}}'])
 assert starts==(BACKUP/'protected-starts.txt').read_text(),'protected_start_drift'
 for name,h in json.loads((BACKUP/'dependencies.json').read_text()).items():
  assert sha(ROOT/name)==h,'sealed_dependency_drift:'+name
 installed=json.loads((BACKUP/'installed-hashes.json').read_text())
 for name,h in installed.items():assert sha(ROOT/name)==h,'installed_source_drift:'+name
 d=json.loads(run(['docker','inspect',NAME]))[0];hc=d['HostConfig']
 assert hc['Memory']==536870912 and hc['NanoCpus']==1000000000 and hc['PidsLimit']==64 and hc['ReadonlyRootfs'] is True
 assert d['State']['Running'] and not d['State']['OOMKilled'] and d['RestartCount']==0
 # No credential locations/values or full mount inventory are emitted.
 rw=[m['Destination'] for m in d['Mounts'] if m['RW']]
 allowed={'/srv/ai-server/trading/research_lab/runtime/entry_v2_pilot',
          '/srv/ai-server/trading/data_lake/cpc_successor/entry_v2_pilot'}
 assert set(rw)<=allowed,'unexpected_rw_mount'
 assert any(m['Destination']=='/srv/ai-server/trading/execution_layer_v4' and not m['RW'] for m in d['Mounts'])
 envkeys=[value.split('=',1)[0] for value in d['Config']['Env']]
 assert not any('SECRET' in key or 'API_KEY' in key for key in envkeys)
 s=json.loads((ROOT/'research_lab/runtime/entry_v2_pilot/status.json').read_text())
 assert s['market_reads_enabled'] and s['orders_enabled'] is False and s['eligible_for_execution'] is False
 assert s['execution_authority']=='NONE' and s['runtime_authority']=='NONE' and s['exchange_writes']==0
 assert s['health_state']=='HEALTHY_SOURCE',s['health_reasons']
 assert 0<=int(datetime.now(timezone.utc).timestamp()*1000)-s['generated_at_ms']<15000
 assert s['admission']['cached_bars']<=288 and s['admission']['pending_symbols']<=12
 assert s['market_scheduler']['inflight']<=2 and s['market_scheduler']['pending']<=12
 previous=None;rows=0;current=[];generation_start=None
 for path in sorted((ROOT/'data_lake/cpc_successor/entry_v2_pilot').glob('date=*/events.jsonl')):
  assert path.stat().st_size<=67108864
  for line in path.open():
   row=json.loads(line);claim=row.pop('record_sha256')
   assert row['previous_record_sha256']==previous,'audit_predecessor_mismatch'
   assert claim==hashlib.sha256(json.dumps(row,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest(),'audit_hash_mismatch'
   previous=claim;rows+=1
   if row['kind']=='PILOT_STARTED':current=[];generation_start=row
   current.append(row)
 assert generation_start['policy']['market_reads_enabled'] is True
 closed={(r['receipt']['symbol'],r['receipt']['close_time']):r['receipt'] for r in current if r['kind']=='LIVE_CLOSED_RECEIPT'}
 evaluations=[r for r in current if r['kind']=='PATTERN_EVALUATION']
 pairs=[r for r in current if r['kind']=='MARKET_JOB_RESULT']
 requests=sorted(r['requested_at_ms'] for r in current if r['kind']=='REST_HISTORY_OBSERVATION')
 max_minute=max((sum(t<=x<t+60000 for x in requests) for t in requests),default=0)
 assert max_minute<=12
 delays=[];hot=[]
 for r in evaluations:
  receipt=closed[(r['symbol'],r['close_time'])]
  delays.append(receipt['received_at_ms']-r['close_time']);hot.append(r['evaluated_at_ms']-receipt['received_at_ms'])
 latest_close=max(s['last_close_time_by_symbol'].values())
 latest=[r for r in evaluations if r['close_time']==latest_close]
 assert len({r['symbol'] for r in latest})==12,'latest_close_coverage_incomplete'
 probes=list((ROOT/'research_lab/runtime/entry_v2_pilot').glob('cpc_successor_market_transport_probe_v2_*.json'))
 assert len(probes)>=1
 manual=[json.loads(path.read_text()) for path in probes]
 assert any(r['status']=='READ_PAIR_VERIFIED' for r in manual),'no_manual_transport_proof'
 assert all(r['exchange_writes']==0 and r['eligible_for_execution'] is False for r in manual)
 report=dict(schema_version='CPCSuccessorMarketSchedulerVerificationV2',verified_at_utc=datetime.now(timezone.utc).isoformat(),
  runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,economic_validation=False,exchange_writes=0,
  protected_starts_unchanged=True,sealed_dependencies_unchanged=True,installed_hashes=installed,
  readonly_v4_code_settings_credentials_only=True,v4_runtime_not_writable=True,private_config_env_keys_absent=True,
  snapshot=s,docker=dict(started_at=d['State']['StartedAt'],restart_count=d['RestartCount'],oom_killed=False,
    memory_limit_bytes=hc['Memory'],cpu_limit=1,pids_limit=64,stats=run(['docker','stats','--no-stream',NAME,'--format','{{.MemUsage}} {{.CPUPerc}}']).strip()),
  audit=dict(verified_rows=rows,last_hash=previous,current_generation_rows=len(current),generation_started_at_ms=generation_start['recorded_at_ms']),
  current_generation=dict(actual_closed_receipts=len(closed),both_side_evaluations=len(evaluations),
    latest_close_time=latest_close,latest_close_symbols=len(latest),history_gets=len(requests),max_observed_history_gets_per_minute=max_minute,
    receive_delay_ms_range=[min(delays),max(delays)],receipt_to_evaluation_ms_range=[min(hot),max(hot)],
    latest_side_status_counts=dict(Counter(value['status'] for row in latest for value in row['results'].values())),
    natural_market_results=len(pairs)),
  manual_read_probes=manual,
  failed_probe_attempt=dict(attempt_label='20261001T231400Z',outcome='REPORT_WRITE_FAILED_READONLY_PARENT',
    artifact_saved=False,http_success_or_failure_unknown=True,excluded_from_natural_results=True),
  limitations=['12_SYMBOL_PILOT_NOT_FULL_UNIVERSE','PUBLIC_BOOK_DEMO_FEE_NOT_DEMO_FILL',
    'MANUAL_READ_PROBE_NOT_NATURAL_ENTRY_OR_OUTCOME','NO_V4_PUBLICATION_OR_ECONOMIC_VALIDATION',
    'INITIAL_STARTUP_WARMUP_INCLUDED_NOT_HIDDEN',
    'OBSERVED_DEMO_WEIGHT_2616_IN_MANUAL_PROBE_EXCEEDS_CONSERVATIVE_SCHEDULER_CEILING_1680'])
 target.write_text(json.dumps(report,indent=2,allow_nan=False))
 print(json.dumps({k:report[k] for k in ('verified_at_utc','protected_starts_unchanged','sealed_dependencies_unchanged','docker','audit','current_generation','exchange_writes')},indent=2))
 print('artifact='+str(target))

if __name__=='__main__':main()
