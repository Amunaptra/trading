"""Read-only Demo market connectivity/cadence probe; no account or order calls."""
import asyncio
import json
import time
from websockets.asyncio.client import connect


async def main():
    for path in ('/public/stream?streams=btcusdt@bookTicker/nearusdt@bookTicker',
                 '/stream?streams=btcusdt@bookTicker/nearusdt@bookTicker'):
        started = time.monotonic()
        count = 0
        ages = []
        try:
            async with connect('wss://demo-fstream.binance.com'+path, open_timeout=7) as ws:
                deadline = time.monotonic()+5
                while time.monotonic()<deadline:
                    payload = json.loads(await asyncio.wait_for(ws.recv(), 3))
                    event = payload.get('data', payload)
                    if event.get('e') == 'bookTicker':
                        count += 1
                        ages.append(int(time.time()*1000)-event['E'])
                print(json.dumps(dict(path=path,count=count,min_age_ms=min(ages),
                    max_age_ms=max(ages),elapsed_s=round(time.monotonic()-started,3))))
        except Exception as exc:
            print(json.dumps(dict(path=path,count=count,error=type(exc).__name__,
                elapsed_s=round(time.monotonic()-started,3))))


asyncio.run(main())
