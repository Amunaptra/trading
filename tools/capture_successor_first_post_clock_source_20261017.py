"""Positive bounded original-source locator for the first post-clock owner."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_first_post_clock_stop_20261017')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(Path('/tmp/successor_impulse_origin_20261010/tools')),*tools.__path__]
from tools.capture_successor_short_cluster_sources import record,endpoints,canonical,sha,MAX_ROW
from tools.capture_successor_joint_sources import positive_locator_ranges

os.nice(15)
raw=(STAGE/'owner_capture.json').read_bytes()
owner=json.loads(raw)['owner'];plan=owner['signal_plan']
if plan['candidate_id']!='a42421aab970801f2c687961d29c90c16c4eea2998d8c7fe67105f419ebfd4d1':
    raise ValueError('fixed_first_owner')
lake=ROOT/'data_lake/cpc_successor/entry_v2_coverage'
envelope=json.loads((lake/'durable_head.json').read_bytes());head=envelope['head']
if sha(canonical(head))!=envelope['head_sha256']:
    raise ValueError('committed_head_checksum')
day=datetime.fromtimestamp(plan['close_time']/1000,timezone.utc).date().isoformat()
headers=[]
for path in sorted((lake/('date='+day)).glob('segment=*.jsonl')):
    number=int(path.stem.split('=')[1])
    if day==head['day'] and number>head['segment']:continue
    limit=head['segment_bytes'] if day==head['day'] and number==head['segment'] else path.stat().st_size
    headers.append(endpoints(path,limit))
if not 0<len(headers)<=128:raise ValueError('segment_bound')
t=plan['close_time'];choices=[i for i,h in enumerate(headers) if min(h['first_recorded_ms'],h['last_recorded_ms'])<=t+300000 and max(h['first_recorded_ms'],h['last_recorded_ms'])>=t]
selected=[headers[j] for j in sorted({j for i in choices for j in (i-1,i,i+1) if 0<=j<len(headers)})]
found=[];spans=[];total=0
for h in selected:
    for start,end in positive_locator_ranges(h,[t]):
        digest=hashlib.sha256()
        with Path(h['path']).open('rb') as stream:
            stream.seek(start)
            if start:stream.readline(MAX_ROW+1)
            begin=stream.tell()
            while stream.tell()<end:
                offset=stream.tell();line=stream.readline(min(MAX_ROW+1,h['committed_bytes']-offset))
                if not line:break
                total+=len(line);digest.update(line)
                if total>32*1024**2:raise ValueError('positive_read_budget')
                if not line.endswith(b'\n') or len(line)>MAX_ROW:raise ValueError('complete_row_bound')
                if b'"kind":"PATTERN_EVALUATION"' not in line or plan['source_evidence_id'].encode() not in line:continue
                event,claimed=record(line)
                if event.get('symbol')==plan['symbol'] and event.get('close_time')==t and event['aggressor_flow_evidence']['price_evidence_id']==plan['source_evidence_id']:
                    found.append(dict(event=event,pointer=dict(path=h['path'],offset=offset,bytes=len(line),record_sha256=claimed)))
            spans.append(dict(path=h['path'],start=begin,end=stream.tell(),sha256=digest.hexdigest()))
if len(found)!=1:raise ValueError('exact_positive_source_required:'+str(len(found)))
out=dict(owner_capture_sha256=sha(raw),source=found[0],captured_head=envelope,spans=spans,
    total_scanned_bytes=total,absence_inferred=False,full_chain_verified=False,
    exchange_requests=0,runtime_changes=0,financial_writes=0)
with (STAGE/'original_source.json').open('x') as handle:json.dump(out,handle,sort_keys=True,indent=2)
print(json.dumps(dict(matched=1,total_scanned_bytes=total,pointer=found[0]['pointer'])))
