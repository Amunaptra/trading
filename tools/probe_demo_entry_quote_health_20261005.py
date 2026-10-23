"""Read-only 12s Demo book observation. Never opens account/order connections."""
import asyncio
from collections import Counter
from decimal import Decimal
import json
import time
from websockets.asyncio.client import connect


async def main():
    symbols=('BTCUSDT','BRUSDT','SANDUSDT','PHAUSDT')
    url='wss://demo-fstream.binance.com/public/stream?streams='+'/'.join(s.lower()+'@bookTicker' for s in symbols)
    rows={s:dict(counts=Counter(),spreads=[],event_ages=[],transaction_ages=[]) for s in symbols}
    async with connect(url,open_timeout=7) as ws:
        until=time.monotonic()+12
        while time.monotonic()<until:
            try:payload=json.loads(await asyncio.wait_for(ws.recv(),max(.01,until-time.monotonic())))
            except asyncio.TimeoutError:break
            event=payload.get('data',payload);symbol=event.get('s')
            if symbol not in rows or event.get('e')!='bookTicker':continue
            row=rows[symbol];now=int(time.time()*1000)
            ea,ta=now-event['E'],now-event.get('T',event['E'])
            bid,ask=Decimal(event['b']),Decimal(event['a'])
            row['counts']['events']+=1
            if ea<0:row['counts']['future_event']+=1
            if ta<0:row['counts']['future_transaction']+=1
            if ea>2000:row['counts']['stale_event']+=1
            if ta>2000:row['counts']['stale_transaction']+=1
            if 0<=ea<=2000 and 0<=ta<=2000:row['counts']['fresh_timestamp_pair']+=1
            if bid<=0 or ask<bid:row['counts']['invalid_book']+=1;continue
            spread=float((ask-bid)/((ask+bid)/2)*10000)
            row['spreads'].append(spread);row['event_ages'].append(ea);row['transaction_ages'].append(ta)
            row['last']=dict(best_bid=str(bid),best_ask=str(ask),spread_bp=round(spread,3),
                event_age_ms=ea,transaction_age_ms=ta,received_at_ms=now)
    result=[]
    for symbol,row in rows.items():
        result.append(dict(symbol=symbol,counts=dict(row['counts']),last=row.get('last'),
            min_spread_bp=round(min(row['spreads']),3) if row['spreads'] else None,
            max_spread_bp=round(max(row['spreads']),3) if row['spreads'] else None,
            min_event_age_ms=min(row['event_ages']) if row['event_ages'] else None,
            max_event_age_ms=max(row['event_ages']) if row['event_ages'] else None,
            min_transaction_age_ms=min(row['transaction_ages']) if row['transaction_ages'] else None,
            max_transaction_age_ms=max(row['transaction_ages']) if row['transaction_ages'] else None))
    print(json.dumps(dict(observed_at_ms=int(time.time()*1000),duration_s=12,
        scope='CURRENT_DEMO_READ_ONLY_NOT_HISTORICAL_REJECTION_PRICES',rows=result)),flush=True)


if __name__=='__main__':asyncio.run(main())
