"""Read-only, streaming committed-day audit extraction. Never acquires writer lock.

Validates every scanned row and chain through a frozen durable-head cutoff.
The first predecessor is a declared partition-boundary anchor, not genesis proof.
No writer recovery, truncation, live-file modification or market request.
"""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
from research_lab.cpc_successor_v1.segmented_audit_v2 import canonical,digest
from research_lab.cpc_successor_v1.five_minute_source_v2 import visible_public_bars
from tools.analyze_successor_unselected_formation import load_source

MAX_DAY=512*1024**2
MAX_ROW=1000000
MAX_RECEIPTS=100000
FIVE=300000


def extract(root,seed,contracts,*,captured_head=None):
    raw=canonical(captured_head) if captured_head is not None else (root/'durable_head.json').read_bytes()
    if len(raw)>4096:raise ValueError('head_bound')
    envelope=json.loads(raw);head=envelope['head']
    if envelope['head_sha256']!=digest(canonical(head)):raise ValueError('head_checksum')
    if (head['schema_version']!='CPCSuccessorSegmentHeadV2' or
            type(head['segment']) is not int or not 1<=head['segment']<=8 or
            type(head['daily_bytes']) is not int or not 0<head['daily_bytes']<=MAX_DAY):
        raise ValueError('committed_day_bound')
    day=head['day'];day_start=int(datetime.strptime(day,'%Y-%m-%d').replace(tzinfo=timezone.utc).timestamp()*1000)
    if not day_start<=seed['saved_at_ms']<day_start+86400000:raise ValueError('seed_not_same_day')
    latest={s:rows[-1]['close_time'] for s,rows in seed['histories'].items()}
    histories={s:{} for s in latest};rows_read=bytes_read=duplicates=retained_count=0;previous=None;first_anchor=None
    counts=Counter();segments=[];last_recorded=0
    for number in range(1,head['segment']+1):
        path=root/('date='+day)/('segment=%06d.jsonl'%number)
        limit=head['segment_bytes'] if number==head['segment'] else path.stat().st_size
        if not 0<limit<=67108864 or bytes_read+limit>MAX_DAY:raise ValueError('segment_bound')
        sha=hashlib.sha256();offset=0
        with path.open('rb') as stream:
            while offset<limit:
                line=stream.readline(min(MAX_ROW+1,limit-offset))
                if not line.endswith(b'\n') or len(line)>MAX_ROW:raise ValueError('committed_row_torn_or_bound')
                sha.update(line);offset+=len(line);row=json.loads(line);claimed=row.pop('record_sha256')
                if digest(canonical(row))!=claimed:raise ValueError('audit_record_checksum')
                if rows_read==0:first_anchor=row['previous_record_sha256']
                elif row['previous_record_sha256']!=previous:raise ValueError('audit_chain_gap')
                previous=claimed;rows_read+=1;counts[row['kind']]+=1
                recorded=row['recorded_at_ms']
                if type(recorded) is not int or not day_start<=recorded<day_start+86400000:
                    raise ValueError('audit_partition_clock')
                last_recorded=max(last_recorded,recorded)
                if row['kind']!='LIVE_CLOSED_RECEIPT':continue
                receipt=row['receipt'];symbol=receipt['symbol'];close=receipt['close_time']
                if symbol not in latest or close<=latest[symbol]:continue
                if (row['membership_sha256']!=contracts['membership'] or row['policy_sha256']!=contracts['feed']
                        or row['entry_policy_sha256']!=contracts['entry']):raise ValueError('archive_contract_drift')
                if receipt.get('receipt_origin')!='LIVE_WS_CLOSED_EVENT':raise ValueError('archive_origin')
                visible_public_bars([receipt],symbol=symbol,as_of_ms=receipt['received_at_ms'],max_close_delay_ms=15000)
                if receipt['received_at_ms']>recorded:raise ValueError('audit_before_receipt')
                if close in histories[symbol]:
                    old=histories[symbol][close]
                    if any(float(old[k])!=float(receipt[k]) for k in ('open','high','low','close')):
                        raise ValueError('archive_duplicate_price_conflict')
                    duplicates+=1
                    if receipt['received_at_ms']<old['received_at_ms']:histories[symbol][close]=receipt
                else:
                    histories[symbol][close]=receipt;retained_count+=1
                if retained_count>MAX_RECEIPTS:raise ValueError('receipt_bound')
        bytes_read+=offset;segments.append(dict(path=str(path.relative_to(root)),committed_bytes=limit,sha256=sha.hexdigest()))
    if bytes_read!=head['daily_bytes'] or previous!=head['previous_record_sha256']:raise ValueError('committed_head_anchor_mismatch')
    errors=[]
    for symbol,found in histories.items():
        clocks=sorted(found);expected=latest[symbol]+FIVE
        if clocks and (clocks[0]!=expected or any(b-a!=FIVE for a,b in zip(clocks,clocks[1:]))):
            errors.append(dict(symbol=symbol,reason='archive_closed_bar_gap'))
    body=dict(schema_version='SuccessorFormationCommittedArchiveV1',histories={s:[v[t] for t in sorted(v)] for s,v in histories.items()},
        contracts=contracts,seed_saved_at_ms=seed['saved_at_ms'],saved_at_ms=last_recorded,
        proof=dict(captured_head=envelope,segments=segments,scanned_rows=rows_read,scanned_bytes=bytes_read,
            first_partition_predecessor=first_anchor,genesis_or_prior_partition_verified=False,
            terminal_head_verified=True,counts=dict(counts),duplicate_receipts=duplicates),
        unavailable=errors,runtime_authority='NONE',execution_authority='NONE',economic_validation=False,
        exchange_requests=0,financial_writes=0)
    return dict(body,archive_sha256=digest(canonical(body)))


def main():
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('seed',type=Path)
    p.add_argument('contracts',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--captured-head',type=Path);args=p.parse_args()
    if args.output.exists():raise ValueError('immutable_new_output_required')
    seed,seed_sha,contracts=load_source(args.seed,args.contracts)
    captured=None
    if args.captured_head:
        if args.captured_head.stat().st_size>4096:raise ValueError('head_file_bound')
        captured=json.loads(args.captured_head.read_bytes())
    result=extract(args.root,seed,contracts,captured_head=captured);result['seed_file_sha256']=seed_sha
    raw=canonical(result)+b'\n'
    if len(raw)>96*1024**2:raise ValueError('cold_archive_output_bound')
    with args.output.open('xb') as stream:stream.write(raw)
    print(json.dumps(dict(output_sha256=digest(raw),receipts=sum(len(v) for v in result['histories'].values()),
        symbols=len(result['histories']),unavailable=result['unavailable'],proof=result['proof'],output_bytes=len(raw))))

if __name__=='__main__':main()
