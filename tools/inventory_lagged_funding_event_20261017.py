"""Existing TRAIN-window funding-only readiness; no prices or exchange IO."""
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import resource
import sys
import time
import unittest

ROOT=Path('/srv/ai-server/trading');STAGE=Path('/tmp/lagged_funding_event_20261017')
sys.path.insert(0,str(ROOT))
import research_lab.alpha_program_v1 as package
import research_lab.alpha_program_v1.tests as test_package
package.__path__=[str(STAGE/'research_lab/alpha_program_v1'),*package.__path__]
test_package.__path__=[str(STAGE/'research_lab/alpha_program_v1/tests'),*test_package.__path__]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    os.nice(15)
    output=STAGE/'readiness_v1.json'
    if output.exists():raise ValueError('immutable_readiness_output')
    started=time.monotonic()
    pins={'research_lab/cpc_successor_v1/entry_window_v2.py':'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224',
          'execution_layer_v4/config/settings.json':'a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690',
          'execution_layer_v4/config/successor_demo_activation_v2.json':'450011f3625b405666493d70158386d1894ec70c13d4f92cb14b585f5052ed1a'}
    if any(sha(ROOT/name)!=pin for name,pin in pins.items()):raise ValueError('live_boundary_drift')
    suite=unittest.defaultTestLoader.loadTestsFromName('research_lab.alpha_program_v1.tests.test_lagged_funding_event_v1')
    tests=unittest.TextTestRunner(verbosity=1).run(suite)
    if not tests.wasSuccessful() or tests.testsRun!=12 or tests.skipped:raise ValueError('complete_causal_tests_required')
    from research_lab.alpha_program_v1.lagged_funding_event_v1 import proposals,capacity
    import duckdb
    base=ROOT/'data_lake/parquet/binance_um/funding'
    paths=sorted(p for p in base.glob('symbol=*/year=2026/month=*/data.parquet') if int(p.parent.name.split('=')[1]) in (2,3,4))
    if not 0<len(paths)<=4000 or sum(p.stat().st_size for p in paths)>32*1024**2:raise ValueError('declared_funding_input_bound')
    inventory=[dict(path=str(p.relative_to(ROOT)),bytes=p.stat().st_size,sha256=sha(p)) for p in paths]
    warm,lower,upper=1769904000000,1772323200000,1777593600000
    db=duckdb.connect(':memory:')
    db.execute("SET threads=1");db.execute("SET memory_limit='192MB'");db.execute("SET TimeZone='UTC'")
    try:
        db.from_parquet([str(p) for p in paths],hive_partitioning=True,union_by_name=True).create_view('observed_funding')
        invalid=db.execute('SELECT count(*) FROM observed_funding WHERE symbol IS NULL OR timestamp IS NULL OR funding_rate IS NULL OR NOT isfinite(funding_rate)').fetchone()[0]
        if invalid:raise ValueError('invalid_cached_funding_rows')
        excluded_nonusdt=db.execute("SELECT count(*) FROM observed_funding WHERE NOT ends_with(symbol,'USDT')").fetchone()[0]
        loaded=db.execute("SELECT symbol,timestamp,cast(funding_rate AS VARCHAR) FROM observed_funding WHERE timestamp>=? AND timestamp<? AND ends_with(symbol,'USDT') ORDER BY symbol,timestamp",[warm,upper]).fetchall()
        if len(loaded)>300000:raise ValueError('declared_row_bound')
    finally:db.close()
    records=[dict(symbol=symbol,timestamp=stamp,funding_rate=rate) for symbol,stamp,rate in loaded]
    generated=proposals(records,entry_from_ms=lower,entry_until_ms=upper,as_of_ms=upper)
    portfolio=capacity(generated['proposals'])
    for item,path in zip(inventory,paths):
        if path.stat().st_size!=item['bytes'] or sha(path)!=item['sha256']:raise ValueError('input_changed_during_readiness')
    if any(sha(ROOT/name)!=pin for name,pin in pins.items()):raise ValueError('live_boundary_changed')
    proposal_rows=generated['proposals'];selected=portfolio['selected']
    result=dict(schema='LaggedFundingEventReadinessV1',captured_at=datetime.now(timezone.utc).isoformat(),
        tests_passed=12,source_sha256=sha(STAGE/'research_lab/alpha_program_v1/lagged_funding_event_v1.py'),
        protocol_sha256=sha(STAGE/'docs/arch/strategy_acquisition_v1/LaggedFundingEventResearchContractV1.md'),
        file_contents_pinned=True,file_manifest=inventory,input_files=len(paths),input_bytes=sum(r['bytes'] for r in inventory),
        funding_rows=len(records),funding_symbols=len({r['symbol'] for r in records}),nonusdt_input_rows=excluded_nonusdt,
        warmup_from_ms=warm,entry_from_ms=lower,entry_until_ms=upper,
        input_rate_representation='BINARY64_CACHE_TO_DECIMAL_STRING_NOT_ORIGINAL_RAW',
        source_market_provenance_established=False,original_publication_clock_verified=False,
        proposal_count=len(proposal_rows),provisional_selected_count=len(selected),
        selected_side_counts=dict(Counter(r['side'] for r in selected)),
        distinct_selected_entry_clocks=len({r['entry_ms'] for r in selected}),
        distinct_selected_days=len({r['entry_ms']//86400000 for r in selected}),
        proposal_reasons=generated['reasons'],capacity_exclusions=portfolio['exclusions'],
        selected=selected,all_proposals=proposal_rows,source_config_activation_pins_unchanged=True,
        elapsed_seconds=round(time.monotonic()-started,3),peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        price_data_read=False,funding_cash_computed=False,returns_computed=False,economic_validation=False,
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
        exchange_requests=0,financial_writes=0,collector_writes=0,runtime_changes=0)
    with output.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('file_manifest','selected','all_proposals','capacity_exclusions')}))


if __name__=='__main__':main()
