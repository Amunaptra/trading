"""Pre-outcome context facts, fixed clocks, source windows and typed OI."""
import argparse
from bisect import bisect_right
from collections import Counter,defaultdict
from datetime import datetime,timezone
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3

ROOT=Path('/mnt/SlotEng/Project/trading')
PACK=ROOT/'data_lake/research/liquidation_forward_measurement_v2/readiness_20261016_v1'
STAGE=Path('/tmp/liquidation_causal_contrast_20261016')
BIN=900000;FIVE=300000;DAY=86400000
TARGETS=('BTCUSDT','ETHUSDT')
START=int(datetime(2026,10,7,tzinfo=timezone.utc).timestamp()*1000)
END=int(datetime(2026,10,16,tzinfo=timezone.utc).timestamp()*1000)
HISTORY_START=int(datetime(2026,9,6,tzinfo=timezone.utc).timestamp()*1000)


def union(intervals):
    result=[]
    for start,end in sorted(intervals,key=lambda pair:(pair[0],pair[1])):
        if end<=start:raise ValueError('positive_interval')
        if result and start<=result[-1][1]:result[-1][1]=max(result[-1][1],end)
        else:result.append([start,end])
    return result


def coverage_bound(segments,start,end):
    """Smallest proven publication upper bound of a covering subset."""
    available=[]
    for left,right,known in sorted((s for s in segments if s[2] is not None),key=lambda s:s[2]):
        available=union(available+[(left,right)])
        if any(a<=start and b>=end for a,b in available):return known
    return None


def amount_known(receipts,cumulative,at):
    n=bisect_right(receipts,at)
    return cumulative[n-1] if n else 0.0


def tail_rank(values,current):
    return sum(v<=current for v in values)/len(values) if values else None


def oi_group(pre,post):
    if pre is None or post is None:return 'UNKNOWN_OI'
    if min(pre['quantity'],post['quantity'],pre['value'],post['value'])<=0:return 'UNKNOWN_OI'
    if post['quantity']<pre['quantity']:return 'NET_Q_DOWN'
    if post['value']<pre['value']:return 'VALUE_ONLY_DOWN'
    return 'OTHER_KNOWN'


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--protocol',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_cold_facts')
    os.nice(15)
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    manifest=json.loads((PACK/'manifest.json').read_bytes())
    coverage_name='liquidation_forward_coverage_readiness_20261016_v1.json'
    coverage=json.loads((PACK/coverage_name).read_bytes())
    dbpath=PACK/'oi_target_locators_20261016_v2.sqlite'
    if sha(dbpath)!=manifest['files'][dbpath.name] or sha(PACK/coverage_name)!=manifest['files'][coverage_name]:raise ValueError('pinned_read_model_identity')
    records={};source_hashes={}
    for kind in ['force','coverage']:
        rows=[]
        for item in coverage['source_files'][kind]:
            path=ROOT/item['path'];digest=hashlib.sha256()
            with path.open('rb') as stream:
                for raw in stream:
                    digest.update(raw);rows.append(json.loads(raw))
            if digest.hexdigest()!=coverage['read_file_sha256'][item['path']]:raise ValueError('pinned_source_file_drift')
            source_hashes[item['path']]=digest.hexdigest()
        records[kind]=rows
    # A successor's clock is reached only after the previous synchronous
    # append/fsync completed. Do not pretend interval_end is append time.
    by_window=defaultdict(list)
    ledger=records['coverage']
    for i,row in enumerate(ledger):
        if row.get('connected') is not True:continue
        start=row['interval_start_ms'];end=row['interval_end_ms']
        successor=ledger[i+1] if i+1<len(ledger) else None
        upper=successor['interval_end_ms'] if successor and successor['interval_end_ms']>end else None
        for bin_start in range(max(HISTORY_START,start//BIN*BIN),min(END,((end-1)//BIN+1)*BIN),BIN):
            for symbol in TARGETS:
                if symbol in row['covered_symbols']:
                    by_window[(symbol,bin_start)].append((max(start,bin_start),min(end,bin_start+BIN),upper))
    bounds={key:coverage_bound(parts,key[1],key[1]+BIN) for key,parts in by_window.items()}
    event_bins=defaultdict(list);seen=set()
    for row in records['force']:
        if row['source_event_sha256'] in seen:continue
        seen.add(row['source_event_sha256'])
        if row['symbol'] not in TARGETS or row['order_side']!='SELL':continue
        notional=float(row['notional'])
        if not math.isfinite(notional) or notional<=0:raise ValueError('positive_sampled_sell_amount')
        event_bins[(row['symbol'],row['exchange_trade_time_ms']//BIN*BIN)].append((row['received_at_ms'],notional))
    prefixes={}
    for key,events in event_bins.items():
        receipts=[];cumulative=[];total=0.0
        for receipt,amount in sorted(events):
            receipts.append(receipt);total+=amount;cumulative.append(total)
        prefixes[key]=(receipts,cumulative)
    del records
    def sampled_amount(symbol,stamp,at):
        key=(symbol,stamp);known=bounds.get(key)
        if known is None or known>at:return None
        receipts,sums=prefixes.get(key,([],[]))
        return amount_known(receipts,sums,at)
    db=sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True);oi=defaultdict(list);oi_read_bytes=0
    for name in [r[0] for r in db.execute('SELECT path FROM files ORDER BY path')]:
        with (ROOT/name).open('rb') as stream:
            for offset,length,symbol,period,receipt,expected in db.execute('SELECT byte_offset,byte_length,symbol,period_end_ms,received_at_ms,record_sha256 FROM locators WHERE path=? AND valid=1 ORDER BY byte_offset',(name,)):
                stream.seek(offset);raw=stream.read(length);oi_read_bytes+=length;row=json.loads(raw)
                body={k:v for k,v in row.items() if k!='record_sha256'}
                if row['record_sha256']!=expected or hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()!=expected:raise ValueError('target_oi_identity')
                oi[(symbol,period)].append(dict(quantity=float(row['sum_open_interest']),value=float(row['sum_open_interest_value']),received_at_ms=receipt,record_sha256=expected))
    db.close()
    def reference(symbol,period,at):
        available=[r for r in oi.get((symbol,period),[]) if r['received_at_ms']<=at]
        if not available:return None
        values={(r['quantity'],r['value']) for r in available}
        if len(values)!=1:return None
        return min(available,key=lambda r:(r['received_at_ms'],r['record_sha256']))
    rows=[];counts=Counter()
    for symbol in TARGETS:
        for start in range(START,END,BIN):
            at=start+2*BIN+FIVE
            fact=dict(symbol=symbol,bin_start_ms=start,bin_end_ms=start+BIN,assessment_ms=at,
                reference_ms=at+FIVE,history_policy='OBSERVED_PRIOR_HISTORY_DIAGNOSTIC_NOT_V1_WARMUP_OK',
                status=None,tail_rank=None,history_known_bins=0,history_unknown_bins=0)
            if at>=END:
                fact['status']='CENSORED_ASSESSMENT';rows.append(fact);counts[fact['status']]+=1;continue
            amount=sampled_amount(symbol,start,at)
            if amount is None:
                fact['status']='UNKNOWN_SHOCK_SOURCE';rows.append(fact);counts[fact['status']]+=1;continue
            history=[sampled_amount(symbol,t,at) for t in range(start-30*DAY,start,BIN)]
            valid=[v for v in history if v is not None]
            rank=tail_rank(valid,amount)
            fact.update(sell_notional=amount,tail_rank=rank,history_known_bins=len(valid),history_unknown_bins=len(history)-len(valid))
            if rank is None:
                fact['status']='UNKNOWN_HISTORY'
            elif amount<=0 or rank<.95:
                fact['status']='NOT_TAIL'
            else:
                pre=reference(symbol,start,at);post=reference(symbol,start+BIN,at)
                following=sampled_amount(symbol,start+BIN,at)
                fact.update(status='OBSERVED_TAIL',oi_group=oi_group(pre,post),pre_oi=pre,post_oi=post,
                    following_sell_notional=following,flow_state='UNKNOWN_FLOW' if following is None else 'FLOW_DECLINED' if following<amount else 'NOT_DECLINED',
                    shock_coverage_publication_upper_ms=bounds.get((symbol,start)),
                    following_coverage_publication_upper_ms=bounds.get((symbol,start+BIN)))
            rows.append(fact);counts[fact['status']]+=1
    out=dict(candidate_id='FDD_Q_FLOW_CONTEXT_CONTRAST_20261016_V1',captured_at=datetime.now(timezone.utc).isoformat(),
       protocol_sha256=sha(args.protocol),source_pack_manifest_sha256=sha(PACK/'manifest.json'),
       implementation_sha256=sha(Path(__file__)),assessment_start_ms=START,assessment_end_ms=END,
       counts=dict(counts),tail_strata=dict(Counter(r.get('oi_group','')+'/'+r.get('flow_state','') for r in rows if r['status']=='OBSERVED_TAIL')),
       rows=rows,source_file_sha256=source_hashes,oi_target_bytes_read=oi_read_bytes,
       independent_price_or_outcome_read=False,production_history_policy_changed=False,
       source_is_complete_liquidation_tape=False,runtime_authority='NONE',runtime_changes=0,financial_writes=0,exchange_requests=0)
    with args.output.open('x') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k not in ['rows','source_file_sha256']}))


if __name__=='__main__':main()
