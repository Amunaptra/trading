"""Ephemeral existing-container child, anonymous Demo-only MARK GETs."""
from datetime import datetime,timezone
import json
import math
import requests
from execution_layer_v4.src.successor_demo_dns_v2 import DemoDNSAdapter,DemoResolver


def main(cohort):
    if len(cohort['rows'])!=6 or len(cohort['owners'])!=6:raise ValueError('six_scope')
    base='https://demo-fapi.binance.com';session=requests.Session();session.trust_env=False
    session.mount(base+'/',DemoDNSAdapter(DemoResolver()));rows=[];calls=0
    try:
        for row in cohort['rows']:
            cid=row['successor_candidate_id'];o=cohort['owners'][cid]
            start_ms=int(o['entry_order']['updateTime']);end_ms=max(int(e['updateTime']) for e in o['exit_progress']['exit_orders'])
            start=start_ms//60000*60000-5*60000;end=(end_ms//60000+1)*60000-1;count=(end-start+1)//60000
            if not 0<end_ms-start_ms<=3*3600000 or not 1<=count<=200:raise ValueError('bar_count')
            r=dict(candidate=cid,symbol=row['symbol'],side=row['side'],outcome=row['outcome'],entry_ms=start_ms,exit_ms=end_ms,
                interval_ms=60000,params=dict(symbol=row['symbol'],interval='1m',startTime=start,endTime=end,limit=count),
                market_environment='binance_futures_demo',ok=False)
            calls+=1
            try:
                response=session.get(base+'/fapi/v1/markPriceKlines',params=r['params'],timeout=(3,8),allow_redirects=False)
                r['http_status']=response.status_code
                if response.status_code in (418,429):r['error']='RATE_LIMIT_STOP_NO_RETRY';rows.append(r);break
                if response.status_code!=200:r['error']='HTTP_NOT_OK';rows.append(r);continue
                raw=response.json()
                if not isinstance(raw,list) or len(raw)>200:raise ValueError('response_bound')
                bars=[]
                for b in raw:
                    if not isinstance(b,list) or len(b)<7 or type(b[0]) is not int or type(b[6]) is not int:raise ValueError('bar_shape')
                    if not start<=b[0]<=end or b[0]%60000 or b[6]!=b[0]+59999:raise ValueError('bar_clock')
                    op,hi,lo,cl=map(float,b[1:5])
                    if not all(math.isfinite(v) and v>0 for v in (op,hi,lo,cl)) or lo>min(op,cl) or hi<max(op,cl):raise ValueError('bar_geometry')
                    bars.append(dict(open_time=b[0],close_time=b[6],open=b[1],high=b[2],low=b[3],close=b[4]))
                if len({b['open_time'] for b in bars})!=len(bars):raise ValueError('duplicate_bar')
                bars.sort(key=lambda b:b['open_time'])
                r.update(ok=True,bars=bars,complete_grid=[b['open_time'] for b in bars]==list(range(start,end+1,60000)))
                rows.append(r)
            except requests.RequestException as exc:
                r['error']=type(exc).__name__;rows.append(r);break
    finally:session.close()
    print(json.dumps(dict(captured_at=datetime.now(timezone.utc).isoformat(),rows=rows,attempted_demo_gets=calls,
        signed_requests=0,exchange_writes=0,runtime_writes=0,scope='FROZEN_SIX_AFTER212_ANONYMOUS_MARK',
        role='ONE_MINUTE_MARK_NOT_SUBMINUTE_TRIGGER_OR_CONTRACT_FILL_PROOF')))
