"""INERT synthetic32 component probe. Fixtures, not natural signals or trades.

No transport is installed. All cold writes are TEMPORARY test fixtures. The
caller may persist stdout as a new report, never a live runtime snapshot.
"""
import asyncio
from collections import Counter
import copy
import json
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

from research_lab.cpc_successor_v1.coverage_resources_v2 import CoverageResources, ReservedAuditQueue
from research_lab.cpc_successor_v1.coverage_cohort_v2 import CoverageCohort
from research_lab.cpc_successor_v1.segmented_audit_v2 import SegmentedAuditWriter
from research_lab.cpc_successor_v1.entry_admission_v2 import evaluate_closed_work
from research_lab.cpc_successor_v1.entry_market_join_v2 import join_entry_market
from research_lab.cpc_successor_v1.tests.test_entry_admission_v2 import prepared
from research_lab.cpc_successor_v1.tests.test_entry_market_join_v2 import inputs


def relabel(value, symbol):
    if isinstance(value, dict):
        return {key: relabel(item, symbol) for key, item in value.items()}
    if isinstance(value, list):
        return [relabel(item, symbol) for item in value]
    if isinstance(value, str):
        return value.replace('AAAUSDT', symbol)
    return copy.deepcopy(value)


async def probe():
    started = time.perf_counter()
    resources = CoverageResources()
    symbols = tuple('P%03dUSDT' % i for i in range(32))
    core = resources.admission(symbols)
    baseline, args, live = prepared()
    short = inputs('short')
    at = [args['as_of_ms']]
    ledger = CoverageCohort(symbols, clock=lambda: at[0], monotonic=lambda: 100.)
    audit = ReservedAuditQueue(resources)
    jobs = {}
    states = Counter()
    with patch('urllib.request.urlopen', side_effect=AssertionError('probe_must_not_use_network')):
        for symbol in symbols:
            seed = relabel(list(baseline._bars['AAAUSDT'].values()), symbol)
            core.seed(symbol, seed, as_of_ms=seed[-1]['received_at_ms'])
            receipt = relabel(live, symbol)
            admission = core.ingest(receipt, as_of_ms=at[0])
            audit.put_nowait(dict(kind='LIVE_CLOSED_RECEIPT', recorded_at_ms=at[0],
                symbol=symbol, receipt=receipt, admission=admission), closed_event=True)
        while True:
            batch = core.take_batch(as_of_ms=at[0])
            if not batch:
                break
            assert len(batch) <= resources.batch_size
            for work in batch:
                symbol = work['symbol']
                structures = {side: relabel(value['structure'], symbol)
                              for side, value in (('long', args), ('short', short))}
                barriers = {side: relabel(value['barriers'], symbol)
                            for side, value in (('long', args), ('short', short))}
                results = evaluate_closed_work(work, structures=structures, barriers=barriers,
                    policy=args['policy'], as_of_ms=at[0], max_close_delay_ms=15000)
                states.update(side+'_'+value['status'] for side, value in results.items())
                audit.put_nowait(dict(kind='PATTERN_EVALUATION', recorded_at_ms=at[0],
                    symbol=symbol, results=results), closed_event=True)
                if any(r.get('status') == 'ENTRY_WINDOW_OBSERVED' for r in results.values()):
                    ledger.offer(symbol, work['close_time'])
                    jobs[symbol] = (work, structures, barriers, results)
            await asyncio.sleep(0)
        joins = Counter()
        while True:
            item = ledger.take()
            if item['status'] != 'MARKET_PAIR_ADMITTED':
                break
            symbol = item['symbol']
            work, structures, barriers, results = jobs[symbol]
            fixture = relabel(args, symbol)
            joined = join_entry_market(structure=structures['long'], receipts=work['receipts'],
                barriers=barriers['long'], policy=args['policy'], quote=fixture['quote'],
                depth=fixture['depth'], commission=fixture['commission'], as_of_ms=at[0],
                max_close_delay_ms=15000, notional_usdt=100)
            joins[joined['status']] += 1
            audit.put_nowait(dict(kind='MOCK_MARKET_RESULT', recorded_at_ms=at[0],
                symbol=symbol, result=joined))
            ledger.complete(symbol, item['close_time'])
        with tempfile.TemporaryDirectory(prefix='coverage-components-v2-') as temp:
            with SegmentedAuditWriter(Path(temp)) as writer:
                while audit.rows:
                    batch = await audit.get_batch()
                    writer.append_batch([json.loads(raw) for raw, _ in batch])
                    audit.committed(batch)
                await audit.queue.join()
                durable = writer.head['rows']
                last_hash = writer.head['previous_record_sha256']
            with SegmentedAuditWriter(Path(temp)) as writer:
                assert writer.head['rows'] == durable
                assert writer.head['previous_record_sha256'] == last_hash
                recovery = writer.recovered_rows
        resource_status = item
        at[0] = live['close_time']+15001
        ledger.take()  # Remaining26 jobs expire, never silently moved forward.
    return dict(schema_version='CPCSuccessorCoverageComponentProbeV2',
        source='SYNTHETIC_CLONED_UNIT_FIXTURES_NOT_NATURAL_MARKET',
        loaded_symbols=32, source_cache=core.snapshot(), pattern_states=dict(states),
        mock_market_states=dict(joins), resource_deferral=resource_status,
        cohort=ledger.snapshot(), audit=audit.snapshot(), durable_rows=durable,
        recovered_rows_on_clean_restart=recovery,
        elapsed_ms=(time.perf_counter()-started)*1000, simulated_clock=True,
        timing_caveat='Not WS/network latency,512MiB proof,expanded live coverage or economic performance',
        exchange_requests=0, exchange_writes=0, orders_enabled=False,
        runtime_authority='NONE', execution_authority='NONE', eligible_for_execution=False)


if __name__ == '__main__':
    print(json.dumps(asyncio.run(probe()), indent=2, allow_nan=False))
