"""Funding-only forecast assessment, never source cash or trading performance."""
from bisect import bisect_left,bisect_right
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import sys


def assess(selected,records):
    if len({r['candidate'] for r in selected})!=len(selected):raise ValueError('duplicate_selected_identity')
    groups={}
    for r in records:
        group=groups.setdefault(r['symbol'],{})
        if r['timestamp'] in group:raise ValueError('duplicate_payment')
        rate=D(str(r['funding_rate']))
        if not rate.is_finite():raise ValueError('finite_rate')
        group[r['timestamp']]=str(rate)
    clocks={symbol:sorted(group) for symbol,group in groups.items()}
    rows=[]
    for plan in selected:
        if (plan.get('eligible_for_execution')is not False or plan['side']not in ('long','short')
            or any(plan.get(k)!='NONE' for k in ('runtime_authority','execution_authority'))):raise ValueError('research_only_forecast')
        times=clocks.get(plan['symbol'],[]);group=groups.get(plan['symbol'],{})
        matches=[dict(timestamp=t,funding_rate=group[t]) for t in times[bisect_left(times,plan['entry_ms']):bisect_right(times,plan['exit_ms'])]]
        boundary=any(m['timestamp'] in (plan['entry_ms'],plan['exit_ms']) for m in matches)
        quality='BOUNDARY_TIMING_UNKNOWN' if boundary else 'NO_OBSERVED_PAYMENT_UNKNOWN' if not matches else 'MULTIPLE_OBSERVED_PAYMENTS' if len(matches)>1 else 'ONE_OBSERVED_TARGET'
        signed=None
        if quality=='ONE_OBSERVED_TARGET':signed=D(matches[0]['funding_rate'])*(1 if plan['side']=='short' else -1)*10000
        rows.append(dict(candidate=plan['candidate'],symbol=plan['symbol'],side=plan['side'],quality=quality,
                         observed_payments=matches,signed_receiver_rate_bps=str(signed) if signed is not None else None,
                         lag_rate_bps=str(D(plan['lag_funding_rate'])*10000)))
    observed=[D(r['signed_receiver_rate_bps']) for r in rows if r['signed_receiver_rate_bps']is not None]
    ordered=sorted(observed);n=len(ordered)
    return dict(rows=rows,selected_count=len(rows),quality_counts=dict(Counter(r['quality'] for r in rows)),
                observed_target_count=n,positive_receiving_rate_count=sum(x>0 for x in observed),negative_paying_rate_count=sum(x<0 for x in observed),
                conditional_mean_receiver_rate_bps=str(sum(observed,D(0))/n) if n else None,
                conditional_median_receiver_rate_bps=str(ordered[n//2] if n%2 else (ordered[n//2-1]+ordered[n//2])/2) if n else None,
                observed_receiver_rates_above_friction_bps={str(cost):sum(x>D(cost) for x in observed) for cost in (10,20,40)},
                actual_funding_cash_computed=False,price_data_read=False,returns_computed=False,economic_validation=False,
                selection_changed=False,runtime_authority='NONE',execution_authority='NONE')


def main():
    stage=Path('/tmp/lagged_funding_event_20261017');root=Path('/srv/ai-server/trading')
    output=stage/'rate_persistence_v1.json'
    if output.exists():raise ValueError('immutable_output')
    raw=(stage/'readiness_v1.json').read_bytes();ready=json.loads(raw)
    if ready['provisional_selected_count']!=1406 or ready['price_data_read']or ready['returns_computed']:raise ValueError('fixed_readiness')
    paths=[root/r['path'] for r in ready['file_manifest']]
    for path,item in zip(paths,ready['file_manifest']):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']:raise ValueError('pinned_cache_changed')
    import duckdb
    db=duckdb.connect(':memory:');db.execute("SET threads=1");db.execute("SET memory_limit='192MB'")
    try:
        db.from_parquet([str(p) for p in paths],hive_partitioning=True,union_by_name=True).create_view('funding_source')
        loaded=db.execute("SELECT symbol,timestamp,cast(funding_rate AS VARCHAR) FROM funding_source WHERE timestamp>=? AND timestamp<? AND ends_with(symbol,'USDT') ORDER BY symbol,timestamp",[ready['warmup_from_ms'],ready['entry_until_ms']]).fetchall()
        records=[dict(symbol=s,timestamp=t,funding_rate=r) for s,t,r in loaded]
        result=assess(ready['selected'],records)
        db.execute('CREATE TABLE selected(candidate VARCHAR,symbol VARCHAR,entry_ms BIGINT,exit_ms BIGINT)')
        db.executemany('INSERT INTO selected VALUES (?,?,?,?)',[(r['candidate'],r['symbol'],r['entry_ms'],r['exit_ms']) for r in ready['selected']])
        joined=db.execute('''SELECT s.candidate,f.timestamp,cast(f.funding_rate AS VARCHAR)
          FROM selected s JOIN funding_source f ON s.symbol=f.symbol AND f.timestamp>=s.entry_ms AND f.timestamp<=s.exit_ms
          WHERE f.timestamp>=? AND f.timestamp<? ORDER BY s.candidate,f.timestamp''',[ready['warmup_from_ms'],ready['entry_until_ms']]).fetchall()
        from_producer=sorted((r['candidate'],p['timestamp'],str(D(p['funding_rate']))) for r in result['rows'] for p in r['observed_payments'])
        if from_producer!=[(c,t,str(D(rate))) for c,t,rate in joined]:raise ValueError('independent_interval_join_mismatch')
    finally:db.close()
    for path,item in zip(paths,ready['file_manifest']):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']:raise ValueError('cache_changed_during_diagnostic')
    if (stage/'readiness_v1.json').read_bytes()!=raw:raise ValueError('readiness_changed')
    result.update(readiness_sha256=hashlib.sha256(raw).hexdigest(),independent_interval_join_equal=True,
                  implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  protocol_sha256=hashlib.sha256((stage/'docs/arch/strategy_acquisition_v1/LaggedFundingRatePersistenceDiagnosticV1.md').read_bytes()).hexdigest(),
                  original_market_provenance_verified=False,exchange_requests=0,financial_writes=0,runtime_changes=0)
    with output.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':main()
