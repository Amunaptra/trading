"""Full native opportunity controls and causal OI, no fitted admission rule."""
from collections import Counter,defaultdict
from datetime import datetime,timezone,timedelta
from decimal import Decimal as D
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean
from tools.audit_successor_positioning_availability import read_prefixes,measure
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def summarize(rows):
    groups=defaultdict(list);cells=defaultdict(list)
    for r in rows:
        for status in ('ALL',r['structural']):groups[(r['side'],status,r['oi_sign'])].append(r)
        if r['oi']['state']=='MEASURED' and r['price_path']['quality']=='COMPLETE_CLOSED_PUBLIC_PATH':
            cells[(r['close_time'],r['side'],json.dumps(r['versions'],sort_keys=True))].append(r)
    summary=[]
    for (side,status,sign),rs in sorted(groups.items()):
        known=[r for r in rs if r['price_path']['quality']=='COMPLETE_CLOSED_PUBLIC_PATH']
        summary.append(dict(side=side,structural=status,oi_sign=sign,n=len(rs),price_known=len(known),
            price_unknown=len(rs)-len(known),mean_signed_fraction=fmean(float(r['price_path']['signed_fraction']) for r in known) if known else None))
    correlation=[]
    for side in ('long','short'):
        residual=[];used=0
        for key,rs in cells.items():
            if key[1]!=side or len(rs)<2:continue
            x=[float(r['oi']['oi_quantity_change_30m']) for r in rs];y=[float(r['price_path']['signed_fraction']) for r in rs]
            mx,my=fmean(x),fmean(y);residual.extend((a-mx,b-my) for a,b in zip(x,y));used+=1
        xy=sum(x*y for x,y in residual);xx=sum(x*x for x,y in residual);yy=sum(y*y for x,y in residual)
        correlation.append(dict(side=side,cells=used,observations=len(residual),within_cell_pearson=xy/math.sqrt(xx*yy) if xx>0 and yy>0 else None,
            state='DESCRIPTIVE' if xx>0 and yy>0 else 'NO_VARIATION_OR_NO_PAIRED_CELL',economic_validation=False))
    return dict(groups=summary,within_cell_correlation=correlation,oi_states=dict(Counter(r['oi']['state'] for r in rows)))


def join(controls,observations):
    rows=[];seen=set()
    for c in controls:
        key=(c['candidate_id'],json.dumps(c['versions'],sort_keys=True))
        if key in seen:raise ValueError('duplicate_original_control')
        seen.add(key)
        if c['side'] not in ('long','short') or c['original_geometry']['signal_close_time']!=c['close_time']:
            raise ValueError('original_control_clock')
        if c['original_geometry']['as_of_ms']<=c['close_time']:raise ValueError('original_source_receipt_clock')
        if c['path']['quality']=='COMPLETE_CLOSED_PUBLIC_PATH' and (c['path']['bars']!=24 or c['path']['end']!=c['close_time']+24*300000):
            raise ValueError('original_price_horizon')
        proxy=dict(candidate=c['candidate_id'],symbol=c['symbol'],side=c['side'],outcome='NOT_AN_EXECUTED_TRADE',
            pattern=dict(as_of_ms=c['original_geometry']['as_of_ms']),context=dict(receipt_cutoff_ms=None))
        oi=measure(proxy,observations.get(c['symbol'],[]));sign='UNKNOWN'
        if oi['state']=='MEASURED':
            delta=D(oi['oi_quantity_change_30m']);sign='BUILDUP' if delta>0 else 'CONTRACTION' if delta<0 else 'NO_CHANGE'
        rows.append(dict(candidate=c['candidate_id'],symbol=c['symbol'],side=c['side'],close_time=c['close_time'],versions=c['versions'],
            structural=c['structural'],market=c['market'],oi_sign=sign,oi=oi,price_path=c['path']))
    return dict(rows=rows,**summarize(rows))


def main():
    source=STAGE/'successor_selection_paths_20261011_v1.json';raw=source.read_bytes()
    if len(raw)>16*1024**2 or hashlib.sha256(raw).hexdigest()!='86a8d873a849c6da7ee1562bb345b1c3a488b34217f84518cfe9885266150379':raise ValueError('compact_source_pin')
    s=json.loads(raw);controls=s['rows']
    if len(controls)!=2286 or s['source_hashes']['inventory']!='de2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c':raise ValueError('original_scope')
    cutoffs=[c['original_geometry']['as_of_ms'] for c in controls]
    start=datetime.fromtimestamp((min(cutoffs)-3600000)/1000,timezone.utc).date();end=datetime.fromtimestamp(max(cutoffs)/1000,timezone.utc).date()
    days=tuple((start+timedelta(days=i)).isoformat() for i in range((end-start).days+1))
    obs,proof=read_prefixes(ROOT/'data_lake/market_state/binance_usdm/open_interest_5m',days,{c['symbol'] for c in controls},max_total_bytes=2*1024**3,closed_days=True)
    result=join(controls,obs)
    result.update(proof=proof,denominator=2286,source_sha256=hashlib.sha256(raw).hexdigest(),
        source_scope=s['scope'],original_price_path_hashes=s['source_hashes'],
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        actual_oi_reader_sha256=hashlib.sha256(Path(read_prefixes.__code__.co_filename).read_bytes()).hexdigest(),
        runtime_authority='NONE',economic_validation=False,exchange_requests=0,financial_writes=0,threshold_search=False)
    with (STAGE/'successor_positioning_controls_20261012_v1.json').open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','proof','original_price_path_hashes')}))


if __name__=='__main__':main()
