"""Bounded, positive follow-up records; no market or Collector writes."""
from pathlib import Path
import json
import os
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_first_post_clock_stop_20261017')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(Path('/tmp/successor_impulse_origin_20261010/tools')),*tools.__path__]
from tools.capture_successor_short_cluster_sources import record,endpoints,canonical,sha,MAX_ROW
from tools.capture_successor_joint_sources import positive_locator_ranges
from tools.capture_successor_demo_followthrough import select_tail
os.nice(15)
owner=json.loads((STAGE/'owner_capture.json').read_bytes())['owner']
t=owner['signal_plan']['close_time'];wanted={t+300000,t+600000};symbol=owner['symbol']
lake=ROOT/'data_lake/cpc_successor/entry_v2_coverage'
envelope=json.loads((lake/'durable_head.json').read_bytes());head=envelope['head']
if sha(canonical(head))!=envelope['head_sha256']:raise ValueError('head_checksum')
headers=[]
for path in sorted((lake/('date='+head['day'])).glob('segment=*.jsonl')):
    n=int(path.stem.split('=')[1])
    if n>head['segment']:continue
    headers.append(endpoints(path,head['segment_bytes'] if n==head['segment'] else path.stat().st_size))
if len(headers)>128:raise ValueError('day_bound')
selected=[h for h in headers if any(h['first_recorded_ms']<=w+300000 and h['last_recorded_ms']>=w for w in wanted)]
found={};total=0;spans=[]
for h in selected:
    for start,end in positive_locator_ranges(h,sorted(wanted)):
        digest=__import__('hashlib').sha256()
        with Path(h['path']).open('rb') as stream:
            stream.seek(start)
            if start:stream.readline(MAX_ROW+1)
            begin=stream.tell()
            while stream.tell()<end:
                offset=stream.tell();line=stream.readline(min(MAX_ROW+1,h['committed_bytes']-offset))
                if not line:break
                total+=len(line);digest.update(line)
                if total>32*1024**2:raise ValueError('bounded_positive_reads')
                if not line.endswith(b'\n') or len(line)>MAX_ROW:raise ValueError('row_bound')
                if b'"kind":"PATTERN_EVALUATION"' not in line or ('"symbol":"'+symbol+'"').encode() not in line:continue
                event,claimed=record(line)
                if event['symbol']==symbol and event['close_time'] in wanted:
                    pointer=dict(path=h['path'],offset=offset,bytes=len(line),record_sha256=claimed)
                    if event['close_time'] in found and found[event['close_time']]['pointer']!=pointer:raise ValueError('duplicate_event')
                    found[event['close_time']]=dict(event=event,pointer=pointer)
            spans.append(dict(path=h['path'],start=begin,end=stream.tell(),sha256=digest.hexdigest()))
demo=select_tail(ROOT/'ws_collector/data/klines'/symbol/'5m.jsonl',t,t+900000)
out=dict(public_followups=found,missing_clocks=sorted(wanted-set(found)),public_spans=spans,
    scanned_bytes=total,demo_trade_price_not_mark=demo,exchange_requests=0,
    runtime_changes=0,financial_writes=0,absence_inferred=False,full_chain_verified=False)
with (STAGE/'followup.json').open('x') as stream:json.dump(out,stream,sort_keys=True,indent=2)
print(json.dumps(dict(matched=len(found),missing=out['missing_clocks'],scanned_bytes=total,demo_bars=len(demo['rows']))))
