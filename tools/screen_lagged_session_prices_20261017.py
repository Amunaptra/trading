"""Cold two-policy 12h screen with explicit unknowns/funding-boundary ranges."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import os
import sys

HOUR=3600000;DAY=24*HOUR
LOWER=1772323200000;UPPER=1777593600000


def evaluate(hourly,funding,*,lower=LOWER,upper=UPPER):
    if type(lower)is not int or type(upper)is not int or lower%DAY or upper%DAY or lower>=upper:
        raise ValueError('whole_utc_day_window')
    window_lower,window_upper=lower,upper
    from research_lab.alpha_program_v1.lagged_session_proposal_v1 import propose,RULES
    by=defaultdict(list)
    for row in hourly:by[(row['symbol'],row['open_time'])].append(row)
    funds=defaultdict(list)
    for row in funding:funds[row['symbol']].append(row)
    for symbol,records in funds.items():
        if len({r['timestamp'] for r in records})!=len(records):raise ValueError('duplicate_funding_key')
        records.sort(key=lambda r:r['timestamp'])
    def get(symbol,time):
        rows=by.get((symbol,time),[])
        if len(rows)!=1:raise ValueError('MISSING_HOURLY_KEY' if not rows else 'DUPLICATE_HOURLY_KEY')
        row=rows[0]
        if row['close_time']!=time+HOUR-1:raise ValueError('INVALID_HOURLY_CLOCK')
        for key in ('open','high','low','close'):
            value=D(str(row[key]))
            if not value.is_finite() or value<=0:raise ValueError('INVALID_HOURLY_OHLC')
        if D(str(row['low']))>min(D(str(row['open'])),D(str(row['close']))) or D(str(row['high']))<max(D(str(row['open'])),D(str(row['close']))):
            raise ValueError('INVALID_HOURLY_OHLC')
        return row
    rows=[]
    for symbol,(day_hour,day_rule,night_rule) in sorted(RULES.items()):
        for day in range(window_lower,window_upper,DAY):
            for hour in sorted((day_hour,(day_hour+12)%24)):
                start=day+hour*HOUR;end=start+12*HOUR
                result=dict(symbol=symbol,entry_ms=start,exit_ms=end,session='day' if hour==day_hour else 'night',scenarios=None)
                if end>window_upper:result['quality']='OUTSIDE_DEVELOPMENT_WINDOW';rows.append(result);continue
                try:
                    history=[]
                    rule=day_rule if hour==day_hour else night_rule
                    if rule=='reversal':
                        for stamp in range(start-25*HOUR,start-12*HOUR,HOUR):
                            bar=dict(get(symbol,stamp));bar['closed']=True;history.append(bar)
                    plan=propose(symbol=symbol,entry_ms=start,as_of_ms=start,closed_hourly_bars=history)
                    if plan['status']=='UNAVAILABLE':raise ValueError('SOURCE_'+plan['reason'])
                    result.update(proposal_id=plan['proposal_id'],side=plan['side'],known_same_session_return=plan['known_same_session_return'])
                    if plan['side']=='flat':
                        result.update(quality='FLAT_OBSERVED',scenarios={str(c):dict(price='0',funding_lower='0',funding_upper='0',friction='0',net_lower='0',net_upper='0') for c in (5,10,20)})
                        rows.append(result);continue
                    held=[get(symbol,stamp) for stamp in range(start,end,HOUR)]
                    exit_bar=get(symbol,end);entry=D(str(held[0]['open']));exit_price=D(str(exit_bar['open']))
                    sign=D(1 if plan['side']=='long' else -1)
                    records=funds.get(symbol,[])
                    if not any(r['timestamp']<start for r in records) or not any(r['timestamp']>end for r in records):
                        raise ValueError('FUNDING_WINDOW_NOT_BRACKETED')
                    payments=[r for r in records if start<=r['timestamp']<=end]
                    if not payments:raise ValueError('NO_OBSERVED_FUNDING_UNKNOWN')
                    lower=upper=D(0);evidence=[]
                    for payment in payments:
                        rate=D(str(payment['funding_rate']))
                        if not rate.is_finite():raise ValueError('NONFINITE_FUNDING_RATE')
                        proxy=D(str(get(symbol,payment['timestamp']//HOUR*HOUR)['open']))
                        cash=-sign*rate*proxy/entry;boundary=payment['timestamp'] in (start,end)
                        lower+=min(D(0),cash) if boundary else cash;upper+=max(D(0),cash) if boundary else cash
                        evidence.append(dict(timestamp=payment['timestamp'],rate=str(rate),price_proxy=str(proxy),ownership_boundary_unknown=boundary,normalized_cash=str(cash)))
                    price=sign*(exit_price-entry)/entry
                    scenarios={}
                    for cost in (5,10,20):
                        friction=D(cost)/10000*(1+exit_price/entry)
                        scenarios[str(cost)]=dict(price=str(price),funding_lower=str(lower),funding_upper=str(upper),friction=str(friction),
                                                  net_lower=str(price+lower-friction),net_upper=str(price+upper-friction))
                    result.update(quality='CONDITIONAL_CACHE_MEASUREMENT',entry_open=str(entry),exit_open=str(exit_price),
                                  payments=evidence,held_bar_count=len(held),scenarios=scenarios)
                except (ValueError,ArithmeticError,TypeError,KeyError) as error:
                    result.update(quality='UNKNOWN',reason=str(error))
                rows.append(result)
    summary={}
    for symbol in RULES:
        asset=[r for r in rows if r['symbol']==symbol];observed=[r for r in asset if r['scenarios']is not None]
        scenarios={}
        for cost in ('5','10','20'):
            n=len(observed);lower=sum((D(r['scenarios'][cost]['net_lower']) for r in observed),D(0));upper=sum((D(r['scenarios'][cost]['net_upper']) for r in observed),D(0))
            scenarios[cost]=dict(observed_intervals=n,conditional_mean_lower=str(lower/n) if n else None,conditional_mean_upper=str(upper/n) if n else None,
                sum_price=str(sum((D(r['scenarios'][cost]['price']) for r in observed),D(0))),
                sum_funding_lower=str(sum((D(r['scenarios'][cost]['funding_lower']) for r in observed),D(0))),
                sum_funding_upper=str(sum((D(r['scenarios'][cost]['funding_upper']) for r in observed),D(0))),
                sum_friction=str(sum((D(r['scenarios'][cost]['friction']) for r in observed),D(0))),
                sum_net_lower_not_account_return=str(lower),sum_net_upper_not_account_return=str(upper),
                definitely_positive=sum(D(r['scenarios'][cost]['net_lower'])>0 for r in observed),
                possibly_positive=sum(D(r['scenarios'][cost]['net_upper'])>0 for r in observed))
        summary[symbol]=dict(scheduled_intervals=len(asset),quality_counts=dict(Counter(r['quality'] for r in asset)),scenarios=scenarios)
    return dict(rows=rows,assets=summary,source_search_grid_run=False,economic_validation=False,promotion_eligible=False,
                conditional_old_cache_not_exact_paper_replay=True,stop_tp_liquidation_not_modeled=True,
                runtime_authority='NONE',execution_authority='NONE',financial_writes=0,exchange_requests=0,runtime_changes=0)


def main():
    import duckdb
    os.nice(15)
    root=Path('/srv/ai-server/trading');stage=Path('/tmp/lagged_session_source_20261017');output=stage/'price_screen_v1.json'
    if output.exists():raise ValueError('immutable_output')
    sys.path.insert(0,str(root))
    import research_lab.alpha_program_v1 as alpha
    alpha.__path__=[str(stage/'research_lab/alpha_program_v1'),*alpha.__path__]
    files={'hourly':[],'funding':[]}
    for symbol in ('BTCUSDT','ETHUSDT'):
        for month in ('02','03','04'):
            path=root/f'data_lake/parquet/binance_um/klines/symbol={symbol}/timeframe=1h/year=2026/month={month}/data.parquet'
            if path.is_file():files['hourly'].append(path)
        for month in ('02','03','04','05'):
            path=root/f'data_lake/parquet/binance_um/funding/symbol={symbol}/year=2026/month={month}/data.parquet'
            if path.is_file():files['funding'].append(path)
    all_paths=files['hourly']+files['funding']
    if len(all_paths)>24 or sum(p.stat().st_size for p in all_paths)>16*1024**2:raise ValueError('input_budget')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    manifest=[dict(path=str(p.relative_to(root)),bytes=p.stat().st_size,sha256=sha(p)) for p in all_paths]
    db=duckdb.connect(':memory:');db.execute("SET threads=1");db.execute("SET memory_limit='192MB'")
    try:
        hourly=[];funding=[]
        if files['hourly']:
            db.from_parquet([str(p) for p in files['hourly']],hive_partitioning=True,union_by_name=True).create_view('hourly')
            raw=db.execute('SELECT symbol,open_time,close_time,cast(open AS VARCHAR),cast(high AS VARCHAR),cast(low AS VARCHAR),cast(close AS VARCHAR) FROM hourly ORDER BY symbol,open_time').fetchall()
            hourly=[dict(zip(('symbol','open_time','close_time','open','high','low','close'),r)) for r in raw]
        if files['funding']:
            db.from_parquet([str(p) for p in files['funding']],hive_partitioning=True,union_by_name=True).create_view('funding')
            funding=[dict(symbol=s,timestamp=t,funding_rate=r) for s,t,r in db.execute('SELECT symbol,timestamp,cast(funding_rate AS VARCHAR) FROM funding ORDER BY symbol,timestamp').fetchall()]
    finally:db.close()
    result=evaluate(hourly,funding)
    for path,item in zip(all_paths,manifest):
        if sha(path)!=item['sha256']:raise ValueError('source_file_changed')
    result.update(file_manifest=manifest,hourly_rows=len(hourly),funding_rows=len(funding),input_bytes=sum(r['bytes'] for r in manifest),
                  implementation_sha256=sha(Path(__file__)),protocol_sha256=sha(stage/'docs/arch/strategy_acquisition_v1/LaggedSessionPriceScreenV1.md'),
                  source_sha256=sha(stage/'research_lab/alpha_program_v1/lagged_session_proposal_v1.py'),
                  original_market_provenance_verified=False,original_receipt_timing_verified=False)
    with output.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','file_manifest')}))


if __name__=='__main__':main()
