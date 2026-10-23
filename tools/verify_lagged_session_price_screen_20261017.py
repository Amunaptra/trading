"""Independent Decimal50 reconstruction of all prescribed source slots/cash."""
from decimal import Decimal,localcontext
from datetime import datetime,timezone
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT=Path('/srv/ai-server/trading');STAGE=Path('/tmp/lagged_session_source_20261017')
sys.path.insert(0,str(ROOT))
import research_lab.alpha_program_v1 as alpha
import research_lab.alpha_program_v1.tests as tests
import tools
alpha.__path__=[str(STAGE/'research_lab/alpha_program_v1'),*alpha.__path__]
tests.__path__=[str(STAGE/'research_lab/alpha_program_v1/tests'),*tests.__path__]
tools.__path__=[str(STAGE/'tools'),*tools.__path__]


def main():
    import duckdb
    output=STAGE/'price_verification_v1.json'
    if output.exists():raise ValueError('immutable_proof')
    suite=unittest.defaultTestLoader.loadTestsFromNames(['research_lab.alpha_program_v1.tests.test_lagged_session_proposal_v1','tools.test_lagged_session_price_screen_20261017'])
    result=unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful() or result.testsRun!=16 or result.skipped:raise ValueError('16tests_required')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    path=STAGE/'price_screen_v1.json';raw=path.read_bytes();screen=json.loads(raw)
    for file in screen['file_manifest']:
        if sha(ROOT/file['path'])!=file['sha256']:raise ValueError('input_hash_mismatch')
    hourly_paths=[str(ROOT/f['path']) for f in screen['file_manifest'] if '/klines/' in f['path']]
    funding_paths=[str(ROOT/f['path']) for f in screen['file_manifest'] if '/funding/' in f['path']]
    db=duckdb.connect(':memory:');db.execute("SET threads=1");db.execute("SET memory_limit='192MB'")
    try:
        db.from_parquet(hourly_paths,hive_partitioning=True,union_by_name=True).create_view('h')
        db.from_parquet(funding_paths,hive_partitioning=True,union_by_name=True).create_view('f')
        hourly=db.execute('SELECT symbol,open_time,close_time,cast(open AS VARCHAR),cast(close AS VARCHAR) FROM h ORDER BY symbol,open_time').fetchall()
        funding=db.execute('SELECT symbol,timestamp,cast(funding_rate AS VARCHAR) FROM f ORDER BY symbol,timestamp').fetchall()
    finally:db.close()
    h={};f=defaultdict(list)
    for symbol,time,end,op,cl in hourly:
        if (symbol,time) in h or end!=time+3599999:raise ValueError('hourly_identity')
        h[(symbol,time)]=(Decimal(op),Decimal(cl))
    for symbol,time,rate in funding:f[symbol].append((time,Decimal(rate)))
    if len(screen['rows'])!=244 or len({(r['symbol'],r['entry_ms']) for r in screen['rows']})!=244:raise ValueError('244_original_slots')
    lower=1772323200000;upper=1777593600000;hour=3600000
    expected={(symbol,day+cut*hour) for symbol,cuts in [('BTCUSDT',(8,20)),('ETHUSDT',(5,17))]
              for day in range(lower,upper,24*hour) for cut in cuts}
    if expected!={(r['symbol'],r['entry_ms']) for r in screen['rows']}:raise ValueError('prescribed_clock_identity')
    sums=defaultdict(lambda:[Decimal(0),Decimal(0)]);observed=defaultdict(int);outside=0
    with localcontext() as context:
        context.prec=50
        for row in screen['rows']:
            symbol=row['symbol'];start=row['entry_ms'];end=row['exit_ms']
            if end!=start+12*hour:raise ValueError('12h_exit_contract')
            if end>upper:
                if row['quality']!='OUTSIDE_DEVELOPMENT_WINDOW' or row['scenarios']is not None:raise ValueError('outside_development_no_outcome')
                outside+=1;continue
            is_eth_night=symbol=='ETHUSDT' and datetime.fromtimestamp(start/1000,timezone.utc).hour==17
            if is_eth_night:side='long'
            else:
                prior=[h[(symbol,stamp)][1] for stamp in range(start-25*hour,start-12*hour,hour)]
                delta=prior[-1]-prior[0];side='short' if delta>0 else 'long' if delta<0 else 'flat'
            if row['side']!=side:raise ValueError('independent_previous_same_session_side')
            if side=='flat':
                if row['quality']!='FLAT_OBSERVED':raise ValueError('flat_must_be_observed')
                observed[symbol]+=1;continue
            if row['quality']!='CONDITIONAL_CACHE_MEASUREMENT':raise ValueError('unexpected_unavailable_current_measurement')
            entry=h[(symbol,start)][0];exit_price=h[(symbol,end)][0];quantity=1/entry
            direction=Decimal(1 if side=='long' else -1)
            gross=direction*quantity*(exit_price-entry);cashlow=cashhigh=Decimal(0)
            payments=[(time,rate) for time,rate in f[symbol] if start<=time<=end]
            if len(payments)!=len(row['payments']):raise ValueError('all_observed_funding_preserved')
            for (time,rate),stored in zip(payments,row['payments']):
                proxy=h[(symbol,time//hour*hour)][0];cash=-direction*quantity*proxy*rate
                if stored['timestamp']!=time or Decimal(stored['rate'])!=rate:raise ValueError('funding_source_identity')
                if time in (start,end):cashlow+=min(Decimal(0),cash);cashhigh+=max(Decimal(0),cash)
                else:cashlow+=cash;cashhigh+=cash
            for cost in (5,10,20):
                fee=Decimal(cost)/10000*quantity*(entry+exit_price)
                components=dict(price=gross,funding_lower=cashlow,funding_upper=cashhigh,friction=fee,
                                net_lower=gross+cashlow-fee,net_upper=gross+cashhigh-fee)
                for name,value in components.items():
                    if abs(value-Decimal(row['scenarios'][str(cost)][name]))>Decimal('1e-22'):raise ValueError('independent_component_mismatch')
                sums[(symbol,str(cost))][0]+=components['net_lower'];sums[(symbol,str(cost))][1]+=components['net_upper']
            observed[symbol]+=1
        for (symbol,cost),(lo,hi) in sums.items():
            original=screen['assets'][symbol]['scenarios'][cost]
            if original['observed_intervals']!=observed[symbol]:raise ValueError('observed_denominator')
            for name,value in [('sum_net_lower_not_account_return',lo),('sum_net_upper_not_account_return',hi)]:
                if abs(value-Decimal(original[name]))>Decimal('1e-20'):raise ValueError('aggregate_cash_mismatch')
    proof=dict(tests_passed=16,all_prescribed_slots=244,outside_development_retained=outside,
        independently_recomputed_observed_slots=dict(observed),independent_directions_and_all_components_equal=True,
        decimal_precision=50,price_screen_sha256=hashlib.sha256(raw).hexdigest(),
        no_source_or_cost_parameter_changed=True,original_market_provenance_verified=False,
        economic_source_qualified=False,exchange_requests=0,runtime_changes=0,financial_writes=0)
    with output.open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
