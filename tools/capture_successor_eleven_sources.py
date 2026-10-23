"""Outcome-complete eleven-closure source locator; no absence/chain claim."""
import argparse
from datetime import datetime,timezone
from decimal import Decimal as D
import json
from pathlib import Path
import re
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.capture_successor_short_cluster_sources import record,endpoints,canonical,sha,ms,MAX_ROW,FIVE
from research_lab.cpc_successor_v1.aggressor_flow_observations_v2 import replay_work_archive

def targets(current,prior):
    old={r['successor_candidate_id'] for r in prior['new_rows']};selected={}
    for cash in current['new_rows']:
        cid=cash['successor_candidate_id']
        if cid in old:continue
        signal=current['new_owners'][cid]['intent']['successor_signal_plan']
        key=(cash['symbol'],signal['close_time'],signal['source_evidence_id'])
        if key in selected:raise ValueError('duplicate_original_source')
        selected[key]=dict(cash=cash,signal=signal)
    if len(selected)!=11:raise ValueError('whole_eleven_delta_required')
    return selected

def validate(event,claimed,pointer,target):
    cash,signal=target['cash'],target['signal'];native=event['results'][cash['side']]
    if any(event[k]!=signal[k] for k in ('membership_sha256','entry_policy_sha256')):raise ValueError('source_version')
    if any(D(str(native[k]))!=D(signal[k]) for k in ('stop_price','target_price')):raise ValueError('source_geometry')
    flow=replay_work_archive(event['aggressor_flow_evidence'])
    if not flow['as_of_ms']<=event['recorded_at_ms']<=ms(cash['opened_at']):raise ValueError('future_source')
    if native['signal_close_time']!=signal['close_time']:raise ValueError('source_clock')
    return dict(candidate=cash['successor_candidate_id'],cash=cash,signal=signal,
        original_pattern_event=event,record_sha256=claimed,pointer=pointer,
        original_native_result=native,flow_evidence=flow)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output')
    names=('successor_current_loss_delta_20261013T1710_v1.json','successor_current_loss_delta_20261013T1332_v1.json')
    pins=('8b44607e9b14e8aff9236d8e3895092ced04c41657ce7ebc0be612e4f297914c','423534bcd3487d6091f14252355fa1866da55a3b78487b0b8bb507390da7def4')
    raw=[(STAGE/n).read_bytes() for n in names]
    if tuple(map(sha,raw))!=pins:raise ValueError('cash_snapshot_pin')
    wanted=targets(*(json.loads(r) for r in raw));clocks=sorted({k[1] for k in wanted})
    lake=ROOT/'data_lake/cpc_successor/entry_v2_coverage';headraw=(lake/'durable_head.json').read_bytes()
    if len(headraw)>4096:raise ValueError('head_bound')
    envelope=json.loads(headraw);head=envelope['head']
    day=datetime.fromtimestamp(clocks[0]/1000,timezone.utc).date().isoformat()
    if head['day']!=day or sha(canonical(head))!=envelope['head_sha256'] or not 1<=head['segment']<=128:raise ValueError('head_scope')
    headers=[]
    for n in range(1,head['segment']+1):
        path=lake/('date='+day)/('segment=%06d.jsonl'%n)
        headers.append(endpoints(path,head['segment_bytes'] if n==head['segment'] else path.stat().st_size))
    chosen=[i for i,h in enumerate(headers) if any(min(h['first_recorded_ms'],h['last_recorded_ms'])<=t+FIVE
        and max(h['first_recorded_ms'],h['last_recorded_ms'])>=t for t in clocks)]
    chosen=sorted({j for i in chosen for j in (i-1,i,i+1) if 0<=j<len(headers)})
    selected=[headers[i] for i in chosen];budget=sum(h['committed_bytes'] for h in selected)
    if not selected or budget>768*1024**2:raise ValueError('scoped_locator_byte_bound')
    needle=re.compile(b'|'.join(re.escape(k[2].encode()) for k in wanted));found={};scans=[]
    for h in selected:
        pos=0;path=Path(h['path'])
        with path.open('rb') as stream:
            while pos<h['committed_bytes']:
                offset=pos;line=stream.readline(min(MAX_ROW+1,h['committed_bytes']-pos));pos+=len(line)
                if not line.endswith(b'\n') or len(line)>MAX_ROW:raise ValueError('complete_row_bound')
                if b'"kind":"PATTERN_EVALUATION"' not in line or not needle.search(line):continue
                event,claimed=record(line);archive=event.get('aggressor_flow_evidence',{})
                key=(event['symbol'],event['close_time'],archive.get('price_evidence_id'))
                if key not in wanted:continue
                if key in found:raise ValueError('duplicate_selected_source')
                pointer=dict(path=str(path),offset=offset,bytes=len(line),record_sha256=claimed)
                found[key]=validate(event,claimed,pointer,wanted[key])
        scans.append(dict(h,scanned_bytes=pos));print(json.dumps(dict(segment=path.name,matched=len(found))),flush=True)
    missing=[dict(symbol=k[0],close_time=k[1],source_evidence_id=k[2]) for k in wanted if k not in found]
    result=dict(expected=11,matched=len(found),missing=missing,rows=sorted(found.values(),key=lambda r:r['cash']['opened_at']),
        snapshot_sha256=pins[0],prior_sha256=pins[1],captured_head=envelope,source_clocks=clocks,
        scanned_bytes=budget,scanned_segments=scans,selected_records_hash_verified=True,
        all_closure_outcomes_included=True,full_birth_cohort_included=False,absence_inferred=False,
        endpoint_monotonicity_proved=False,full_chain_verified=False,exchange_requests=0,financial_writes=0,
        runtime_authority='NONE',economic_validation=False)
    with args.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(expected=11,matched=len(found),missing=missing,scanned_bytes=budget)))

if __name__=='__main__':main()
