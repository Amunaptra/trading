"""Synthetic full worker lifecycle. Temporary data ONLY; zero real transports."""
import asyncio
import json
import tempfile
import time

from research_lab.cpc_successor_v1.tests.test_coverage_worker_v2 import full_loop_probe


async def probe():
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix='coverage-full-worker-v2-') as root:
        proof = await full_loop_probe(root)
    return dict(schema_version='CPCSuccessorCoverageWorkerProbeV2',
        source='CLONED_SYNTHETIC_UNIT_FIXTURES_NOT_NATURAL_SIGNALS',
        elapsed_ms=(time.perf_counter()-started)*1000,
        caveat='Mock WS/context/history/market; not actual32 latency/RSS or economic performance',
        **proof)


if __name__ == '__main__':
    print(json.dumps(asyncio.run(probe()), indent=2, allow_nan=False))
