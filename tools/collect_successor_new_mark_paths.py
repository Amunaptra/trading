"""Explicit-cohort bounded anonymous Demo MARK audit, no authenticated request/order."""
import argparse,json,hashlib
from datetime import datetime
from pathlib import Path
import requests
from execution_layer_v4.src.successor_demo_dns_v2 import DemoDNSAdapter,DemoResolver
from tools.collect_successor_demo_mark_paths import validate_bars


def main():
    p=argparse.ArgumentParser();p.add_argument('--cohort',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--symbols',nargs='+',default=['AEROUSDT','KAIAUSDT'])
    a=p.parse_args();raw=a.cohort.read_bytes();cohort=json.loads(raw)
    if a.output.exists():raise ValueError('immutable_output_exists')
    if not 1<=len(a.symbols)<=2 or len(set(a.symbols))!=len(a.symbols):raise ValueError('explicit_symbol_bound')
    selected=[r for r in cohort['rows'] if r['symbol'] in a.symbols]
    if len(selected)!=len(a.symbols) or {r['symbol'] for r in selected}!=set(a.symbols):raise ValueError('exact_declared_cases_required')
    session=requests.Session();session.trust_env=False
    base='https://demo-fapi.binance.com';session.mount(base+'/',DemoDNSAdapter(DemoResolver()))
    rows=[];calls=0
    try:
        for r in selected:
            owner=cohort['owners'][r['successor_candidate_id']];signal=owner['signal_plan']
            entry=int(datetime.fromisoformat(r['opened_at']).timestamp()*1000)
            exit=int(datetime.fromisoformat(r['closed_at']).timestamp()*1000)
            if not 0<exit-entry<=3*3600000:raise ValueError('case_lifecycle_bound')
            start=entry//60000*60000-5*60000;end=(exit//60000+1)*60000-1;count=(end-start+1)//60000
            if not 1<=count<=200:raise ValueError('request_bound')
            params=dict(symbol=r['symbol'],interval='1m',startTime=start,endTime=end,limit=count)
            record=dict(candidate=r['successor_candidate_id'],symbol=r['symbol'],side=r['side'],outcome=r['outcome'],net=r['net_pnl_usdt'],
                        entry_ms=entry,exit_ms=exit,actual_entry=r['entry_price'],original_stop=signal['stop_price'],
                        target=signal['target_price'],qty=r['qty'],interval_ms=60000,params=params,market_environment='binance_futures_demo')
            calls+=1
            response=session.get(base+'/fapi/v1/markPriceKlines',params=params,timeout=(3,8),allow_redirects=False)
            record['http_status']=response.status_code
            if response.status_code in (418,429):
                record.update(ok=False,error='RATE_LIMIT_NO_RETRY');rows.append(record);break
            if response.status_code!=200:
                record.update(ok=False,error='HTTP_NOT_OK');rows.append(record);continue
            bars=validate_bars(response.json(),start,end,60000)
            record.update(ok=True,bars=bars,complete_grid=[b['open_time'] for b in bars]==list(range(start,end+1,60000)))
            rows.append(record)
    finally:session.close()
    result=dict(rows=rows,cohort_sha256=hashlib.sha256(raw).hexdigest(),runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                requests=calls,signed_requests=0,exchange_writes=0,financial_writes=0,
                declared_symbols=a.symbols,
                role='MARK_PRICE_BARS_NOT_INTRABAR_ORDER_OR_AUTHENTICATED_FILL')
    with a.output.open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(requests=calls,rows=len(rows),ok=sum(r.get('ok',False) for r in rows),complete=sum(r.get('complete_grid',False) for r in rows))))


if __name__=='__main__':main()
