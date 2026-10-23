"""Append existing archived PUBLIC outcomes, never change original entry inputs."""
import argparse,gzip,hashlib,json,sys
from datetime import datetime,timezone,timedelta
from decimal import Decimal as D
from pathlib import Path
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.capture_successor_short_cluster_sources import record,canonical,MAX_ROW

# Fixed before reading these outcomes; still a partial horizon, NOT the24h limit.
END=1792008299999  # 2026-10-14T20:04:59.999Z


def signature(bar):return tuple(D(str(bar[k])) for k in ('open','high','low','close'))


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    zipped=a.output.with_suffix('.json.gz')
    if a.output.exists() or zipped.exists() or a.output.resolve().parent!=STAGE:raise ValueError('new_cold_outputs')
    parent=STAGE/'successor_matched_rule_controls_20261015_v2.json';raw=parent.read_bytes();source=json.loads(raw)
    if hashlib.sha256(raw).hexdigest()!='2c6ec204f4ac594f0c0b59bc37f6b3b820210c4f215dc2666f27e5a7f1e1ef3c':raise ValueError('frozen_matched_inputs')
    paths={};conflicts={};earliest={}
    for r in source['rows']:
        symbol=r['symbol'];bucket=paths.setdefault(symbol,{});conflicts.setdefault(symbol,set()).update(r['future_conflicting_clocks'])
        earliest[symbol]=min(earliest.get(symbol,r['close_time']),r['close_time'])
        for b in r['future_bars']:
            t=b['close_time']
            if t in bucket and signature(bucket[t])!=signature(b):conflicts[symbol].add(t)
            elif t not in bucket:bucket[t]=b
    lake=ROOT/'data_lake/cpc_successor/entry_v2_coverage';envelope=json.loads((lake/'durable_head.json').read_bytes());head=envelope['head']
    if hashlib.sha256(canonical(head)).hexdigest()!=envelope['head_sha256']:raise ValueError('head_checksum')
    first=datetime(2026,10,14,tzinfo=timezone.utc).date();last=datetime.fromisoformat(head['day']).date()
    if not 0<=(last-first).days<=1:raise ValueError('capture_day_bound')
    spans=[]
    for offset in range((last-first).days+1):
        day=(first+timedelta(days=offset)).isoformat()
        for file in sorted((lake/('date='+day)).glob('segment=*.jsonl')):
            segment=int(file.stem.split('=')[1])
            if offset==0 and segment<=25:continue
            if day==head['day'] and segment>head['segment']:continue
            size=head['segment_bytes'] if day==head['day'] and segment==head['segment'] else file.stat().st_size
            if not 0<size<=67108864:raise ValueError('committed_span_bound')
            spans.append(dict(path=str(file),bytes=size))
    budget=sum(s['bytes'] for s in spans)
    if not spans or budget>1024**3:raise ValueError('one_gib_outcome_extension_bound')
    retained=0
    for span in spans:
        pos=0;digest=hashlib.sha256()
        with Path(span['path']).open('rb') as f:
            while pos<span['bytes']:
                line=f.readline(min(MAX_ROW+1,span['bytes']-pos));pos+=len(line);digest.update(line)
                if not line.endswith(b'\n') or len(line)>MAX_ROW:raise ValueError('complete_committed_row')
                if b'"kind":"LIVE_CLOSED_RECEIPT"' not in line:continue
                event,claimed=record(line);bar=event['receipt'];symbol=bar['symbol'];t=bar['close_time']
                if symbol not in paths or not earliest[symbol]<t<=END:continue
                if bar['market_environment']!='binance_usdm_public' or bar['timeframe']!='5m' or bar['closed'] is not True:
                    raise ValueError('original_public_receipt')
                projection={k:bar[k] for k in ('open','high','low','close','close_time')}
                if t in paths[symbol] and signature(paths[symbol][t])!=signature(bar):conflicts[symbol].add(t)
                elif t not in paths[symbol]:paths[symbol][t]=projection
                retained+=1
        span['sha256']=digest.hexdigest()
        print(json.dumps(dict(segment=span['path'],outcome_receipts=retained)),flush=True)
    for r in source['rows']:
        symbol=r['symbol'];r['future_bars']=[paths[symbol][t] for t in sorted(paths[symbol]) if r['close_time']<t<=END]
        r['future_conflicting_clocks']=[t for t in sorted(conflicts[symbol]) if r['close_time']<t<=END]
    source['outcome_extension']=dict(parent_sha256=hashlib.sha256(raw).hexdigest(),captured_at=datetime.now(timezone.utc).isoformat(),
        captured_head=envelope,spans=spans,scanned_bytes=budget,retained_receipts=retained,
        outcome_end=END,original_source_or_match_changed=False,full_24h_horizon=False,
        full_chain_or_genesis_verified=False,absence_proved=False,
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    serialized=json.dumps(source,sort_keys=True,indent=2).encode()
    if len(serialized)>64*1024**2:raise ValueError('cold_extended_output_bound')
    with a.output.open('xb') as f:f.write(serialized)
    with gzip.open(zipped,'xb') as f:f.write(serialized)
    print(json.dumps(dict(rows=len(source['rows']),scanned_bytes=budget,retained=retained,
        output_bytes=len(serialized),gzip_bytes=zipped.stat().st_size)))


if __name__=='__main__':main()
