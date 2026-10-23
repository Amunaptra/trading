"""Bounded read-only Demo collector candle tails for frozen original sources.

Trade-price candles are NOT Mark ticks or protective-trigger execution proof.
"""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
from decimal import Decimal as D

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
MAX_TAIL=2*1024**2


def ms(value):return int(datetime.fromisoformat(value).timestamp()*1000)


def select_tail(path,lower,upper):
    limit=path.stat().st_size;start=max(0,limit-MAX_TAIL)
    with path.open('rb') as stream:stream.seek(start);raw=stream.read(limit-start)
    complete=raw.splitlines(keepends=True)
    if start:complete=complete[1:]
    if complete and not complete[-1].endswith(b'\n'):complete=complete[:-1]
    rows=[]
    for line in complete:
        if len(line)>65536:raise ValueError('candle_row_bound')
        row=json.loads(line)
        if lower<=row['close_time']<=upper and row.get('closed') is True:rows.append(row)
    return dict(path=str(path),captured_size=limit,offset=start,bytes_read=len(raw),tail_sha256=hashlib.sha256(raw).hexdigest(),
        earliest_complete_close=min((json.loads(l)['close_time'] for l in complete),default=None),rows=rows)


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output')
    source_raw=(STAGE/'successor_joint_original_sources_20261014_v1.json').read_bytes();source=json.loads(source_raw)
    if len(source['rows'])!=43 or source['matched']!=43 or source['missing']:raise ValueError('whole43')
    symbols=sorted({r['cash']['symbol'] for r in source['rows']});captures=[]
    for symbol in symbols:
        members=[r for r in source['rows'] if r['cash']['symbol']==symbol]
        lower=min(r['signal']['close_time'] for r in members)
        upper=max(((ms(r['cash']['closed_at'])//300000)+1)*300000-1 for r in members)
        path=ROOT/'ws_collector/data/klines'/symbol/'5m.jsonl'
        if not symbol.isalnum():raise ValueError('symbol')
        capture=select_tail(path,lower,upper) if path.exists() else dict(path=str(path),rows=[],quality='FILE_ABSENT',bytes_read=0)
        capture.update(symbol=symbol,requested_lower=lower,requested_upper=upper);captures.append(capture)
    out=dict(symbols=captures,source_sha256=hashlib.sha256(source_raw).hexdigest(),
        bytes_read=sum(r['bytes_read'] for r in captures),exchange_requests=0,financial_writes=0,
        collector_writes=0,runtime_authority='NONE',price_type='COLLECTOR_TRADE_PRICE_NOT_DEMO_MARK',
        source_environment_must_be_checked_per_row=True,full_tick_path=False)
    with args.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps(dict(symbols=len(symbols),bytes_read=out['bytes_read'],rows=sum(len(r['rows']) for r in captures))))


if __name__=='__main__':main()
