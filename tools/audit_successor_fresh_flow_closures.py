"""Ten actual post-flow closures, anchored forward audit scan; not a gate."""
from collections import Counter
from datetime import datetime
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
from research_lab.cpc_successor_v1.aggressor_flow_observations_v2 import replay_work_archive


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()


def quote_pressure(bars,side):
    if any(b['quality']!='OK' for b in bars):return dict(state='UNKNOWN',reasons=[b['quality'] for b in bars])
    total=sum((D(b['values']['quote_volume']) for b in bars),D(0))
    delta=sum((D(b['values']['signed_quote_delta']) for b in bars),D(0))
    if total<=0:return dict(state='NO_RECORDED_TRADES')
    aligned=delta/total*(1 if side=='long' else -1)
    return dict(state='MEASURED',relative_to_side_fraction=str(aligned),total_quote=str(total),
        signed_quote_delta=str(delta),direction='ALIGNED' if aligned>0 else 'OPPOSED' if aligned<0 else 'BALANCED')


def main():
    snapshot_path=STAGE/'successor_current_loss_delta_20261013T0044_v1.json'
    raw=snapshot_path.read_bytes();snapshot=json.loads(raw)
    if hashlib.sha256(raw).hexdigest()!='f0a25bef03d23eb53511b33fcd6153469cf6ff7b3e5325dbcada00e4e5f2324d':raise ValueError('snapshot_pin')
    anchor=json.loads((STAGE/'successor_flow_owner_live_proof_20261012_v2.json').read_bytes())['committed_head']
    old=anchor['head']
    if hashlib.sha256(canonical(old)).hexdigest()!=anchor['head_sha256']:raise ValueError('anchor_hash')
    targets={};cutoff=1791829799999  # first actual closed-flow candle18:30UTC
    for row in snapshot['new_rows']:
        cid=row['successor_candidate_id'];signal=snapshot['new_owners'][cid]['intent']['successor_signal_plan']
        if signal['close_time']<cutoff:continue
        key=(row['symbol'],signal['close_time'],signal['source_evidence_id'])
        if key in targets:raise ValueError('duplicate_source_target')
        targets[key]=dict(candidate=cid,side=row['side'],cash=row,signal=signal)
    if len(targets)!=10:raise ValueError('frozen_actual_scope')
    lake=ROOT/'data_lake/cpc_successor/entry_v2_coverage'
    current=json.loads((lake/'durable_head.json').read_bytes());head=current['head']
    if hashlib.sha256(canonical(head)).hexdigest()!=current['head_sha256']:raise ValueError('head_hash')
    if head['day']!=old['day'] or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',head['day']):raise ValueError('day_scope')
    if not old['segment']<=head['segment']<=old['segment']+12:raise ValueError('segment_scope')
    spans=[];total=0
    for segment in range(old['segment'],head['segment']+1):
        path=lake/('date='+head['day'])/('segment=%06d.jsonl'%segment)
        start=old['segment_bytes'] if segment==old['segment'] else 0
        end=head['segment_bytes'] if segment==head['segment'] else path.stat().st_size
        if not 0<=start<=end<=67108864:raise ValueError('segment_byte_scope')
        total+=end-start;spans.append((path,start,end))
    if total>384*1024**2:raise ValueError('forward_scan_bound')
    previous=old['previous_record_sha256'];events=0;matches={};proofs=[]
    for path,start,end in spans:
        digest=hashlib.sha256()
        with path.open('rb') as stream:
            stream.seek(start);pos=start
            while pos<end:
                line=stream.readline(min(1000001,end-pos));pos+=len(line);digest.update(line)
                if not line.endswith(b'\n') or len(line)>1000000:raise ValueError('record_bound_or_torn')
                event=json.loads(line);record=event.pop('record_sha256');events+=1
                if event['previous_record_sha256']!=previous or hashlib.sha256(canonical(event)).hexdigest()!=record:
                    raise ValueError('forward_chain')
                previous=record
                if event['kind']!='PATTERN_EVALUATION':continue
                archive=event.get('aggressor_flow_evidence')
                if not isinstance(archive,dict) or archive.get('schema_version')!='CPCSuccessorWorkFlowInputsArchiveV2-research':continue
                key=(event['symbol'],event['close_time'],archive['price_evidence_id'])
                if key not in targets:continue
                if key in matches:raise ValueError('ambiguous_original_pattern')
                target=targets[key];signal=target['signal'];cash=target['cash']
                if event['membership_sha256']!=signal['membership_sha256'] or event['entry_policy_sha256']!=signal['entry_policy_sha256']:
                    raise ValueError('original_version_mismatch')
                measured=replay_work_archive(archive);source=event['results'][target['side']]
                for field in ('stop_price','target_price'):
                    if D(str(source[field]))!=D(str(signal[field])):raise ValueError('source_geometry_mismatch')
                opened=int(datetime.fromisoformat(cash['opened_at']).timestamp()*1000)
                if not measured['as_of_ms']<=event['recorded_at_ms']<=opened:raise ValueError('post_fill_evidence')
                bars=measured['bars'];last=bars[-1];three=bars[-3:]
                if [b['close_time'] for b in three]!=[event['close_time']-600000,event['close_time']-300000,event['close_time']]:
                    raise ValueError('three_bar_clock')
                matches[key]=dict(candidate=target['candidate'],symbol=key[0],side=target['side'],outcome=cash['outcome'],
                    net=cash['net_pnl_usdt'],opened_at=cash['opened_at'],closed_at=cash['closed_at'],source_evidence_id=key[2],
                    original_source_close=key[1],source_as_of=measured['as_of_ms'],
                    recorded_at=event['recorded_at_ms'],first_breakout_close=source.get('first_breakout_close_time'),
                    route=source.get('route'),last5m_pressure=quote_pressure([last],target['side']),
                    three5m_pressure=quote_pressure(three,target['side']),flow_bars=three,record_sha256=record,
                    hourly_context_used_by_native=source.get('regime_context'),native_source_uses_flow=False)
        proofs.append(dict(path=str(path),start=start,end=end,sha256=digest.hexdigest()))
    if previous!=head['previous_record_sha256']:raise ValueError('new_head_anchor')
    missing=[dict(symbol=k[0],close_time=k[1],source_evidence_id=k[2]) for k in targets if k not in matches]
    rows=sorted(matches.values(),key=lambda r:r['opened_at'])
    report=dict(snapshot_sha256=hashlib.sha256(raw).hexdigest(),anchor=anchor,captured_head=current,
        scanned_bytes=total,scanned_records=events,spans=proofs,previous_anchor_and_new_head_verified=True,
        genesis_verified=False,actual_scope=len(targets),matched=len(rows),missing=missing,rows=rows,
        net=str(sum((D(r['net']) for r in rows),D(0))),outcomes=dict(Counter(r['outcome'] for r in rows)),
        financial_writes=0,request_count=0,economic_validation=False,threshold_search=False)
    target=STAGE/'successor_fresh_flow_closures_20261013_v1.json'
    with target.open('x',encoding='utf-8') as out:json.dump(report,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k not in ('rows','spans','anchor','captured_head')}))
    print(json.dumps([{k:v for k,v in r.items() if k not in ('flow_bars','hourly_context_used_by_native')} for r in rows]))


if __name__=='__main__':main()
