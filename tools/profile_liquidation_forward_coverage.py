"""Bounded event/connection readiness profile. No OI body, prices or outcomes."""
import argparse
from bisect import bisect_right
from collections import Counter,defaultdict
from datetime import datetime,timezone,timedelta
import hashlib
import json
import math
import os
from pathlib import Path
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
SYMBOLS=('BTCUSDT','ETHUSDT');BIN=900000;DAY=86400000


def merge_intervals(intervals):
    merged=[]
    for start,end in sorted(intervals):
        if type(start) is not int or type(end) is not int or end<=start:raise ValueError('positive_integer_interval')
        if merged and start<=merged[-1][1]:merged[-1][1]=max(end,merged[-1][1])
        else:merged.append([start,end])
    return merged


def fully_covered(intervals,start,end):
    i=bisect_right(intervals,[start,float('inf')])-1
    return i>=0 and intervals[i][0]<=start and intervals[i][1]>=end


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cutoff',required=True);args=parser.parse_args()
    if args.output.resolve().parent!=Path('/tmp/liquidation_forward_readiness_20261016') or args.output.exists():raise ValueError('new_cold_result')
    cutoff=datetime.fromisoformat(args.cutoff).astimezone(timezone.utc)
    if cutoff.hour or cutoff.minute or cutoff.second or cutoff.microsecond:raise ValueError('closed_utc_date_cutoff')
    cutoff_ms=int(cutoff.timestamp()*1000)
    os.nice(15)
    families={
      'force':ROOT/'data_lake/market_events/binance_usdm/force_order',
      'coverage':ROOT/'data_lake/market_events/binance_usdm/force_order_coverage',
      'oi':ROOT/'data_lake/market_state/binance_usdm/open_interest_5m'}
    inventory={}
    for kind,base in families.items():
        filename='events.jsonl' if kind=='force' else 'coverage.jsonl' if kind=='coverage' else 'observations.jsonl'
        paths=[p for p in sorted(base.glob('date=*/'+filename)) if p.parent.name[5:]<cutoff.strftime('%Y-%m-%d')]
        inventory[kind]=[dict(path=str(p.relative_to(ROOT)),bytes=p.stat().st_size,mtime_ns=p.stat().st_mtime_ns) for p in paths]
    total=sum(x['bytes'] for kind in ['force','coverage'] for x in inventory[kind])
    if total>256*1024**2:raise ValueError('event_coverage_read_budget')
    intervals=defaultdict(list);bins=defaultdict(lambda:dict(events=0,sell_events=0,sell_notional=0.0))
    hashes={};stats={};seen_events=set();first_valid_receipt=None;read_bytes=0;began=time.monotonic();next_pace=1024**2
    for kind in ['force','coverage']:
        previous=None;first=True;counts=Counter();first_previous=None
        for item in inventory[kind]:
            path=ROOT/item['path'];digest=hashlib.sha256()
            with path.open('rb') as stream:
                for raw in stream:
                    if len(raw)>128*1024 or not raw.endswith(b'\n'):raise ValueError('bounded_complete_jsonl_record')
                    digest.update(raw);read_bytes+=len(raw)
                    row=json.loads(raw);body={k:v for k,v in row.items() if k!='record_sha256'}
                    actual=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
                    if actual!=row.get('record_sha256'):raise ValueError('record_hash:'+kind)
                    if first:first_previous=row.get('previous_record_sha256');first=False
                    elif row.get('previous_record_sha256')!=previous:raise ValueError('chain_predecessor:'+kind)
                    previous=actual;counts['records']+=1
                    if row.get('runtime_authority')!='NONE' or row.get('source_completeness')!='LATEST_PER_SYMBOL_PER_1000MS_ONLY':raise ValueError('source_contract')
                    if kind=='coverage':
                        if row.get('connected') is True:
                            start=row['interval_start_ms'];end=row['interval_end_ms']
                            if row.get('duration_ms')!=end-start:raise ValueError('coverage_duration')
                            if end<=cutoff_ms:
                                for symbol in SYMBOLS:
                                    if symbol in row['covered_symbols']:intervals[symbol].append((start,end))
                    else:
                        symbol=row['symbol'];stamp=row['exchange_trade_time_ms'];receipt=row['received_at_ms']
                        if symbol not in SYMBOLS or row['order_status']!='FILLED':raise ValueError('frozen_event_domain')
                        identity=row['source_event_sha256']
                        if identity in seen_events:counts['duplicate_source_events']+=1;continue
                        seen_events.add(identity)
                        if receipt<cutoff_ms and stamp<cutoff_ms:
                            first_valid_receipt=receipt if first_valid_receipt is None else min(first_valid_receipt,receipt)
                            b=bins[(symbol,stamp//BIN*BIN)];b['events']+=1;counts[symbol]+=1
                            if row['order_side']=='SELL':
                                notional=float(row['notional'])
                                if not math.isfinite(notional) or notional<=0:raise ValueError('positive_event_notional')
                                b['sell_events']+=1;b['sell_notional']+=notional
                    if read_bytes>=next_pace:
                        delay=read_bytes/(8*1024**2)-(time.monotonic()-began)
                        if delay>0:time.sleep(min(delay,.25))
                        next_pace=read_bytes+1024**2
            if (path.stat().st_size,path.stat().st_mtime_ns)!=(item['bytes'],item['mtime_ns']):raise ValueError('closed_partition_changed')
            hashes[item['path']]=digest.hexdigest()
        stats[kind]=dict(counts,first_predecessor=first_previous,genesis_present=first_previous is None,verified_head=previous)
    if first_valid_receipt is None:raise ValueError('no_observed_valid_events')
    merged={s:merge_intervals(intervals[s]) for s in SYMBOLS}
    first_day=(first_valid_receipt//DAY+1)*DAY;days=[]
    for start in range(first_day,cutoff_ms,DAY):
        day=dict(date_utc=datetime.fromtimestamp(start/1000,timezone.utc).strftime('%Y-%m-%d'),symbols={})
        for symbol in SYMBOLS:
            valid=unknown=zero=events=sell_events=0
            for stamp in range(start,start+DAY,BIN):
                event=bins.get((symbol,stamp),dict(events=0,sell_events=0,sell_notional=0.0))
                events+=event['events'];sell_events+=event['sell_events']
                if fully_covered(merged[symbol],stamp,stamp+BIN):
                    valid+=1;zero+=event['events']==0
                else:unknown+=1
            day['symbols'][symbol]=dict(covered_15m_bins=valid,unknown_15m_bins=unknown,
                observed_events=events,observed_sell_events=sell_events,covered_zero_event_bins=zero)
        day['both_symbols_full_connection_day']=all(x['covered_15m_bins']==96 for x in day['symbols'].values())
        days.append(day)
    out=dict(captured_at=datetime.now(timezone.utc).isoformat(),cutoff_utc=args.cutoff,days=days,
       first_valid_event_receipt_utc=datetime.fromtimestamp(first_valid_receipt/1000,timezone.utc).isoformat(),
       complete_calendar_days_after_first_valid_event=len(days),both_symbols_full_connection_days=sum(d['both_symbols_full_connection_day'] for d in days),
       stats=stats,source_files=inventory,read_file_sha256=hashes,body_bytes_read=read_bytes,
       oi_body_read=False,oi_pit_readiness_proved=False,price_or_outcome_read=False,
       threshold_or_development_spec_frozen=False,source_is_complete_liquidation_tape=False,
       runtime_authority='NONE',financial_writes=0,exchange_requests=0,runtime_changes=0,
       implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with args.output.open('x') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k not in ['days','source_files','read_file_sha256']}))


if __name__=='__main__':main()
