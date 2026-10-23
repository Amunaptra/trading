"""Reuse certified spans; selectively preserve nine symbols' existing receipts."""
import hashlib
import json
from pathlib import Path
import re
STAGE=Path('/tmp/successor_impulse_origin_20261010')


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()


def main():
    source=STAGE/'successor_latest_closure_sources_20261013_v1.json';raw=source.read_bytes();parent=json.loads(raw)
    if not parent['forward_chain_across_midnight_verified'] or parent['matched']!=9:raise ValueError('certified_parent')
    symbols={r['cash']['symbol'] for r in parent['rows']}
    earliest=min(r['signal']['close_time'] for r in parent['rows'])
    selected=re.compile(b'|'.join(re.escape(b'"symbol":'+json.dumps(s).encode()) for s in symbols))
    receipts=[];total=0
    for span in parent['spans']:
        path=Path(span['path']).resolve();start,end=span['start'],span['end']
        lake=Path('/mnt/SlotEng/Project/trading/data_lake/cpc_successor/entry_v2_coverage').resolve()
        if not path.is_relative_to(lake) or not 0<=start<=end<=67108864 or total+end-start>384*1024**2:raise ValueError('span_bound')
        digest=hashlib.sha256();pos=start
        with path.open('rb') as f:
            f.seek(start)
            while pos<end:
                line=f.readline(min(1000001,end-pos));pos+=len(line);digest.update(line)
                if not line.endswith(b'\n') or len(line)>1000000:raise ValueError('complete_row_bound')
                if b'"kind":"LIVE_CLOSED_RECEIPT"' not in line or not selected.search(line):continue
                row=json.loads(line);claimed=row.pop('record_sha256')
                if hashlib.sha256(canonical(row)).hexdigest()!=claimed:raise ValueError('selected_record_hash')
                receipt=row['receipt']
                if receipt['symbol'] not in symbols or receipt['close_time']<earliest:continue
                receipts.append(dict(receipt=receipt,record_sha256=claimed,recorded_at_ms=row['recorded_at_ms']))
        if digest.hexdigest()!=span['sha256']:raise ValueError('certified_span_changed')
        total+=end-start
    result=dict(parent_sha256=hashlib.sha256(raw).hexdigest(),receipts=receipts,rehashed_bytes=total,
        previous_chain_proof_reused=True,new_head_or_genesis_verified=False,
        receipt_role='PUBLIC_CLOSED_5M_NOT_PUBLIC_MARK_OR_DEMO_EXECUTION_TICKS',request_count=0,financial_writes=0)
    target=STAGE/'successor_latest_public_followups_20261013_v1.json'
    with target.open('x',encoding='utf-8') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps(dict(parent_sha256=result['parent_sha256'],receipts=len(receipts),rehashed_bytes=total)))


if __name__=='__main__':main()
