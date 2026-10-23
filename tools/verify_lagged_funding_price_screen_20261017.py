"""Independent raw-cache Decimal cash arithmetic plus full staged regressions."""
from decimal import Decimal,localcontext
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT=Path('/srv/ai-server/trading');STAGE=Path('/tmp/lagged_funding_event_20261017')
sys.path.insert(0,str(ROOT))
import research_lab.alpha_program_v1 as alpha
import research_lab.alpha_program_v1.tests as tests
import tools
alpha.__path__=[str(STAGE/'research_lab/alpha_program_v1'),*alpha.__path__]
tests.__path__=[str(STAGE/'research_lab/alpha_program_v1/tests'),*tests.__path__]
tools.__path__=[str(STAGE/'tools'),*tools.__path__]


def main():
    output=STAGE/'verification_v1.json'
    if output.exists():raise ValueError('immutable_verification')
    suite=unittest.defaultTestLoader.loadTestsFromNames(['research_lab.alpha_program_v1.tests.test_lagged_funding_event_v1',
        'tools.test_lagged_funding_rate_persistence_20261017','tools.test_lagged_funding_price_screen_20261017'])
    passed=unittest.TextTestRunner(verbosity=1).run(suite)
    if not passed.wasSuccessful() or passed.testsRun!=23 or passed.skipped:raise ValueError('all23testsrequired')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    ready=json.loads((STAGE/'readiness_v1.json').read_text());rates=json.loads((STAGE/'rate_persistence_v1.json').read_text())
    screen=json.loads((STAGE/'price_screen_v1.json').read_text())
    if screen['readiness_sha256']!=sha(STAGE/'readiness_v1.json') or screen['rate_diagnostic_sha256']!=sha(STAGE/'rate_persistence_v1.json'):
        raise ValueError('input_links')
    if [r['candidate'] for r in screen['rows']]!=[r['candidate'] for r in ready['selected']]:raise ValueError('selection_order_identity')
    for file in ready['file_manifest']+screen['price_file_manifest']:
        if sha(ROOT/file['path'])!=file['sha256']:raise ValueError('input_byte_identity')
    import duckdb
    db=duckdb.connect(':memory:');db.execute("SET threads=1");db.execute("SET memory_limit='192MB'")
    try:
        db.from_parquet([str(ROOT/f['path']) for f in screen['price_file_manifest']],hive_partitioning=True,union_by_name=True).create_view('price')
        db.from_parquet([str(ROOT/f['path']) for f in ready['file_manifest']],hive_partitioning=True,union_by_name=True).create_view('funding')
        complete=[r for r in screen['rows'] if r['returns']is not None];rate_map={r['candidate']:r for r in rates['rows']}
        db.execute('CREATE TABLE keys(candidate VARCHAR,symbol VARCHAR,entry_ms BIGINT,exit_ms BIGINT,pay_ms BIGINT,pay_open BIGINT)')
        db.executemany('INSERT INTO keys VALUES (?,?,?,?,?,?)',[(r['candidate'],r['symbol'],r['entry_ms'],r['exit_ms'],
            rate_map[r['candidate']]['observed_payments'][0]['timestamp'],rate_map[r['candidate']]['observed_payments'][0]['timestamp']//300000*300000) for r in complete])
        # Bound the independent join to the declared keys BEFORE self-joining;
        # never increase the 192MB envelope to hash the entire historical view.
        db.execute('''CREATE TEMP TABLE exact_price AS SELECT p.symbol,p.open_time,p.open
          FROM price p JOIN (SELECT symbol,entry_ms AS stamp FROM keys UNION
            SELECT symbol,exit_ms FROM keys UNION SELECT symbol,pay_open FROM keys) needed
          ON p.symbol=needed.symbol AND p.open_time=needed.stamp''')
        db.execute('''CREATE TEMP TABLE exact_rate AS SELECT f.symbol,f.timestamp,f.funding_rate
          FROM funding f JOIN (SELECT DISTINCT symbol,pay_ms FROM keys) needed
          ON f.symbol=needed.symbol AND f.timestamp=needed.pay_ms''')
        fetched=db.execute('''SELECT k.candidate,cast(e.open AS VARCHAR),cast(x.open AS VARCHAR),cast(p.open AS VARCHAR),cast(f.funding_rate AS VARCHAR)
          FROM keys k JOIN exact_price e ON e.symbol=k.symbol AND e.open_time=k.entry_ms
          JOIN exact_price x ON x.symbol=k.symbol AND x.open_time=k.exit_ms
          JOIN exact_price p ON p.symbol=k.symbol AND p.open_time=k.pay_open
          JOIN exact_rate f ON f.symbol=k.symbol AND f.timestamp=k.pay_ms ORDER BY k.candidate''').fetchall()
    finally:db.close()
    if len(fetched)!=1404 or len({r[0] for r in fetched})!=1404:raise ValueError('complete_independent_joins')
    values={r[0]:r[1:] for r in fetched};sums={str(c):Decimal(0) for c in (5,10,20)}
    with localcontext() as context:
        context.prec=50
        for row in complete:
            entry,exit_price,payment,rate=map(Decimal,values[row['candidate']])
            quantity=Decimal(1)/entry
            sign=Decimal(1 if row['side']=='long' else -1)
            gross=sign*quantity*(exit_price-entry)
            coupon=-sign*quantity*payment*rate
            for cost in (5,10,20):
                fee=(quantity*entry+quantity*exit_price)*Decimal(cost)/10000
                net=gross+coupon-fee;produced=row['returns'][str(cost)]
                for name,value in [('price',gross),('funding_proxy',coupon),('friction',fee),('net_proxy',net)]:
                    if abs(value-Decimal(produced[name]))>Decimal('1e-22'):raise ValueError('independent_component_mismatch')
                sums[str(cost)]+=net
        for cost,total in sums.items():
            if abs(total-Decimal(screen['scenarios'][cost]['sum_of_trade_proxy_returns_not_account_return']))>Decimal('1e-20'):
                raise ValueError('independent_aggregate_mismatch')
    result=dict(tests_passed=23,independent_raw_cache_joins=1404,decimal_precision=50,
                independent_all_components_and_scenarios_equal=True,selected_identities_preserved=1406,
                unknown_selected_preserved=2,net_proxy_sums={k:str(v) for k,v in sums.items()},
                input_sha256={n:sha(STAGE/n) for n in ('readiness_v1.json','rate_persistence_v1.json','price_screen_v1.json')},
                zero_new_exchange_requests=True,no_live_financial_changes=True,official_provenance_claimed=False,
                no_economic_source_qualified=True)
    with output.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps(result))


if __name__=='__main__':main()
