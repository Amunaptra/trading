"""Streaming full-minute grid and pinned5m OHLC/count alignment audit."""
import argparse
from collections import Counter
import csv
from decimal import Decimal as D
import hashlib
import itertools
import json
from pathlib import Path
import zipfile
from tools.download_successor_minute_archives import SYMBOLS,MONTHS,sha
from tools.analyze_successor_historical_price_layer import month_bounds
from tools.analyze_successor_historical_aggressor_flow import parse


def rows(path):
    with zipfile.ZipFile(path) as z:
        members=[m for m in z.infolist() if not m.is_dir()]
        if len(members)!=1 or members[0].file_size>128*1024**2:raise ValueError('zip_member_bound')
        with z.open(members[0]) as f:
            def lines():
                for line in f:
                    if len(line)>4096:raise ValueError('csv_line_bound')
                    yield line.decode('utf-8')
            for raw in csv.DictReader(lines()):yield parse(raw)


def compare_block(minute,five,at):
    if len(minute)!=5:raise ValueError('minute_group_missing')
    if any(b['open_time']!=at+i*60000 or b['close_time']!=at+(i+1)*60000-1 for i,b in enumerate(minute)):
        raise ValueError('minute_grid')
    if five['open_time']!=at or five['close_time']!=at+299999:raise ValueError('five_grid')
    expected=(minute[0]['open'],max(b['high'] for b in minute),min(b['low'] for b in minute),minute[-1]['close'])
    actual=tuple(five[k] for k in ('open','high','low','close'))
    if expected!=actual:raise ValueError('ohlc_aggregate_mismatch:'+str(at)+':'+repr((expected,actual)))
    count=sum(b['count'] for b in minute)
    if count!=five['count']:raise ValueError('trade_count_mismatch:'+str(at)+':'+repr((count,five['count'])))
    return {k:sum((b[k] for b in minute),D(0))-five[k] for k in
        ('volume','quote_volume','taker_buy_volume','taker_buy_quote_volume')}


def verify_month(one,five,month):
    start,end=month_bounds(month);minute=iter(rows(one));count=0;diffs=Counter();maxdiff={};conflicts=[];conflict_count=0;changed_fields=Counter()
    for b in rows(five):
        group=list(itertools.islice(minute,5))
        at=start+count*300000
        try:deltas=compare_block(group,b,at)
        except ValueError as exc:
            if not str(exc).startswith(('ohlc_aggregate_mismatch:','trade_count_mismatch:')):raise
            expected=dict(open=group[0]['open'],high=max(x['high'] for x in group),
                low=min(x['low'] for x in group),close=group[-1]['close'],count=sum(x['count'] for x in group))
            changes={k:dict(from_minute=str(v),five=str(b[k])) for k,v in expected.items() if v!=b[k]}
            changed_fields.update(changes.keys());conflict_count+=1
            if len(conflicts)<200:conflicts.append(dict(open_time=at,changes=changes))
            deltas={k:sum((x[k] for x in group),D(0))-b[k] for k in
                ('volume','quote_volume','taker_buy_volume','taker_buy_quote_volume')}
        for k,v in deltas.items():
            if v:diffs[k]+=1;maxdiff[k]=max(maxdiff.get(k,D(0)),abs(v))
        count+=1
        if count>(end-start)//300000:raise ValueError('monthly_extra_rows')
    if count!=(end-start)//300000 or next(minute,None) is not None:raise ValueError('monthly_incomplete_or_extra')
    return dict(minute_rows=count*5,five_rows=count,all_price_and_trade_counts_exact=conflict_count==0,
        conflict_groups=conflict_count,changed_fields=dict(changed_fields),conflict_details=conflicts,
        conflict_details_capped=conflict_count>len(conflicts),
        amount_difference_groups=dict(diffs),max_absolute_amount_difference={k:str(v) for k,v in maxdiff.items()},
        amount_differences_not_assumed_zero=True)


def main():
    p=argparse.ArgumentParser()
    for k in ('root','download','five-proof','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();raw=a.download.read_bytes();download=json.loads(raw)
    if download['state']!='COMPLETE' or len(download['files'])!=120:raise ValueError('complete_120_download_required')
    flow_raw=a.five_proof.read_bytes()
    if hashlib.sha256(flow_raw).hexdigest()!='3e269fc086d381b531876ec231ad27379630f88dec2110704de112dc8e5c1eba':raise ValueError('five_proof_pin')
    flow=json.loads(flow_raw);old={Path(r['path']).name:r for p in flow['proofs'] for r in p['archives']}
    verified=[]
    for symbol in SYMBOLS:
        for month in MONTHS:
            n=f'{symbol}-1m-{month}.zip';item=download['files'][n]
            one=a.root/'data_lake/raw/binance_um/monthly/klines'/symbol/'1m'/n
            f=f'{symbol}-5m-{month}.zip';five=one.parent.parent/'5m'/f
            if sha(one)!=item['sha256'] or sha(five)!=old[f]['sha256']:raise ValueError('archive_pin')
            try:result=verify_month(one,five,month)
            except (ValueError,KeyError) as exc:raise ValueError(symbol+':'+month+':'+str(exc)) from exc
            if sha(one)!=item['sha256'] or sha(five)!=old[f]['sha256']:raise ValueError('archive_changed_during_read')
            verified.append(dict(symbol=symbol,month=month,one_sha256=item['sha256'],five_sha256=old[f]['sha256'],**result))
        print(json.dumps(dict(completed_symbol=symbol,verified_months=len(verified))),flush=True)
    result=dict(files=verified,month_count=len(verified),minute_rows=sum(r['minute_rows'] for r in verified),
        all_price_and_trade_counts_exact=all(r['all_price_and_trade_counts_exact'] for r in verified),
        total_conflict_groups=sum(r['conflict_groups'] for r in verified),
        download_manifest_sha256=hashlib.sha256(raw).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        exchange_api_requests=0,runtime_authority='NONE',economic_validation=False,
        historical_availability='AT_CLOSE_ASSUMPTION_NOT_TIMELY_RECEIPT_PROOF')
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='files'}))


if __name__=='__main__':main()
