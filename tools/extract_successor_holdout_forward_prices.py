"""Bounded archival forward receipts; does not fetch or change market data."""
import argparse
from collections import defaultdict
from datetime import datetime,timezone,timedelta
import hashlib
import json
from pathlib import Path

FIVE=300_000


def choose_forward(variants,clock):
    visible=[b for b in variants if type(b.get('received_at_ms')) is int
        and clock<b['received_at_ms']<clock+FIVE]
    if not visible:return None,False
    conflict=len({tuple(float(b[k]) for k in ('open','high','low','close')) for b in visible})>1
    return min(visible,key=lambda b:b['received_at_ms']),conflict


def extract(source,lake):
    if not 1<=len(source['rows'])<=100:raise ValueError('cohort_bound')
    intervals=defaultdict(list)
    for r in source['rows']:
        first=r['pattern']['first_breakout_close_time']
        intervals[r['symbol']].append((first+FIVE,first+24*FIVE))
    start=min(a for ranges in intervals.values() for a,b in ranges)
    end=max(b for ranges in intervals.values() for a,b in ranges)
    if end-start>24*3600000:raise ValueError('time_bound')
    day=datetime.fromtimestamp(start/1000,timezone.utc).date();last=datetime.fromtimestamp(end/1000,timezone.utc).date()
    files=[]
    while day<=last:
        files.extend(sorted((lake/('date='+day.isoformat())).glob('segment=*.jsonl')));day+=timedelta(days=1)
    sizes={p:p.stat().st_size for p in files}
    if len(files)>64 or sum(sizes.values())>2*1024**3:raise ValueError('archive_resource_bound')
    variants=defaultdict(lambda:defaultdict(list));provenance=[]
    for path,size in sizes.items():
        digest=hashlib.sha256();read=0
        with path.open('rb') as handle:
            while read<size:
                line=handle.readline(size-read);read+=len(line);digest.update(line)
                if not line:raise ValueError('archive_truncated')
                if not line.endswith(b'\n'):raise ValueError('incomplete_captured_line')
                if len(line)>16*1024**2:raise ValueError('event_bound')
                if not any(k in line for k in (b'"LIVE_CLOSED_RECEIPT"',b'"REST_HISTORY_OBSERVATION"')):continue
                e=json.loads(line)
                receipts=[e['receipt']] if e.get('kind')=='LIVE_CLOSED_RECEIPT' else e.get('receipts',[])
                for b in receipts:
                    symbol=b.get('symbol');clock=b.get('close_time')
                    if symbol not in intervals or type(clock) is not int or not any(a<=clock<=z for a,z in intervals[symbol]):continue
                    if b.get('market_environment')!='binance_usdm_public' or b.get('timeframe')!='5m' or b.get('closed') is not True:
                        raise ValueError('foreign_source')
                    group=variants[symbol][clock]
                    if not any(v['source_ref']==b['source_ref'] for v in group):
                        if len(group)>=16:raise ValueError('variant_bound')
                        group.append(b)
        provenance.append(dict(path=str(path),captured_prefix_bytes=size,prefix_sha256=digest.hexdigest()))
    rows=[]
    for original in source['rows']:
        r=dict(original);first=r['pattern']['first_breakout_close_time'];signal=r['pattern']['signal_close_time']
        post=[];conflicts=set(r['conflicting_close_times'])
        for clock in range(signal+FIVE,first+24*FIVE+1,FIVE):
            bar,conflict=choose_forward(variants[r['symbol']].get(clock,[]),clock)
            if bar is not None:post.append(bar)
            if conflict:conflicts.add(clock)
        r.update(public_post_bars=post,conflicting_close_times=sorted(conflicts));rows.append(r)
    return dict(rows=rows,archive_prefixes=provenance,bytes_scanned=sum(sizes.values()),
        exchange_requests=0,financial_writes=0,role='EXISTING_PUBLIC_RECEIPTS_NOT_DEMO_FILLS',
        retained_causal_prefixes_unchanged=True,archive_chain_authentication='NOT_ASSERTED_BY_PREFIX_HASHES')


def main():
    p=argparse.ArgumentParser()
    for key in ('source','lake','output'):p.add_argument(key,type=Path)
    a=p.parse_args()
    if a.output.exists():raise ValueError('new_output_required')
    raw=a.source.read_bytes()
    if len(raw)>32*1024**2:raise ValueError('source_bound')
    result=extract(json.loads(raw),a.lake);result['source_sha256']=hashlib.sha256(raw).hexdigest()
    a.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(dict(rows=len(result['rows']),bytes_scanned=result['bytes_scanned'],
        forward_bars=sum(len(r['public_post_bars']) for r in result['rows']),output=str(a.output))))


if __name__=='__main__':main()
