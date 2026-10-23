"""Read-only Demo group capacity/lag comparison; bounded to55seconds."""
import asyncio
from collections import Counter
import json
from pathlib import Path
import time
from websockets.asyncio.client import connect


async def probe(symbols,compression):
    counts=Counter();lags=[];started=time.monotonic();error=None
    url='wss://demo-fstream.binance.com/public/stream?streams='+('/'.join(s.lower()+'@bookTicker' for s in symbols))
    try:
        async with connect(url,open_timeout=7,ping_interval=20,ping_timeout=20,
                compression=compression,max_queue=32) as ws:
            while time.monotonic()-started<55:
                try:raw=await asyncio.wait_for(ws.recv(),2)
                except TimeoutError:continue
                x=json.loads(raw);x=x.get('data',x)
                lag=int(time.time()*1000)-x['E'];counts['events']+=1
                counts['fresh' if 0<=lag<=2000 else 'stale']+=1
                lags.append(lag)
    except Exception as exc:error=str(exc)
    return dict(count=len(symbols),compression=compression,counts=dict(counts),
        first_lag=lags[0] if lags else None,last_lag=lags[-1] if lags else None,
        max_lag=max(lags) if lags else None,error=error)


async def main():
    p=Path('/srv/ai-server/trading/research_lab/config/cpc_successor_coverage_membership_full_universe.json')
    symbols=sorted(json.loads(p.read_text())['demo_compatible_symbols'])
    for result in await asyncio.gather(probe(symbols[60:120],None),
            probe(symbols[60:90],None),probe(symbols[60:90],'deflate')):
        print(json.dumps(result),flush=True)


if __name__=='__main__':asyncio.run(main())
