"""Cold conditional five-minute price screen, not actual executable returns."""
from collections import Counter,defaultdict
from decimal import Decimal as D
import hashlib
import json
import os
from pathlib import Path


def evaluate(plans,rate_rows,prices):
    """prices maps (symbol,open_ms) to ALL observed rows; never pick a duplicate."""
    rates={r['candidate']:r for r in rate_rows}
    if len(rates)!=len(rate_rows) or len({r['candidate'] for r in plans})!=len(plans):raise ValueError('duplicate_identity')
    result=[]
    def price(symbol,stamp):
        matches=prices.get((symbol,stamp),[])
        if len(matches)!=1:return None,'MISSING_PRICE' if not matches else 'DUPLICATE_PRICE'
        item=matches[0]
        if item['open_time']!=stamp or item['close_time']!=stamp+299999:return None,'INVALID_PRICE_CLOCK'
        if isinstance(item['open'],bool):return None,'INVALID_OPEN_PRICE'
        value=D(str(item['open']))
        if not value.is_finite() or value<=0:return None,'INVALID_OPEN_PRICE'
        return value,None
    for plan in plans:
        if (plan.get('eligible_for_execution')is not False or plan['side']not in ('long','short')
            or any(plan.get(k)!='NONE' for k in ('runtime_authority','execution_authority'))):raise ValueError('research_only')
        observation=rates[plan['candidate']]
        row=dict(candidate=plan['candidate'],symbol=plan['symbol'],side=plan['side'],entry_ms=plan['entry_ms'],
                 exit_ms=plan['exit_ms'],quality=observation['quality'],returns=None)
        if observation['symbol']!=plan['symbol'] or observation['side']!=plan['side']:raise ValueError('rate_forecast_identity')
        if observation['quality']!='ONE_OBSERVED_TARGET':result.append(row);continue
        if len(observation['observed_payments'])!=1:raise ValueError('one_rate_target')
        payment=observation['observed_payments'][0]
        if not plan['entry_ms']<payment['timestamp']<plan['exit_ms']:raise ValueError('payment_inside_prescribed_window')
        required=[plan['entry_ms'],plan['exit_ms'],payment['timestamp']//300000*300000]
        values=[];errors=[]
        for stamp in required:
            value,error=price(plan['symbol'],stamp);values.append(value)
            if error:errors.append(dict(open_time=stamp,reason=error))
        if errors:row.update(quality='PRICE_UNAVAILABLE',missing_or_invalid_prices=errors);result.append(row);continue
        entry,exit_value,payment_proxy=values;sign=D(1 if plan['side']=='long' else -1)
        rate=D(str(payment['funding_rate']))
        if not rate.is_finite():raise ValueError('finite_rate')
        price_return=sign*(exit_value-entry)/entry
        funding=-sign*rate*payment_proxy/entry
        return_values={}
        for cost in (5,10,20):
            fee=D(cost)/10000*(1+exit_value/entry)
            return_values[str(cost)]=dict(price=str(price_return),funding_proxy=str(funding),
                                          friction=str(fee),net_proxy=str(price_return+funding-fee))
        row.update(quality='CONDITIONAL_CACHE_MEASUREMENT',entry_open=str(entry),exit_open=str(exit_value),
                   payment_open_proxy=str(payment_proxy),actual_rate=str(rate),returns=return_values)
        result.append(row)
    complete=[r for r in result if r['returns']is not None]
    summary={}
    for cost in ('5','10','20'):
        values=[D(r['returns'][cost]['net_proxy']) for r in complete];ordered=sorted(values);n=len(values)
        by_symbol=defaultdict(lambda:D(0));by_day=defaultdict(lambda:D(0))
        for row in complete:
            net=D(row['returns'][cost]['net_proxy']);by_symbol[row['symbol']]+=net;by_day[str(row['entry_ms']//86400000)]+=net
        summary[cost]=dict(observed_candidates=n,conditional_mean=str(sum(values,D(0))/n) if n else None,
            conditional_median=str(ordered[n//2] if n%2 else (ordered[n//2-1]+ordered[n//2])/2) if n else None,
            positive=sum(v>0 for v in values),sum_of_trade_proxy_returns_not_account_return=str(sum(values,D(0))),
            sum_price=str(sum((D(r['returns'][cost]['price']) for r in complete),D(0))),
            sum_funding_proxy=str(sum((D(r['returns'][cost]['funding_proxy']) for r in complete),D(0))),
            sum_friction=str(sum((D(r['returns'][cost]['friction']) for r in complete),D(0))),
            symbol_contributions={k:str(v) for k,v in sorted(by_symbol.items())},entry_day_contributions={k:str(v) for k,v in sorted(by_day.items())})
    return dict(rows=result,selected_count=len(plans),quality_counts=dict(Counter(r['quality'] for r in result)),
                scenarios=summary,selection_changed=False,cache_provenance_not_officially_verified=True,
                settlement_mark_replaced_by_declared_open_proxy=True,actual_executable_pnl=False,
                stops_targets_liquidation_not_modeled=True,promotion_eligible=False,economic_validation=False,
                runtime_authority='NONE',execution_authority='NONE',exchange_requests=0,financial_writes=0,runtime_changes=0)


def main():
    import duckdb
    os.nice(15)
    root=Path('/srv/ai-server/trading');stage=Path('/tmp/lagged_funding_event_20261017');dest=stage/'price_screen_v1.json'
    if dest.exists():raise ValueError('immutable_output')
    ready_raw=(stage/'readiness_v1.json').read_bytes();rate_raw=(stage/'rate_persistence_v1.json').read_bytes()
    ready=json.loads(ready_raw);rates=json.loads(rate_raw)
    if rates['readiness_sha256']!=hashlib.sha256(ready_raw).hexdigest() or ready['provisional_selected_count']!=1406:
        raise ValueError('original_readiness_identity')
    paths=set();required=set();rate_map={r['candidate']:r for r in rates['rows']}
    from datetime import datetime,timezone
    for plan in ready['selected']:
        clocks=[plan['entry_ms'],plan['exit_ms']]
        rate=rate_map[plan['candidate']]
        if rate['quality']=='ONE_OBSERVED_TARGET':clocks.append(rate['observed_payments'][0]['timestamp']//300000*300000)
        for clock in clocks:
            required.add((plan['symbol'],clock));dt=datetime.fromtimestamp(clock/1000,timezone.utc)
            path=root/f'data_lake/parquet/binance_um/klines/symbol={plan["symbol"]}/timeframe=5m/year={dt.year}/month={dt.month:02d}/data.parquet'
            if path.is_file():paths.add(path)
    paths=sorted(paths)
    if len(paths)>2000 or sum(p.stat().st_size for p in paths)>512*1024**2:raise ValueError('declared_price_input_bound')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    manifest=[dict(path=str(p.relative_to(root)),bytes=p.stat().st_size,sha256=sha(p)) for p in paths]
    db=duckdb.connect(':memory:');db.execute("SET threads=1");db.execute("SET memory_limit='192MB'")
    try:
        db.execute('CREATE TABLE required(symbol VARCHAR,open_time BIGINT)')
        db.executemany('INSERT INTO required VALUES (?,?)',sorted(required))
        found=[]
        if paths:
            db.from_parquet([str(p) for p in paths],hive_partitioning=True,union_by_name=True).create_view('prices')
            found=db.execute('SELECT p.symbol,p.open_time,p.close_time,cast(p.open AS VARCHAR) FROM prices p JOIN required r ON p.symbol=r.symbol AND p.open_time=r.open_time ORDER BY p.symbol,p.open_time').fetchall()
    finally:db.close()
    prices=defaultdict(list)
    for symbol,stamp,close,value in found:prices[(symbol,stamp)].append(dict(open_time=stamp,close_time=close,open=value))
    result=evaluate(ready['selected'],rates['rows'],prices)
    for path,item in zip(paths,manifest):
        if sha(path)!=item['sha256']:raise ValueError('price_file_changed')
    if (stage/'readiness_v1.json').read_bytes()!=ready_raw or (stage/'rate_persistence_v1.json').read_bytes()!=rate_raw:
        raise ValueError('input_changed')
    result.update(readiness_sha256=hashlib.sha256(ready_raw).hexdigest(),rate_diagnostic_sha256=hashlib.sha256(rate_raw).hexdigest(),
                  input_files=len(paths),input_bytes=sum(r['bytes'] for r in manifest),price_file_manifest=manifest,
                  required_price_keys=len(required),observed_price_rows=len(found),
                  protocol_sha256=sha(stage/'docs/arch/strategy_acquisition_v1/LaggedFundingPriceScreenV1.md'),
                  implementation_sha256=sha(Path(__file__)))
    with dest.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','price_file_manifest','scenarios')}))
    print(json.dumps({cost:{k:v for k,v in summary.items() if not k.endswith('contributions')} for cost,summary in result['scenarios'].items()}))


if __name__=='__main__':main()
