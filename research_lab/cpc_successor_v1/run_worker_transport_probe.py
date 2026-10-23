"""Real socket forced-disconnect probe in a disposable store, not a setup."""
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

    class DisconnectOnce:
        def __init__(self, url, options, disconnect):
            self.context = connect(url, **options)
            self.disconnect = disconnect
            self.received = 0

        async def __aenter__(self):
            self.socket = await self.context.__aenter__()
            return self

        async def __aexit__(self, *args):
            return await self.context.__aexit__(*args)

        async def recv(self):
            if self.disconnect and self.received >= 2:
                await self.socket.close()
                raise ConnectionError('forced_probe_disconnect')
            result = await self.socket.recv()
            self.received += 1
            return result

    def factory(url, **options):
        nonlocal connections
        connections += 1
        return DisconnectOnce(url, options, connections == 1)

    with tempfile.TemporaryDirectory(prefix='cpc_worker_probe_') as folder:
        store = CaptureStore(Path(folder) / 'marks.sqlite')
        stream = MarkStream(store, connect_factory=factory)
        started = time.time_ns() // 1_000_000
        try:
            await stream.subscribe(['BTCUSDT'])
            await asyncio.sleep(10)
            events = store.events('BTCUSDT', started, time.time_ns() // 1_000_000, limit=100)
            recovered = connections >= 2 and stream.events_received >= 5 and stream.error_code is None
            return {'schema_version': 'CPCSuccessorReconnectProbeV1',
                'status': 'RECOVERED' if recovered else 'FAILED', 'connections': connections,
                'reconnects': stream.reconnects, 'events_received': len(events),
                'max_event_gap_ms': max((b['event_time_ms']-a['event_time_ms']
                    for a, b in zip(events, events[1:])), default=None),
                'persistent_forward_rows': 0, 'exchange_writes': 0,
                'runtime_authority': 'NONE', 'execution_authority': 'NONE'}
        finally:
            await stream.close()


if __name__ == '__main__':
    print(json.dumps(asyncio.run(probe()), sort_keys=True))
