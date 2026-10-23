"""One earlier observed price-leg clock, bounded tail and read-only reservation."""
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
from research_lab.cpc_successor_v1.signal_plan_v2 import candidate_identity


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()


def main():
    raw=(STAGE/'successor_fresh_flow_closures_20261013_v1.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!='f8b916dffd2a5780b072404072c2be4aba076d39a7bb1e4bbc3d43fdbe8c6c71':raise ValueError('anchor_pin')
    anchor=json.loads(raw)['captured_head'];head=anchor['head']
    if head['day']!='2026-10-12' or head['segment']!=16:raise ValueError('frozen_tail_scope')
    if hashlib.sha256(canonical(head)).hexdigest()!=anchor['head_sha256']:raise ValueError('head_pin')
    lake=ROOT/'data_lake/cpc_successor/entry_v2_coverage/date=2026-10-12'
    earlier=lake/'segment=000015.jsonl';current=lake/'segment=000016.jsonl'
    if earlier.stat().st_size>67108864 or head['segment_bytes']>67108864:raise ValueError('segment_bound')
    spans=[];previous=None;first_predecessor=None;count=0;matches=[]
    for path,start,end in ((earlier,max(0,earlier.stat().st_size-32*1024**2),earlier.stat().st_size),
                           (current,0,head['segment_bytes'])):
        digest=hashlib.sha256()
        with path.open('rb') as f:
            f.seek(start)
            if start:f.readline(1000001);start=f.tell()
            at=start
            while at<end:
                line=f.readline(min(1000001,end-at));at+=len(line);digest.update(line)
                if not line.endswith(b'\n') or len(line)>1000000:raise ValueError('complete_row_bound')
                row=json.loads(line);record=row.pop('record_sha256')
                if hashlib.sha256(canonical(row)).hexdigest()!=record:raise ValueError('row_hash')
                if previous is None:first_predecessor=row['previous_record_sha256']
                elif row['previous_record_sha256']!=previous:raise ValueError('tail_chain')
                previous=record;count+=1
                if row['kind']=='PATTERN_EVALUATION' and row['symbol']=='ONEUSDT' and row['close_time']==1791840899999:
                    matches.append(dict(record_sha256=record,event=row))
        spans.append(dict(path=str(path),start=start,end=end,sha256=digest.hexdigest()))
    if previous!=head['previous_record_sha256']:raise ValueError('tail_terminal_anchor')
    if len(matches)!=1:raise ValueError('exact_one_decision_required')
    cid=candidate_identity('ONEUSDT','short',1791840899999)
    ledger=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    with sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True) as db:
        found=db.execute('SELECT payload FROM reservations WHERE candidate=?',(cid,)).fetchone()
        reservation=json.loads(found[0]) if found else None
    result=dict(observed_two_turn_first_close=1791840899999,candidate_identity=cid,
        original_pattern=matches[0],current_reservation=reservation,
        reservation_absence_not_full_order_history_proof=reservation is None,spans=spans,anchor=anchor,
        tail_chain_terminal_verified=True,first_predecessor=first_predecessor,genesis_or_earlier_history_verified=False,
        scanned_records=count,request_count=0,financial_writes=0)
    target=STAGE/'successor_one_first_leg_decision_20261013_v1.json'
    with target.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(scanned_records=count,reservation_found=reservation is not None,
        source_short=matches[0]['event']['results']['short'])))


if __name__=='__main__':main()
