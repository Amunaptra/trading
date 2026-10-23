"""Read-only real socket continuity probe; never writes a forward ledger."""
import asyncio
import json
import tempfile
import time
from pathlib import Path

from .capture_store import CaptureStore
from .worker_runtime import MarkStream


async def probe():
    from websockets.asyncio.client import connect
    connections = 0

    def factory(url, **options):
        nonlocal connections
        connections += 1
        return connect(url, **options)

    with tempfile.TemporaryDirectory(prefix='cpc_subscription_probe_') as folder:
        store = CaptureStore(Path(folder) / 'marks.sqlite')
        stream = MarkStream(store, connect_factory=factory)
        started = time.time_ns() // 1_000_000
        try:
            await stream.subscribe(['BTCUSDT', 'ETHUSDT'])
            await asyncio.sleep(4)
            changed = time.time_ns() // 1_000_000
            await stream.subscribe(['BTCUSDT', 'SOLUSDT'])
            await asyncio.sleep(5)
            ended = time.time_ns() // 1_000_000
            btc = store.events('BTCUSDT', started, ended, limit=100)
            sol = store.events('SOLUSDT', changed, ended, limit=100)
            gap = max((b['event_time_ms']-a['event_time_ms']
                       for a, b in zip(btc, btc[1:])), default=None)
            passed = (connections == 1 and stream.reconnects == 0
                      and len(btc) >= 7 and len(sol) >= 3
                      and gap is not None and gap <= 5000
                      and stream.error_code is None)
            return {'schema_version': 'CPCSuccessorSubscriptionUpdateProbeV1',
                    'status': 'PASSED' if passed else 'FAILED',
                    'connections': connections, 'reconnects': stream.reconnects,
                    'common_symbol_events': len(btc), 'added_symbol_events': len(sol),
                    'max_common_event_gap_ms': gap, 'error_code': stream.error_code,
                    'persistent_forward_rows': 0, 'exchange_writes': 0,
                    'runtime_authority': 'NONE', 'execution_authority': 'NONE'}
        except Exception as exc:
            return {'schema_version': 'CPCSuccessorSubscriptionUpdateProbeV1',
                    'status': 'FAILED', 'connections': connections,
                    'reconnects': stream.reconnects, 'error_code': stream.error_code,
                    'exception': type(exc).__name__, 'exchange_writes': 0,
                    'persistent_forward_rows': 0, 'runtime_authority': 'NONE',
                    'execution_authority': 'NONE'}
        finally:
            await stream.close()


if __name__ == '__main__':
    print(json.dumps(asyncio.run(probe()), sort_keys=True))
