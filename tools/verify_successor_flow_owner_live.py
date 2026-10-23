"""Bounded committed audit tail -> exact live ancillary measurement replay."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
sys.path.insert(0,str(ROOT))
from research_lab.cpc_successor_v1.aggressor_flow_observations_v2 import replay_work_archive


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--backup',type=Path,required=True)
    parser.add_argument('--output',type=Path);args=parser.parse_args()
    before=json.loads((args.backup/'deployment_after.json').read_bytes())
    state=json.loads(subprocess.check_output(['docker','inspect','--format','{{json .State}}',before['only_restarted_container']]))
    if state['StartedAt']!=before['after_started_at'] or not state['Running']:
        raise ValueError('feed_process_restarted_or_not_running')
    for name,pin in before['guard_hashes'].items():
        if sha(ROOT/name)!=pin:raise ValueError('financial_guard_changed')
    for name,pin in before['candidate_hashes'].items():
        if sha(ROOT/'research_lab/cpc_successor_v1'/name)!=pin:raise ValueError('deployment_drift')
    stamp=state['StartedAt'];started=int(datetime.fromisoformat(stamp[:26]+'+00:00').timestamp()*1000)
    runtime=ROOT/'research_lab/runtime/entry_v2_coverage/status.json'
    with runtime.open('rb') as stream:status_raw=stream.read(16*1024**2+1)
    if len(status_raw)>16*1024**2:raise ValueError('status_bound')
    status=json.loads(status_raw)
    lake=ROOT/'data_lake/cpc_successor/entry_v2_coverage'
    envelope=json.loads((lake/'durable_head.json').read_bytes());head=envelope['head']
    if envelope['head_sha256']!=hashlib.sha256(canonical(head)).hexdigest():raise ValueError('head_hash')
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',head['day']) or not 1<=head['segment']<=999999:
        raise ValueError('head_path')
    path=lake/('date='+head['day'])/('segment=%06d.jsonl'%head['segment'])
    end=head['segment_bytes'];start=max(0,end-16*1024**2)
    with path.open('rb') as stream:
        stream.seek(start);raw=stream.read(end-start)
    if len(raw)!=end-start or not raw.endswith(b'\n'):raise ValueError('committed_prefix_not_complete')
    if start:
        newline=raw.index(b'\n')+1;start+=newline;raw=raw[newline:]
    previous=None;rows=[];closures=Counter();pattern_count=0;unknown=[]
    for line in raw.splitlines():
        row=json.loads(line);record=row.pop('record_sha256')
        if hashlib.sha256(canonical(row)).hexdigest()!=record:raise ValueError('row_hash')
        if previous is not None and row['previous_record_sha256']!=previous:raise ValueError('tail_chain')
        previous=record
        if row['recorded_at_ms']<started:continue
        if row['kind']=='LIVE_CLOSED_RECEIPT':
            receipt=row['receipt'];closures[receipt.get('aggressor_flow',{}).get('quality','NOT_RETAINED')]+=1
        if row['kind']!='PATTERN_EVALUATION':continue
        pattern_count+=1;archive=row.get('aggressor_flow_evidence')
        if not isinstance(archive,dict) or archive.get('schema_version')!='CPCSuccessorWorkFlowInputsArchiveV2-research':
            unknown.append(dict(symbol=row.get('symbol'),error=archive));continue
        proof=replay_work_archive(archive)
        if proof['symbol']!=row['symbol'] or proof['as_of_ms']>row['recorded_at_ms']:
            raise ValueError('pattern_archive_owner_clock')
        last=proof['bars'][-1]
        rows.append(dict(symbol=proof['symbol'],close_time=last['close_time'],
            price_evidence_id=proof['price_evidence_id'],flow_evidence_id=proof['evidence_id'],
            raw_sha256=archive['raw_sha256'],last_flow=last,as_of_ms=proof['as_of_ms'],
            recorded_at_ms=row['recorded_at_ms'],record_sha256=record,
            warm_history_quality_counts=dict(Counter(bar['quality'] for bar in proof['bars']))))
    if previous!=head['previous_record_sha256']:raise ValueError('tail_not_head_anchored')
    quality=Counter(row['last_flow']['quality'] for row in rows)
    result=dict(feed_started_at=state['StartedAt'],running=True,health=state.get('Health',{}).get('Status'),
        captured_at_ms=int(time.time()*1000),guard_hashes_equal=True,live_candidate_hashes_equal=True,
        status_summary={k:status.get(k) for k in ('health_state','health_reasons','generated_at_ms','connected','subscription_acknowledged',
            'close_processing','audit','history_checkpoint')},
        counters={k:v for k,v in status.get('counters',{}).items() if k in ('closed_events','closed_work_evaluated',
            'flow_work_evidence_recorded','flow_work_evidence_unavailable','public_history_get_attempts')},
        missing_context_count=len(status.get('missing_context_symbols',[])),
        context_error_counts=dict(Counter(status.get('context_errors',{}).values())),
        committed_head=envelope,committed_tail=dict(path=str(path),start=start,end=end,
            bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),chain_verified_within_tail=True,
            terminal_matches_durable_head=True,genesis_verified=False),
        post_restart_closed_receipt_quality=dict(closures),pattern_count=pattern_count,
        replayed_flow_count=len(rows),last_flow_quality=dict(quality),unknown=unknown,rows=rows,
        exchange_requests=0,financial_policy_changed=False,economic_validation=False)
    summary={k:v for k,v in result.items() if k not in ('rows','committed_head','committed_tail','guard_hashes')}
    print(json.dumps(summary))
    if args.output:
        if not rows or not quality['OK'] or unknown:raise ValueError('real_closed_flow_proof_not_ready')
        with args.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)


if __name__=='__main__':main()
