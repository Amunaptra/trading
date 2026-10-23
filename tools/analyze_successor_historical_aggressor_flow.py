"""Declared archive flow join to unchanged native candidates; not a strategy."""
import argparse,csv,hashlib,json,zipfile
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
from pathlib import Path
from statistics import median
from tools.analyze_successor_historical_price_layer import SYMBOLS,MONTHS,month_bounds,sha

FIELDS=('signal_base_balance','signal_quote_balance','previous12_base_balance','previous12_quote_balance')


def parse(row):
    b={k:int(row[k]) for k in ('open_time','close_time')}
    for k in ('open','high','low','close','volume','quote_volume','taker_buy_volume','taker_buy_quote_volume'):
        v=D(row[k])
        if not v.is_finite() or v<0 or (k in ('open','high','low','close') and v==0):raise ValueError('archive_numeric_invalid')
        b[k]=v
    count=D(row['count'])
    if not count.is_finite() or count<0 or count!=count.to_integral_value():raise ValueError('trade_count_invalid')
    b['count']=int(count)
    if not b['low']<=min(b['open'],b['close'])<=max(b['open'],b['close'])<=b['high']:raise ValueError('ohlc_invalid')
    if b['taker_buy_volume']>b['volume'] or b['taker_buy_quote_volume']>b['quote_volume']:raise ValueError('buy_exceeds_total')
    if (b['volume']==0)!=(b['quote_volume']==0) or (b['volume']==0 and b['count']!=0):raise ValueError('zero_volume_inconsistent')
    return b


def features(candidate,bars,index):
    if candidate['side'] not in ('long','short'):raise ValueError('side_invalid')
    sign=D(1 if candidate['side']=='long' else -1)
    if index<12 or bars[index]['close_time']!=candidate['signal_close_time']:raise ValueError('causal_window_missing')
    used=bars[index-12:index+1]
    if any(b['close_time']-a['close_time']!=300000 for a,b in zip(used,used[1:])):raise ValueError('causal_window_gap')
    if float(used[-1]['close'])!=candidate['reference']:raise ValueError('native_reference_conflict')
    result={}
    for prefix,window in (('signal',[used[-1]]),('previous12',used[:-1])):
        for unit,total_key,buy_key in (('base','volume','taker_buy_volume'),('quote','quote_volume','taker_buy_quote_volume')):
            total=sum((r[total_key] for r in window),D(0));buy=sum((r[buy_key] for r in window),D(0))
            result[prefix+'_'+unit+'_balance']=str(sign*(2*buy-total)/total) if total else None
    return result


def archive(root,symbol,proof):
    expected={Path(p['path']).name:p for p in proof if '/5m/' in p['path']}
    if len(expected)!=12:raise ValueError('archive_proof_count')
    bars=[];checks=[]
    for month in MONTHS:
        p=root/'data_lake/raw/binance_um/monthly/klines'/symbol/'5m'/f'{symbol}-5m-{month}.zip'
        e=expected[p.name]
        if p.stat().st_size>64*1024**2 or sha(p)!=e['sha256']:raise ValueError('archive_hash_or_size')
        start,end=month_bounds(month);n=0
        with zipfile.ZipFile(p) as z:
            members=[x for x in z.infolist() if not x.is_dir()]
            if len(members)!=1 or members[0].file_size>128*1024**2:raise ValueError('zip_member_bound')
            with z.open(members[0]) as f:
                for row in csv.DictReader(line.decode('utf-8') for line in f):
                    b=parse(row)
                    if b['open_time']!=start+n*300000 or b['close_time']!=b['open_time']+299999:raise ValueError('archive_grid')
                    bars.append(b);n+=1
                    if n>100000:raise ValueError('monthly_row_bound')
        if n!=(end-start)//300000 or n!=e['rows'] or sha(p)!=e['sha256']:raise ValueError('archive_count_or_post_hash')
        checks.append(dict(path=str(p),sha256=e['sha256'],rows=n))
    return bars,checks


def summarize(rows):
    counts=defaultdict(Counter);values=defaultdict(list)
    for row in rows:
        for population in (('all_observations','first_eligible_per_hour_side') if row['first_eligible_per_hour_side'] else ('all_observations',)):
            for field in FIELDS:
                raw=row['features'][field];value=D(raw) if raw is not None else None
                cell='UNDEFINED_ZERO_VOLUME' if value is None else 'POSITIVE' if value>0 else 'NEGATIVE' if value<0 else 'ZERO'
                for minutes in ('120','1440'):
                    state=row['paths'][minutes]
                    for scope,label in (('overall','ALL'),('month',row['month']),('symbol',row['symbol'])):
                        counts[(population,scope,label,row['side'],row['route'],field,cell,int(minutes))][state]+=1
                    if value is not None:values[(population,row['side'],row['route'],field,int(minutes),state)].append(value)
    return dict(groups=[dict(population=k[0],scope=k[1],label=k[2],side=k[3],route=k[4],feature=k[5],flow_sign=k[6],minutes=k[7],counts=dict(v)) for k,v in sorted(counts.items())],
        distributions=[dict(population=k[0],side=k[1],route=k[2],feature=k[3],minutes=k[4],path_state=k[5],n=len(v),median=str(median(v)),minimum=str(min(v)),maximum=str(max(v))) for k,v in sorted(values.items())])


def main():
    p=argparse.ArgumentParser()
    for k in ('root','native','native-summary','contract','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    summary_raw=a.native_summary.read_bytes();summary=json.loads(summary_raw)
    manifest_raw=(a.native/'manifest.json').read_bytes();manifest=json.loads(manifest_raw)
    if hashlib.sha256(manifest_raw).hexdigest()!=summary['manifest_sha256'] or manifest!=summary['source_manifest']:
        raise ValueError('published_manifest_conflict')
    if manifest['errors'] or not manifest['all_declared_symbols_completed'] or {r['symbol'] for r in manifest['results']}!=set(SYMBOLS):
        raise ValueError('native_population_incomplete')
    rows=[];proofs=[]
    for item in manifest['results']:
        path=a.native/(item['symbol']+'.json')
        if path.stat().st_size>64*1024**2 or sha(path)!=item['sha256']:raise ValueError('native_file_hash_or_bound')
        native=json.loads(path.read_bytes())
        if native['symbol']!=item['symbol'] or len(native['rows'])!=item['structural_candidates']:raise ValueError('native_count')
        bars,proof=archive(a.root,item['symbol'],native['archive_proof']);clocks={b['close_time']:i for i,b in enumerate(bars)};seen=set()
        for candidate in sorted(native['rows'],key=lambda r:r['signal_close_time']):
            if candidate['symbol']!=item['symbol'] or candidate['decision_time']>=candidate['signal_close_time']:raise ValueError('candidate_identity_or_clock')
            identity=(candidate['symbol'],candidate['side'],candidate['decision_time']);first=identity not in seen;seen.add(identity)
            rows.append(dict(candidate,first_eligible_per_hour_side=first,
                month=datetime.fromtimestamp(candidate['signal_close_time']/1000,timezone.utc).strftime('%Y-%m'),
                features=features(candidate,bars,clocks[candidate['signal_close_time']])))
        if sha(path)!=item['sha256']:raise ValueError('native_file_changed')
        proofs.append(dict(symbol=item['symbol'],native_sha256=item['sha256'],archives=proof))
        print(json.dumps(dict(symbol=item['symbol'],completed=True,raw_candidates=len(native['rows']))),flush=True)
    if len(rows)!=summary['raw_observations'] or sum(r['first_eligible_per_hour_side'] for r in rows)!=summary['first_eligible_hour_side_observations']:
        raise ValueError('population_parity_failed')
    result=dict(rows=rows,**summarize(rows),proofs=proofs,raw_observations=len(rows),first_observations=sum(r['first_eligible_per_hour_side'] for r in rows),
        native_summary_sha256=hashlib.sha256(summary_raw).hexdigest(),native_manifest_sha256=hashlib.sha256(manifest_raw).hexdigest(),
        contract_sha256=sha(a.contract),implementation_sha256=sha(Path(__file__)),threshold_search=False,
        exchange_requests=0,financial_writes=0,economic_validation=False,authenticated_receipt_clocks=False,
        visibility_assumption='HISTORICAL_CLOSED_BAR_AVAILABLE_AT_CLOSE_PLUS_1MS_NOT_RECEIPT_PROOF')
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(raw=len(rows),first=result['first_observations'],sha256=sha(a.output))),flush=True)


if __name__=='__main__':main()
