"""No-network integration/regression proof and 522-member resource rehearsal."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import unittest

ROOT=Path(os.environ.get('SUCCESSOR_PROBE_ROOT','/mnt/SlotEng/Project/trading')) if sys.platform!='win32' else Path(__file__).resolve().parents[1]
STAGE=Path(os.environ.get('SUCCESSOR_PROBE_STAGE','/tmp/successor_impulse_origin_20261010')) if sys.platform!='win32' else ROOT
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
import research_lab.cpc_successor_v1 as package
package.__path__=[str(STAGE/'research_lab/cpc_successor_v1'),*package.__path__]

TESTS=['tools.test_successor_flow_owner_v2',
    *['research_lab.cpc_successor_v1.tests.test_'+name for name in (
        'public_5m_feed_v2','entry_admission_v2','coverage_worker_v2','full_universe_core',
        'public_socket_shards_v2','history_checkpoint_v2','history_checkpoint_worker_v2',
        'signal_outbox_v2','history_recovery_v1','entry_market_join_v2')]]


def benchmark():
    from research_lab.cpc_successor_v1 import aggressor_flow_observations_v2 as flow
    from research_lab.cpc_successor_v1.entry_admission_v2 import _bounded_row
    from research_lab.cpc_successor_v1.tests import test_history_checkpoint_v2 as fixture
    from research_lab.cpc_successor_v1.five_minute_source_v2 import visible_public_bars
    from research_lab.cpc_successor_v1.coverage_resources_v2 import CoverageResourcesFull,ReservedAuditQueue
    count=522;resources=CoverageResourcesFull(symbols=count);queue=ReservedAuditQueue(resources)
    raw=dict(base_volume='10',quote_volume='1000',taker_buy_base='6',taker_buy_quote='600',trade_count=10)
    example=[]
    for row in fixture.history():
        first=flow.attach_flow(row,{k:None for k in raw})['aggressor_flow']
        good=flow.attach_flow(dict(row,received_at_ms=row['received_at_ms']+10),raw)['aggressor_flow']
        conflict=flow.attach_flow(dict(row,received_at_ms=row['received_at_ms']+20),
            dict(raw,taker_buy_base='7',taker_buy_quote='700'))['aggressor_flow']
        example.append(_bounded_row(dict(row,**{flow.KEY:[first,good,conflict]})))
    archives=[];start=time.perf_counter();checkpoint_bytes=0;cache_bytes=0
    for index in range(count):
        symbol='P%04dUSDT'%index
        rows=[dict(row,symbol=symbol) for row in example]
        source=visible_public_bars(rows,symbol=symbol,as_of_ms=fixture.NOW,max_close_delay_ms=1000)
        work=dict(symbol=symbol,receipts=rows,source=source)
        archive=flow.archive_work_observations(work,as_of_ms=fixture.NOW,max_close_delay_ms=1000)
        queue.put_nowait(dict(kind='PATTERN_EVALUATION',aggressor_flow_evidence=archive),closed_event=True)
        archives.append(len(json.dumps(archive,separators=(',',':'))))
        cache_bytes+=len(json.dumps(rows,separators=(',',':')))
        checkpoint_bytes+=len(json.dumps([{k:v for k,v in row.items() if k!=flow.KEY} for row in rows],separators=(',',':')))
    duration=time.perf_counter()-start
    return dict(symbols=count,bars_per_symbol=24,observations_per_bar=3,
        measured_seconds=duration,maximum_archive_bytes=max(archives),
        ancillary_queue_bytes=queue.bytes,queue_max_bytes=resources.queue_bytes,
        cache_json_bytes=cache_bytes,price_checkpoint_json_bytes=checkpoint_bytes,
        checkpoint_flow_persistence='NONE_PRICE_ONLY_CACHE_COLD_AUDIT_OWNS_FLOW',
        note='synthetic522max-observationburst; not live latency/RSS/disk headroom proof')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_proof_required')
    suite=unittest.defaultTestLoader.loadTestsFromNames(TESTS)
    result=unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    resource=benchmark()
    changed=['aggressor_flow_v1.py','aggressor_flow_observations_v2.py','public_5m_feed_v2.py',
             'entry_admission_v2.py','bar_volume_v3.py','run_coverage_feed_v2.py']
    data=dict(tests=result.testsRun,failures=0,resource_rehearsal=resource,
        candidate_hashes={name:hashlib.sha256((STAGE/'research_lab/cpc_successor_v1'/name).read_bytes()).hexdigest()
                          for name in changed},
        native_sha256=hashlib.sha256((ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py').read_bytes()).hexdigest(),
        network_attempts=0,financial_writes=0,economic_validation=False,live_deployment=False)
    with args.output.open('x',encoding='utf-8') as out:json.dump(data,out,sort_keys=True,indent=2)
    print(json.dumps(data))


if __name__=='__main__':main()
