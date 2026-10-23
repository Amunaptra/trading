"""No trading IO: complete hourly trade-price excursion evidence, not stop replay."""
from decimal import Decimal as D
from collections import defaultdict

HOUR=3600000


def paths(rows,hourly):
    index=defaultdict(list)
    for bar in hourly:
        index[(bar['symbol'],bar['open_time'])].append(bar)
    result=[]
    for row in rows:
        out=dict(symbol=row['symbol'],entry_ms=row['entry_ms'],exit_ms=row['exit_ms'],
                 source_quality=row['quality'],side=row.get('side'),session=row['session'])
        if row.get('scenarios') is None:
            result.append(dict(out,path_quality='NOT_OBSERVED'));continue
        if row['side']=='flat':
            result.append(dict(out,path_quality='FLAT',mfe='0',mae='0'));continue
        try:
            entry=D(row['entry_open']);sign=D(1 if row['side']=='long' else -1)
            favorable=[];adverse=[]
            for stamp in range(row['entry_ms'],row['exit_ms'],HOUR):
                records=index.get((row['symbol'],stamp),[])
                if len(records)!=1:raise ValueError('missing_or_duplicate_path_bar')
                b=records[0]
                if b['close_time']!=stamp+HOUR-1:raise ValueError('path_clock')
                high,low=D(str(b['high'])),D(str(b['low']))
                if not high.is_finite() or not low.is_finite() or not 0<low<=high:
                    raise ValueError('path_prices')
                favorable.append((max(D(0),sign*((high if sign>0 else low)-entry)/entry),stamp))
                adverse.append((max(D(0),-sign*((low if sign>0 else high)-entry)/entry),stamp))
            if len(favorable)!=12:raise ValueError('exact12hours')
            mfe=max(favorable,key=lambda p:p[0]);mae=max(adverse,key=lambda p:p[0])
            result.append(dict(out,path_quality='TRADE_OHLC_DIAGNOSTIC',mfe=str(mfe[0]),mae=str(mae[0]),
                               mfe_hour_ms=mfe[1],mae_hour_ms=mae[1],bars=12))
        except (ValueError,KeyError,ArithmeticError,TypeError) as error:
            result.append(dict(out,path_quality='UNKNOWN',reason=str(error)))
    return result


def summarize(records):
    groups={}
    keys=sorted({(r['symbol'],r['session']) for r in records})
    for symbol,session in keys:
        sample=[r for r in records if r['symbol']==symbol and r['session']==session]
        valid=[r for r in sample if r['path_quality'] in ('TRADE_OHLC_DIAGNOSTIC','FLAT')]
        def dist(key):
            values=sorted(D(r[key]) for r in valid)
            if not values:return None
            return dict(mean=str(sum(values,D(0))/len(values)),median=str((values[(len(values)-1)//2]+values[len(values)//2])/2),
                        maximum=str(values[-1]))
        groups[symbol+':'+session]=dict(scheduled=len(sample),observed=len(valid),mfe=dist('mfe'),mae=dist('mae'))
    return groups
