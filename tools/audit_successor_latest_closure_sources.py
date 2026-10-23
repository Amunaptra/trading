"""Bounded anchored forward scan across midnight for exact nine actual closures."""
from datetime import date,datetime,timedelta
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


def pinned(name,sha):
    raw=(STAGE/name).read_bytes()
    if len(raw)>16*1024**2 or hashlib.sha256(raw).hexdigest()!=sha:raise ValueError('snapshot_pin')
    return json.loads(raw)


def main():
    old=pinned('successor_current_loss_delta_20261013T0044_v1.json','f0a25bef03d23eb53511b33fcd6153469cf6ff7b3e5325dbcada00e4e5f2324d')
    snapshot=pinned('successor_current_loss_delta_20261013T0318_v1.json','b65e90feb70a0fc3e751650219e7d7341cdac2fcc23c54a2db89e8e12d55533b')
    prior={r['successor_candidate_id'] for r in old['new_rows']}
    targets={}
    for row in snapshot['new_rows']:
        cid=row['successor_candidate_id']
        if cid in prior:continue
        signal=snapshot['new_owners'][cid]['intent']['successor_signal_plan']
        k=(row['symbol'],signal['close_time'],signal['source_evidence_id'])
        if k in targets:raise ValueError('duplicate_source_key')
        targets[k]=dict(cash=row,signal=signal)
    if len(targets)!=9:raise ValueError('frozen_nine_scope')
    parent=pinned('successor_fresh_flow_closures_20261013_v1.json','f8b916dffd2a5780b072404072c2be4aba076d39a7bb1e4bbc3d43fdbe8c6c71')
    anchor=parent['captured_head'];lake=ROOT/'data_lake/cpc_successor/entry_v2_coverage'
    current=json.loads((lake/'durable_head.json').read_bytes());start=anchor['head'];head=current['head']
    for envelope in (anchor,current):
        if hashlib.sha256(canonical(envelope['head'])).hexdigest()!=envelope['head_sha256']:raise ValueError('head_hash')
    first=date.fromisoformat(start['day']);last=date.fromisoformat(head['day'])
    if not 0<=(last-first).days<=1 or head['rows']<start['rows']:raise ValueError('bounded_day_forward')
    spans=[];total=0
    for offset in range((last-first).days+1):
        day=(first+timedelta(days=offset)).isoformat();folder=lake/('date='+day)
        files=sorted(p for p in folder.iterdir() if re.fullmatch(r'segment=\d{6}\.jsonl',p.name))
        begin=start['segment'] if day==start['day'] else 1
        end=head['segment'] if day==head['day'] else max(int(p.name[8:14]) for p in files)
        if not 1<=begin<=end<=32 or end-begin>12:raise ValueError('segment_scope')
        for n in range(begin,end+1):
            path=folder/('segment=%06d.jsonl'%n)
            a=start['segment_bytes'] if day==start['day'] and n==begin else 0
            b=head['segment_bytes'] if day==head['day'] and n==end else path.stat().st_size
            if not 0<=a<=b<=67108864:raise ValueError('segment_bound')
            total+=b-a;spans.append((path,a,b))
    if total>384*1024**2:raise ValueError('forward_byte_budget')
    previous=start['previous_record_sha256'];count=0;matched={};proofs=[]
    for path,a,b in spans:
        digest=hashlib.sha256();pos=a
        with path.open('rb') as stream:
            stream.seek(a)
            while pos<b:
                line=stream.readline(min(1000001,b-pos));pos+=len(line);digest.update(line)
                if not line.endswith(b'\n') or len(line)>1000000:raise ValueError('complete_row_bound')
                event=json.loads(line);record=event.pop('record_sha256');count+=1
                if event['previous_record_sha256']!=previous or hashlib.sha256(canonical(event)).hexdigest()!=record:
                    raise ValueError('forward_chain')
                previous=record
                if event['kind']!='PATTERN_EVALUATION':continue
                archive=event.get('aggressor_flow_evidence')
                if not isinstance(archive,dict) or 'price_evidence_id' not in archive:continue
                key=(event['symbol'],event['close_time'],archive['price_evidence_id'])
                if key not in targets:continue
                if key in matched:raise ValueError('duplicate_original_source')
                original=targets[key];signal=original['signal'];cash=original['cash'];native=event['results'][cash['side']]
                if any(event[k]!=signal[k] for k in ('membership_sha256','entry_policy_sha256')):raise ValueError('source_version')
                if any(D(str(native[k]))!=D(signal[k]) for k in ('stop_price','target_price')):raise ValueError('original_geometry')
                flow=replay_work_archive(archive);opened=int(datetime.fromisoformat(cash['opened_at']).timestamp()*1000)
                if not flow['as_of_ms']<=event['recorded_at_ms']<=opened:raise ValueError('future_source_information')
                matched[key]=dict(candidate=cash['successor_candidate_id'],cash=cash,signal=signal,
                    original_native_result=native,original_input_archive=archive,flow_evidence=flow,
                    record_sha256=record,recorded_at_ms=event['recorded_at_ms'])
        proofs.append(dict(path=str(path),start=a,end=b,sha256=digest.hexdigest()))
    if previous!=head['previous_record_sha256'] or count!=head['rows']-start['rows']:raise ValueError('terminal_head_and_count')
    if set(matched)!=set(targets):raise ValueError('all_nine_sources_required')
    report=dict(rows=sorted(matched.values(),key=lambda r:r['cash']['opened_at']),anchor=anchor,captured_head=current,
        scanned_bytes=total,scanned_records=count,spans=proofs,forward_chain_across_midnight_verified=True,
        genesis_verified=False,actual_scope=9,matched=9,
        snapshot_sha256='b65e90feb70a0fc3e751650219e7d7341cdac2fcc23c54a2db89e8e12d55533b',
        parent_anchor_report_sha256='f8b916dffd2a5780b072404072c2be4aba076d39a7bb1e4bbc3d43fdbe8c6c71',
        request_count=0,financial_writes=0,economic_validation=False)
    target=STAGE/'successor_latest_closure_sources_20261013_v1.json'
    with target.open('x',encoding='utf-8') as out:json.dump(report,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k not in ('rows','anchor','captured_head','spans')}))


if __name__=='__main__':main()
