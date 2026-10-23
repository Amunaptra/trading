"""Read-only bounded CURRENT generation audit suffix; never full lake scan."""
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
import math
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading')
LAKE=ROOT/'data_lake/cpc_successor/entry_v2_coverage'

def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def digest(value):return hashlib.sha256(canonical(value)).hexdigest()
def percentile(values):return sorted(values)[max(0,math.ceil(.95*len(values))-1)] if values else None

def main():
    runtime=ROOT/'research_lab/runtime/entry_v2_coverage/status.json'
    if runtime.stat().st_size>1048576:raise ValueError('runtime_size_bound')
    source=json.loads(runtime.read_text())
    if len(source['symbols'])!=64:raise ValueError('current64_required')
    head_path=LAKE/'durable_head.json'
    if head_path.stat().st_size>4096:raise ValueError('audit_head_size_bound')
    envelope=json.loads(head_path.read_text());head=envelope['head']
    if digest(head)!=envelope['head_sha256']:raise ValueError('head_hash_invalid')
    path=LAKE/('date='+head['day'])/('segment=%06d.jsonl'%head['segment'])
    end=head['segment_bytes'];start=max(0,end-8388608)
    with path.open('rb') as stream:
        stream.seek(start);raw=stream.read(end-start)
    if start:raw=raw[raw.find(b'\n')+1:]
    if not raw.endswith(b'\n'):raise ValueError('checkpoint_incomplete_row')
    found=False;previous=None;rows=0;kinds=Counter();closed={};evaluations={}
    for line in raw.splitlines():
        if len(line)>1000000:raise ValueError('audit_row_size_bound')
        value=json.loads(line)
        if value.get('kind')=='COVERAGE_STARTED' and value.get('membership',{}).get('membership_sha256')==source['membership_sha256']:
            found=True;previous=value['previous_record_sha256'];rows=0;kinds.clear();closed.clear();evaluations.clear()
        if not found:continue
        claimed=value.pop('record_sha256')
        if digest(value)!=claimed or value['previous_record_sha256']!=previous:raise ValueError('current_generation_chain_invalid')
        previous=claimed;rows+=1;kinds[value['kind']]+=1
        if value['kind']=='LIVE_CLOSED_RECEIPT':
            r=value['receipt']
            if r['receipt_origin']!='LIVE_WS_CLOSED_EVENT':raise ValueError('not_live_ws_close')
            closed[(r['symbol'],r['close_time'])]=r
        elif value['kind']=='PATTERN_EVALUATION':
            evaluations[(value['symbol'],value['close_time'])]=value
    if not found:raise ValueError('generation_start_outside_suffix_bound')
    if previous!=head['previous_record_sha256']:raise ValueError('suffix_checkpoint_hash_mismatch')
    delays=[];cohorts={}
    for identity,r in evaluations.items():
        if identity not in closed:raise ValueError('evaluation_without_live_closed_receipt')
        delays.append(r['evaluated_at_ms']-identity[1]);cohorts.setdefault(str(identity[1]),set()).add(identity[0])
    proof=dict(schema_version='SuccessorCoverage64CurrentSuffixProofV1',verified_at_utc=datetime.now(timezone.utc).isoformat(),
        membership_sha256=source['membership_sha256'],started_at_ms=source['started_at_ms'],
        read_bytes=len(raw),max_read_bytes=8388608,verified_generation_rows=rows,checkpoint_rows=head['rows'],
        checkpoint_hash=previous,suffix_start_parent_is_opaque=True,not_full_historical_chain_verification=True,
        kinds=dict(kinds),receipt_count=len(closed),evaluation_count=len(evaluations),
        close_cohort_symbol_counts={k:len(v) for k,v in cohorts.items()},
        close_to_evaluation_ms=dict(p95=percentile(delays),maximum=max(delays) if delays else None),
        runtime_health=source['health_state'],exchange_writes=0,economic_validation=False)
    report=ROOT/'research_lab/reports/successor_coverage64_audit_suffix_live.json'
    pending=report.with_suffix('.pending');pending.write_text(json.dumps(proof,indent=2));pending.replace(report)
    print(json.dumps(proof))

if __name__=='__main__':main()
