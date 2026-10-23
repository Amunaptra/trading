"""Bounded public-only socket comparison; no runtime, policy or order writes."""
import asyncio
import argparse
from collections import Counter
import json
from pathlib import Path
import time


ROOT = Path('/srv/ai-server/trading')


async def observe(symbols, seconds=55):
    from websockets.asyncio.client import connect
    result = dict(symbols=len(symbols), frames=0, closed=0, acks=0,
                  max_event_lag_ms=0, lag_over_2s=0, errors=[])
    closed_symbols = set()
    deadline = time.monotonic() + seconds
    try:
        async with connect('wss://fstream.binance.com/market/stream',
                           open_timeout=8, close_timeout=2, ping_interval=20,
                           ping_timeout=20, max_size=65536, max_queue=128) as ws:
            for index in range(0, len(symbols), 100):
                await ws.send(json.dumps(dict(method='SUBSCRIBE',
                    params=[s.lower()+'@kline_5m' for s in symbols[index:index+100]],
                    id=index//100+1)))
                await asyncio.sleep(.25)
            while time.monotonic() < deadline:
                try:
                    raw = await asyncio.wait_for(ws.recv(), min(5, deadline-time.monotonic()))
                except asyncio.TimeoutError:
                    continue
                result['frames'] += 1
                item = json.loads(raw)
                if 'id' in item:
                    result['acks'] += 1
                    continue
                data = item.get('data', item)
                lag = max(0, int(time.time()*1000)-data.get('E', int(time.time()*1000)))
                result['max_event_lag_ms'] = max(result['max_event_lag_ms'], lag)
                result['lag_over_2s'] += lag > 2000
                result['closed'] += bool(data.get('k', {}).get('x'))
                if data.get('k', {}).get('x'):
                    closed_symbols.add(data.get('s'))
    except Exception as exc:
        result['errors'].append(dict(type=type(exc).__name__, detail=str(exc)[:400]))
    result['unique_closed_symbols'] = len(closed_symbols)
    return result


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--sharded', action='store_true')
    parser.add_argument('--next-close', action='store_true')
    options = parser.parse_args()
    snapshot = json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_bytes())
    symbols = sorted(snapshot['latest_results'])
    if not 500 <= len(symbols) <= 600:
        raise ValueError('expected_full_current_universe')
    # Same endpoint and subscription type; independent diagnostic processes are
    # not a signal authority and cannot touch financial state.
    groups = [symbols, symbols[:30]] if not options.sharded else [
        symbols[index:index+30] for index in range(0, len(symbols), 30)]
    if options.next_close:
        # A live bounded diagnostic handle, not a simulated candle or stale replay.
        boundary = (int(time.time())//300+1)*300
        await asyncio.sleep(max(0, boundary-20-time.time()))
    controls = await asyncio.gather(*(observe(group) for group in groups))
    latest = json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_bytes())
    reasons = Counter(reason for row in latest['latest_results'].values()
                      for reason in row.get('results', {}).get('source', {}).get('reason_codes', []))
    print(json.dumps(dict(controls=controls, source_health=latest['health_state'],
        source_reasons=dict(reasons), pending_history_repairs=len(latest.get('pending_history_repairs', {})),
        source_reconnects=latest['counters'].get('ws_reconnects'),
        execution_writes=0, runtime_changed=False)))


if __name__ == '__main__':
    asyncio.run(main())
