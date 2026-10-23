"""Hourly cache-only sweep supervisor; independent of capture transport."""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

from .worker_runtime import WriterLock
from .run_structure_sweep import _atomic_json


def due_boundary(now_ms):
    # Give the existing cache two minutes to receive the closed hourly bars.
    return ((now_ms - 120_000) // 3_600_000) * 3_600_000 - 1


async def run(root):
    runtime = root / 'research_lab/runtime'
    last_success = None
    while True:
        boundary = due_boundary(time.time_ns() // 1_000_000)
        if boundary != last_success:
            started = time.monotonic()
            process = await asyncio.create_subprocess_exec(sys.executable, '-m',
                'research_lab.cpc_successor_v1.run_structure_sweep', '--project-root', str(root),
                stdout=asyncio.subprocess.DEVNULL)
            code = await process.wait()  # inner sweep enforces 1,800-second worker bound
            status = {'schema_version': 'CPCSuccessorSweepWorkerStatusV1',
                'runtime_authority': 'NONE', 'execution_authority': 'NONE',
                'eligible_for_execution': False, 'exit_code': code,
                'updated_at_ms': time.time_ns() // 1_000_000,
                'elapsed_seconds': round(time.monotonic() - started, 3)}
            if code == 0:
                result = json.loads((runtime / 'cpc_successor_structure_sweep_latest.json').read_text())
                status['decision_time'] = result['decision_time']
                if result['decision_time'] >= boundary:
                    last_success = boundary
                    status['health_state'] = 'HEALTHY'
                else:
                    status['health_state'] = 'DEGRADED_CACHE_NOT_CURRENT'
            else:
                status['health_state'] = 'DEGRADED_SWEEP_FAILED'
            _atomic_json(runtime / 'cpc_successor_sweep_worker_latest.json', status)
            print(json.dumps(status, sort_keys=True), flush=True)
        await asyncio.sleep(60)


def main():
    root = Path(__file__).resolve().parents[2]
    with WriterLock(root / 'research_lab/runtime/cpc_successor_sweep.lock'):
        asyncio.run(run(root))


if __name__ == '__main__':
    main()
