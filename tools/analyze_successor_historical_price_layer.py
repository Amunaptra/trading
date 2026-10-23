"""Longitudinal unchanged native price geometry, never an execution backtest."""
import argparse
from collections import Counter,defaultdict
import csv
from datetime import datetime,timezone
import hashlib
import json
import math
from pathlib import Path
import zipfile
from research_lab.cpc_successor_v1.entry_window_v2 import build_entry_window
from research_lab.cpc_successor_v1.barrier_inventory_v2 import build_inventory

FIVE=300_000
HOUR=3_600_000
SYMBOLS=('ADAUSDT','XRPUSDT','AVAXUSDT','BNBUSDT','LINKUSDT','DOGEUSDT','BTCUSDT','SUIUSDT','SOLUSDT','ETHUSDT')
MONTHS=tuple(f'2025-{m:02}' for m in range(2,13))+('2026-01',)
EXPECTED={
 'research_lab/cpc_successor_v1/entry_window_v2.py':'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224',
 'research_lab/cpc_successor_v1/barrier_inventory_v2.py':'3ccfce973f68629b93742abe9265ef539e4282706d70f850e32d090925a5a9a6',
 'research_lab/config/cpc_successor_entry_window_v2.json':'5567657975b32079730088fe1fa197fbf97dc74dbddfcf65c546d59c75a8362c'}


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def month_bounds(month):
    y,m=map(int,month.split('-'))
    start=datetime(y,m,1,tzinfo=timezone.utc)
    end=datetime(y+1,1,1,tzinfo=timezone.utc) if m==12 else datetime(y,m+1,1,tzinfo=timezone.utc)
    return int(start.timestamp()*1000),int(end.timestamp()*1000)


def archives(root,symbol,timeframe):
    step=FIVE if timeframe=='5m' else HOUR;bars=[];proof=[]
    for month in MONTHS:
        path=root/'data_lake/raw/binance_um/monthly/klines'/symbol/timeframe/f'{symbol}-{timeframe}-{month}.zip'
        if not path.is_file() or path.stat().st_size>64*1024**2:raise ValueError('archive_missing_or_bound:'+str(path))
        digest=sha(path);start,end=month_bounds(month)
        with zipfile.ZipFile(path) as z:
            members=[m for m in z.infolist() if not m.is_dir()]
            if len(members)!=1 or members[0].file_size>128*1024**2:raise ValueError('zip_member_bound')
            with z.open(members[0]) as handle:
                reader=csv.DictReader(line.decode('utf-8') for line in handle)
                required={'open_time','close_time','open','high','low','close','volume','quote_volume'}
                if not required.issubset(reader.fieldnames or []):raise ValueError('archive_columns')
                chunk=[]
                for row in reader:
                    if len(chunk)>100000:raise ValueError('monthly_row_bound')
                    b={k:int(row[k]) for k in ('open_time','close_time')}
                    b.update({k:float(row[k]) for k in ('open','high','low','close','volume','quote_volume')})
                    if (b['open_time']!=start+len(chunk)*step or b['close_time']!=b['open_time']+step-1 or
                        not all(math.isfinite(b[k]) for k in ('open','high','low','close','volume','quote_volume')) or
                        min(b[k] for k in ('open','high','low','close'))<=0 or b['volume']<0 or b['quote_volume']<0 or
                        b['low']>min(b['open'],b['close']) or b['high']<max(b['open'],b['close'])):
                        raise ValueError('archive_clock_price_or_volume_invalid')
                    chunk.append(b)
        if len(chunk)!=(end-start)//step:raise ValueError('monthly_missing_bars')
        if sha(path)!=digest:raise ValueError('archive_changed_during_read')
        bars.extend(chunk);proof.append(dict(path=str(path),sha256=digest,rows=len(chunk)))
    return bars,proof


def pivots(hourly,side):
    field='high' if side=='long' else 'low';select=max if side=='long' else min
    return [(i,dict(price=hourly[i][field],confirmed_at_ms=hourly[i+2]['close_time']))
        for i in range(2,len(hourly)-2) if hourly[i][field]==select(b[field] for b in hourly[i-2:i+3])]


def projection(pivot_rows,j):
    # Exactly the indices retained by native inventory's rows[-720:]/two neighbors.
    return [p for i,p in pivot_rows if j-717<=i<=j-2]


def verify_projection(hourly,pivot_rows,side):
    samples=sorted({1599,len(hourly)//2,len(hourly)-1})
    for j in samples:
        inventory=build_inventory(hourly[max(0,j-1599):j+1],hourly[j]['close_time'],side)
        expected=[(r['price'],r['confirmed_at_ms']) for r in inventory]
        actual=[(r['price'],r['confirmed_at_ms']) for r in projection(pivot_rows,j)]
        if actual!=expected:raise ValueError('native_inventory_price_projection_mismatch')
    return len(samples)


def path_states(bars,index,window):
    entry=window['signal_reference'];stop=window['stop_price'];target=window['target_price']
    sign=1 if window['side']=='long' else -1
    states={};state='NO_TOUCH';clock=bars[index]['close_time']
    horizons={3:15,12:60,24:120,288:1440}
    for step in range(1,289):
        if state=='NO_TOUCH':
            if index+step>=len(bars) or bars[index+step]['close_time']!=clock+step*FIVE:
                state='RIGHT_CENSORED'
            else:
                b=bars[index+step]
                sl=b['low']<=stop if sign>0 else b['high']>=stop
                tp=b['high']>=target if sign>0 else b['low']<=target
                if sl or tp:state='SAME_BAR_BOTH_AMBIGUOUS' if sl and tp else 'STOP_FIRST' if sl else 'TARGET_FIRST'
        if step in horizons:states[str(horizons[step])]=state
    return states


def analyze_symbol(root,symbol,policy):
    five,proof5=archives(root,symbol,'5m');hourly,proof1=archives(root,symbol,'1h')
    if len(five)!=12*len(hourly):raise ValueError('hour_five_count_mismatch')
    for j,hour in enumerate(hourly):
        chunk=five[j*12:j*12+12]
        if (chunk[0]['open_time']!=hour['open_time'] or chunk[-1]['close_time']!=hour['close_time'] or
            (chunk[0]['open'],max(b['high'] for b in chunk),min(b['low'] for b in chunk),chunk[-1]['close'])!=
            (hour['open'],hour['high'],hour['low'],hour['close'])):
            raise ValueError('hour_five_ohlc_mismatch')
    by_clock={b['close_time']:i for i,b in enumerate(five)}
    if len(by_clock)!=len(five):raise ValueError('duplicate_five_clock')
    quote_sums=[0.0]
    for b in hourly:quote_sums.append(quote_sums[-1]+b['quote_volume'])
    pp={side:pivots(hourly,side) for side in ('long','short')}
    parity=sum(verify_projection(hourly,pp[s],s) for s in pp)
    statuses=defaultdict(Counter);groups=defaultdict(Counter);rows=[]
    for j in range(1599,len(hourly)):
        decision=hourly[j]['close_time'];base_end=by_clock.get(decision)
        if base_end is None:raise ValueError('hour_five_alignment_missing')
        for side in ('long','short'):
            structure=dict(schema_version='CPCSuccessorCausalStructureV1',status='EVIDENCE_PARTIAL',
                closed_bar_only=True,symbol=symbol,side=side,decision_time=decision,source_1h_close=decision,
                runtime_authority='NONE',execution_authority='NONE',regime=dict(state='NOT_RECONSTRUCTED_NOT_USED_BY_PRICE_LAYER'),
                liquidity_context=dict(quote_volume_24h=quote_sums[j+1]-quote_sums[j-23]))
            barriers=projection(pp[side],j)
            for later in range(1,13):
                index=base_end+later
                if index>=len(five):break
                at=five[index]['close_time'];month=datetime.fromtimestamp(at/1000,timezone.utc).strftime('%Y-%m')
                visible=five[base_end-11:index+1]
                window=build_entry_window(structure=structure,closed_5m_bars=visible,barriers=barriers,policy=policy,as_of_ms=at)
                statuses[(month,side)][window['status']+':'+','.join(window['reason_codes'])]+=1
                if window['status']!='ENTRY_WINDOW_OBSERVED':continue
                paths=path_states(five,index,window);route=window['route']
                for minutes,state in paths.items():groups[(month,side,route,minutes)][state]+=1
                rows.append(dict(symbol=symbol,side=side,decision_time=decision,signal_close_time=at,
                    route=route,reference=window['signal_reference'],stop=window['stop_price'],target=window['target_price'],
                    frozen_level=window['frozen_breakout_level'],paths=paths))
        if j%1000==0:print(json.dumps(dict(progress_symbol=symbol,hour_index=j,total_hours=len(hourly))),flush=True)
    return dict(symbol=symbol,archive_proof=proof5+proof1,native_inventory_projection_parity_samples=parity,
        warmup_closed_hours=1600,first_measured_decision=hourly[1599]['close_time'],
        input_five_bars=len(five),input_hourly_bars=len(hourly),rows=rows,
        statuses=[dict(month=k[0],side=k[1],counts=dict(v)) for k,v in sorted(statuses.items())],
        groups=[dict(month=k[0],side=k[1],route=k[2],minutes=int(k[3]),counts=dict(v)) for k,v in sorted(groups.items())],
        context_role='MINIMAL_PRICE_LAYER_METADATA_NOT_AUTHENTICATED_NATIVE_STRUCTURE_OR_RECEIPTS',
        barrier_role='NATIVE_PRICE_CONFIRMATION_PROJECTION_NOT_FULL_LIFECYCLE_PROVENANCE',
        portfolio_simulated=False,book_cost_fills_reconstructed=False,economic_validation=False,
        financial_writes=0,exchange_requests=0)


def main():
    p=argparse.ArgumentParser()
    for key in ('root','contract','output'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    hashes={name:sha(a.root/name) for name in EXPECTED}
    if hashes!=EXPECTED:raise ValueError('native_source_or_policy_drift')
    if a.output.exists():raise ValueError('new_output_directory_required')
    a.output.mkdir()
    policy=json.loads((a.root/'research_lab/config/cpc_successor_entry_window_v2.json').read_bytes())
    results=[];errors=[]
    for symbol in SYMBOLS:
        try:
            r=analyze_symbol(a.root,symbol,policy);path=a.output/(symbol+'.json')
            path.write_text(json.dumps(r,separators=(',',':')),encoding='utf-8')
            results.append(dict(symbol=symbol,path=str(path),sha256=sha(path),structural_candidates=len(r['rows']),groups=r['groups'],statuses=r['statuses']))
            print(json.dumps(dict(symbol=symbol,completed=True,candidates=len(r['rows']),sha256=sha(path))),flush=True)
        except (ValueError,KeyError,TypeError,OSError) as exc:
            errors.append(dict(symbol=symbol,error=str(exc)));print(json.dumps(errors[-1]),flush=True)
    if {name:sha(a.root/name) for name in EXPECTED}!=hashes:raise ValueError('native_source_changed_during_run')
    manifest=dict(results=results,errors=errors,source_hashes=hashes,contract_sha256=sha(a.contract),
        implementation_sha256=sha(Path(__file__)),all_declared_symbols_completed=len(results)==len(SYMBOLS),
        economic_validation=False,native_full_strategy_backtest=False,exchange_requests=0,financial_writes=0)
    (a.output/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(json.dumps(dict(completed_symbols=len(results),errors=errors,manifest=str(a.output/'manifest.json'))),flush=True)
    if errors:raise SystemExit(1)


if __name__=='__main__':main()
