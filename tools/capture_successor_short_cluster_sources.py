"""Bounded heuristic file locator; matched records verified, absence NOT proved."""
import argparse
from datetime import datetime,timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import re
import sys
ROOT=Path('/mnt/SlotEng/Project/trading')
sys.path.insert(0,str(ROOT))
from research_lab.cpc_successor_v1.aggressor_flow_observations_v2 import replay_work_archive

MAX_ROW=1000000
FIVE=300000


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def sha(raw):return hashlib.sha256(raw).hexdigest()
def ms(value):return int(datetime.fromisoformat(value).timestamp()*1000)


def record(raw):
    if len(raw)>MAX_ROW or not raw.endswith(b'\n'):raise ValueError('complete_row_bound')
    event=json.loads(raw);claimed=event.pop('record_sha256')
    if sha(canonical(event))!=claimed:raise ValueError('selected_record_checksum')
    return event,claimed


def endpoints(path,limit):
    if not 0<limit<=67108864 or path.stat().st_size<limit:raise ValueError('committed_segment_bound')
    with path.open('rb') as f:
        first=f.readline(MAX_ROW+1)
        f.seek(max(0,limit-MAX_ROW));tail=f.read(min(limit,MAX_ROW))
    if not tail.endswith(b'\n'):raise ValueError('committed_tail_torn')
    a,ah=record(first);b,bh=record(tail.splitlines(keepends=True)[-1])
    return dict(path=str(path),committed_bytes=limit,first_recorded_ms=a['recorded_at_ms'],
        last_recorded_ms=b['recorded_at_ms'],first_record_sha256=ah,last_record_sha256=bh)


def main():
    p=argparse.ArgumentParser()
    for k in ('snapshot','prior','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    stage=Path('/tmp/successor_impulse_origin_20261010')
    if a.output.resolve().parent!=stage or a.output.exists():raise ValueError('cold_immutable_output')
    raw=a.snapshot.read_bytes();oldraw=a.prior.read_bytes()
    if sha(raw)!='423534bcd3487d6091f14252355fa1866da55a3b78487b0b8bb507390da7def4' or sha(oldraw)!='b65e90feb70a0fc3e751650219e7d7341cdac2fcc23c54a2db89e8e12d55533b':
        raise ValueError('frozen_cash_pins')
    snap=json.loads(raw);old=json.loads(oldraw);prior={r['successor_candidate_id'] for r in old['new_rows']}
    lower=ms('2026-10-13T11:22:00+00:00');upper=ms('2026-10-13T11:24:00+00:00')
    targets={}
    for r in snap['new_rows']:
        cid=r['successor_candidate_id']
        if cid in prior or r['side']!='short' or r['outcome']!='stop' or not lower<=ms(r['closed_at'])<upper:continue
        signal=snap['new_owners'][cid]['intent']['successor_signal_plan']
        key=(r['symbol'],signal['close_time'],signal['source_evidence_id'])
        if key in targets:raise ValueError('ambiguous_target_identity')
        targets[key]=dict(cash=r,signal=signal)
    if len(targets)!=7:raise ValueError('fixed_posthoc_seven_cluster_required')
    begin=min(k[1] for k in targets)-3*FIVE
    end=(upper//FIVE+1)*FIVE-1+FIVE
    clocks=list(range(begin,end+1,FIVE))
    ids={k[2] for k in targets}
    source_needle=re.compile(b'|'.join(re.escape(x.encode()) for x in sorted(ids)))
    receipt_needle=re.compile(b'|'.join(b'"close_time":'+str(t).encode()+b'[,}]' for t in clocks))
    lake=ROOT/'data_lake/cpc_successor/entry_v2_coverage'
    headraw=(lake/'durable_head.json').read_bytes()
    if len(headraw)>4096:raise ValueError('head_bound')
    envelope=json.loads(headraw);head=envelope['head']
    if sha(canonical(head))!=envelope['head_sha256']:raise ValueError('head_checksum')
    day=datetime.fromtimestamp(begin/1000,timezone.utc).date().isoformat()
    if day!=head['day'] or not 1<=head['segment']<=64:raise ValueError('same_day_scope')
    headers=[]
    for n in range(1,head['segment']+1):
        path=lake/('date='+day)/('segment=%06d.jsonl'%n)
        limit=head['segment_bytes'] if n==head['segment'] else path.stat().st_size
        headers.append(endpoints(path,limit))
    choices=[i for i,h in enumerate(headers) if min(h['first_recorded_ms'],h['last_recorded_ms'])<=end+FIVE
        and max(h['first_recorded_ms'],h['last_recorded_ms'])>=begin]
    # Endpoints are a locator heuristic, not a monotonic-clock proof. Include
    # adjacent segments and require every requested positive match. A miss is
    # UNKNOWN, not evidence that the original source never existed.
    choices=sorted({j for i in choices for j in (i-1,i,i+1) if 0<=j<len(headers)})
    selected=[headers[i] for i in choices]
    if not selected or sum(h['committed_bytes'] for h in selected)>384*1024**2:
        raise ValueError('locator_scoped_byte_budget')
    sources={};receipts={};proof=[];total=0
    for h in selected:
        path=Path(h['path']);limit=h['committed_bytes'];pos=0;filehash=hashlib.sha256()
        with path.open('rb') as f:
            while pos<limit:
                offset=pos;line=f.readline(min(MAX_ROW+1,limit-pos));pos+=len(line);filehash.update(line)
                if len(line)>MAX_ROW or not line.endswith(b'\n'):raise ValueError('committed_row_bound')
                pattern=b'"kind":"PATTERN_EVALUATION"' in line and source_needle.search(line)
                receipt=b'"kind":"LIVE_CLOSED_RECEIPT"' in line and receipt_needle.search(line)
                if not pattern and not receipt:continue
                event,rhash=record(line)
                pointer=dict(path=str(path),offset=offset,bytes=len(line),record_sha256=rhash)
                if receipt:
                    r=event['receipt']
                    if begin<=r['close_time']<=end:
                        k=(r['symbol'],r['close_time'])
                        if k in receipts:raise ValueError('duplicate_selected_public_receipt')
                        receipts[k]=dict(receipt=r,pointer=pointer,recorded_at_ms=event['recorded_at_ms'])
                if pattern:
                    archive=event.get('aggressor_flow_evidence',{})
                    k=(event['symbol'],event['close_time'],archive.get('price_evidence_id'))
                    if k not in targets:continue
                    if k in sources:raise ValueError('duplicate_source_in_scoped_locator')
                    target=targets[k];signal=target['signal'];cash=target['cash'];native=event['results']['short']
                    if any(event[field]!=signal[field] for field in ('membership_sha256','entry_policy_sha256')):
                        raise ValueError('original_source_version')
                    if any(D(str(native[field]))!=D(signal[field]) for field in ('stop_price','target_price')):
                        raise ValueError('original_native_geometry')
                    flow=replay_work_archive(archive)
                    if not flow['as_of_ms']<=event['recorded_at_ms']<=ms(cash['opened_at']):raise ValueError('post_fill_source_evidence')
                    sources[k]=dict(candidate=cash['successor_candidate_id'],cash=cash,signal=signal,
                        original_native_result=native,original_input_archive=archive,flow_evidence=flow,
                        pointer=pointer,recorded_at_ms=event['recorded_at_ms'])
        total+=limit
        proof.append(dict(h,sha256=filehash.hexdigest()))
        print(json.dumps(dict(segment=path.name,matched=len(sources),receipts=len(receipts),scanned_bytes=total)),flush=True)
    missing=[dict(symbol=k[0],close_time=k[1],source_evidence_id=k[2]) for k in targets if k not in sources]
    result=dict(schema_version='SuccessorActualShortClusterForensicsCaptureV1',snapshot_sha256=sha(raw),prior_sha256=sha(oldraw),
        scope='POSTHOC_SEVEN_SHORT_STOPS_1122_1124UTC_NOT_RANDOM_SELECTION_OR_PREDICTOR',
        expected=7,matched=len(sources),missing=missing,sources=sorted(sources.values(),key=lambda r:r['cash']['opened_at']),
        receipts=sorted(receipts.values(),key=lambda r:(r['receipt']['close_time'],r['receipt']['symbol'])),
        clock_window=dict(first=begin,last=end),captured_head=envelope,segment_headers=headers,scanned_segments=proof,
        scanned_bytes=total,selected_records_hash_verified=True,full_forward_chain_verified=False,genesis_verified=False,
        locator_endpoint_monotonicity_proved=False,absence_inferred=False,request_count=0,financial_writes=0,
        runtime_authority='NONE',economic_validation=False)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps({k:result[k] for k in ('expected','matched','missing','scanned_bytes','full_forward_chain_verified','absence_inferred')}))


if __name__=='__main__':main()
