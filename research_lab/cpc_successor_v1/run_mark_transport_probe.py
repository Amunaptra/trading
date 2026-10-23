"""Isolated MARK_PRICE connectivity proof; never a successor setup/outcome."""
import argparse
import asyncio
import json
import tempfile
import time
from pathlib import Path

from .capture_store import CaptureStore


async def probe(symbol, seconds):
    from websockets.asyncio.client import connect
    if not symbol.isalnum() or not symbol.endswith('USDT') or not 1 <= seconds <= 30:
        raise ValueError('invalid_probe_arguments')
    started = time.time_ns() // 1_000_000
    with tempfile.TemporaryDirectory(prefix='cpc_mark_probe_') as folder:
        store = CaptureStore(Path(folder) / 'marks.sqlite')
        async with connect('wss://fstream.binance.com/market/ws/' + symbol.lower() + '@markPrice@1s',
                           open_timeout=10, max_queue=32, max_size=65536) as socket:
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                try:
                    raw = await asyncio.wait_for(socket.recv(), timeout=max(.001, deadline-time.monotonic()))
                except asyncio.TimeoutError:
                    break
                store.append_mark(json.loads(raw), received_ms=time.time_ns() // 1_000_000,
                                  allowed_symbols={symbol})
        events = store.events(symbol, started, time.time_ns() // 1_000_000, limit=100)
    gaps = [b['event_time_ms']-a['event_time_ms'] for a,b in zip(events,events[1:])]
    return {'schema_version': 'CPCSuccessorMarkTransportProbeV1', 'symbol': symbol,
            'events_received': len(events), 'max_event_gap_ms': max(gaps, default=None),
            'status': 'CONNECTED' if events else 'NO_EVENTS', 'persistent_forward_rows': 0,
            'exchange_writes': 0, 'runtime_authority': 'NONE', 'execution_authority': 'NONE'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--symbol', default='BTCUSDT')
    parser.add_argument('--seconds', type=int, default=10)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(probe(args.symbol.upper(), args.seconds)), sort_keys=True))
