"""Seal future calendar boundaries and existing live identity; docs/cold writes only."""
from datetime import datetime,timedelta,timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_prospective_evidence_20261018')


def calendar_window(at):
    if at.tzinfo is None:raise ValueError('aware_clock_required')
    day=at.astimezone(timezone.utc).replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)
    return day,day+timedelta(days=7),day+timedelta(days=8)


def main():
    spec=importlib.util.spec_from_file_location('guard','/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard);guard.guards()
    contract='docs/arch/cpc_successor_v1/ProspectiveFixedPolicyEvidenceV1.md'
    source=STAGE/'protocol.md'
    packet=ROOT/'data_lake/research/successor_prospective_evidence_20261018_v1'
    if (packet/'seal_v1.json').exists():raise ValueError('immutable_seal')
    script="""import json,time
from pathlib import Path
r=Path('/srv/ai-server/trading')
s=json.loads((r/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
expected=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(r)]
pids=[]
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:a=(p/'cmdline').read_bytes().decode().rstrip('\\0').split('\\0')
 except (OSError,UnicodeError):continue
 if a==expected:pids.append(int(p.name))
now=int(time.time()*1000)
if len(pids)!=1 or not 0<=now-s['generated_at_ms']<10000:raise ValueError('one_live_fresh_consumer_required')
print(json.dumps(dict(pids=pids,observed_at_ms=now,status_age_ms=now-s['generated_at_ms'],state=s['state'],orders_enabled=s['orders_enabled'],started_at_ms=s['counters']['started_at_ms'])))
"""
    process=subprocess.run(['sudo','-n','docker','exec','ix-trading-v4-manager-1','python3','-c',script],check=True,text=True,capture_output=True,timeout=20)
    live=json.loads(process.stdout)
    if live['state']!='ACTIVE_DEMO' or live['orders_enabled'] is not True:raise ValueError('current_demo_state_drift')
    now=datetime.now(timezone.utc);start,end,report=calendar_window(now)
    policy=ROOT/'execution_layer_v4/config/successor_evaluation_v2.json'
    if guard.sha(policy)!='59fcad046b9c532b18f7c7243acf45e96b0f8b87ae2bcc090e1389f5c987778d':raise ValueError('policy_drift')
    previous=ROOT/'data_lake/research/successor_post_clock_delta_20261018_v1/capture.json'
    if guard.sha(previous)!='601c1cafc7684fef1c362fe7e02e4a1a13cec4d8bdef353aa5fa5ac7c4bc5bc5':raise ValueError('baseline_pin')
    seal=dict(schema_version='SuccessorProspectiveFixedPolicyEvidenceV1',sealed_at=now.isoformat(),
              entry_window_start=start.isoformat(),entry_window_end_exclusive=end.isoformat(),reporting_cutoff=report.isoformat(),
              source_financial_pins=guard.GUARDS,evaluation_policy_sha256=guard.sha(policy),previous_capture_sha256=guard.sha(previous),
              protocol_sha256=guard.sha(source),live_consumer_observation=live,
              economic_cure_established=False,execution_authority='NONE',financial_writes=0,exchange_requests=0,
              runtime_changes=0,new_daemon_or_timer=False,research_job_running=False)
    files={contract:guard.immutable_copy(source,ROOT/contract)}
    guard.immutable_copy(source,packet/'protocol.md')
    guard.immutable_copy(Path(__file__),packet/'code'/Path(__file__).name)
    packet.mkdir(parents=True,exist_ok=True)
    with (packet/'seal_v1.json').open('x') as stream:json.dump(seal,stream,sort_keys=True,indent=2)
    backup=ROOT/('backups/successor_prospective_docs_'+now.strftime('%Y%m%dT%H%M%SZ'));backup.mkdir(parents=True,exist_ok=False)
    section=f'''## 2026-10-18 — Prospective fixed-policy evidence boundary sealed, NOT root cure

Read {contract}. Existing current-source economics remain unqualified; this
does NOT establish a unique economic root cause. Classic prior method responses
read in Brave extension; no new financial data sent, no duplicate question.
Exposure/BTC/peer analyses already exist and are not rerun. No more same-data
threshold rescue. Future entry window [{start.isoformat()},{end.isoformat()}),
report asof {report.isoformat()}; all actual entries/unknowns/incidents retained,
source/attempt cohorts separately denominated. Open!=zero/finaloutcome. Policy
drift stays visible; never delay safety repair.7dailyblocks not IID proof/GO.
Live consumer PID{live['pids'][0]} inside manager, fresh{live['status_age_ms']}ms,
ACTIVE_DEMO/orders enabled at seal. No new research job/daemon/timer, exchange
call, runtime/config/source/Collector/service/order change. Financial/evaluation
pins unchanged. Coldpacket successor_prospective_evidence_20261018_v1. GoalOPEN.
Backup {backup.name}.'''
    for name in ('docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md'):
        dest=ROOT/name;before=dest.read_bytes();text=before.decode('utf-8-sig')
        if section.splitlines()[0] in text:raise ValueError('section_exists')
        guard.immutable_copy(dest,backup/name);head,tail=text.split('\n',1)
        pending=dest.with_name(dest.name+'.prospective-doc-stage');pending.write_text(head+'\n\n'+section+'\n\n'+tail.lstrip('\r\n'),encoding='utf-8')
        if dest.read_bytes()!=before:raise ValueError('concurrent_doc_change')
        pending.replace(dest);files[name]=guard.sha(dest)
    guard.guards()
    if guard.sha(policy)!=seal['evaluation_policy_sha256']:raise ValueError('policy_changed')
    receipt=dict(backup=str(backup),files=files,seal_sha256=guard.sha(packet/'seal_v1.json'),financial_runtime_unchanged=True)
    with (backup/'publication.json').open('x') as stream:json.dump(receipt,stream,indent=2)
    print(json.dumps(dict(seal=seal,receipt=receipt)))


if __name__=='__main__':main()
