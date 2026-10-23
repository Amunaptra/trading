"""One fixed-window Demo page1/page2 canary. No journal/order mutation."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import time
from execution_layer_v4.src.binance_client import BinanceClient


def main():
    root=Path('/srv/ai-server/trading')
    settings=json.loads((root/'execution_layer_v4/config/settings.json').read_text())
    if settings.get('environment')!='binance_futures_demo' or settings.get('base_url')!='https://demo-fapi.binance.com':
        raise ValueError('demo_only')
    receipt=json.loads((root/'research_lab/runtime/successor_funding/latest.json').read_text())
    start=receipt['window_start_ms'];end=receipt['window_end_ms']
    if not 0<=int(time.time()*1000)-end<=900000:raise ValueError('fresh_canary_window_required')
    client=BinanceClient(dict(settings,private_get_retry={'attempts':1}))
    proof=dict(status='READ_FAILED',exchange_requests=0,exchange_writes=0,journal_writes=0,
               start_ms=start,end_ms=end)
    try:
        results=[]
        for page in (1,2):
            proof['exchange_requests']+=1
            result=client.signed_get('/fapi/v1/income',dict(incomeType='FUNDING_FEE',
                startTime=start,endTime=end,page=page,limit=1000))
            if result.get('ok') is not True or not isinstance(result.get('data'),list):
                raise ValueError('income_page_unavailable')
            rows=result['data']
            if len(rows)>1000:raise ValueError('page_exceeds_limit')
            for row in rows:
                if (type(row.get('tranId')) is not int or row['tranId']<=0
                        or type(row.get('time')) is not int or not start<=row['time']<=end
                        or row.get('incomeType')!='FUNDING_FEE' or row.get('asset')!='USDT'):
                    raise ValueError('page_identity_invalid')
            results.append(rows)
        if len(results[0])==1000:raise ValueError('short_first_page_witness_required')
        if results[1]:raise ValueError('page_two_not_empty_after_short_page_one')
        proof.update(status='SHORT_PAGE_ONE_EMPTY_PAGE_TWO_VERIFIED',
            page_row_counts=[len(r) for r in results],
            response_sha256=[hashlib.sha256(json.dumps(r,sort_keys=True).encode()).hexdigest() for r in results])
    except Exception as exc:
        proof['error_type']=type(exc).__name__
    path=root/'research_lab/reports'/('successor_income_page_semantics_'+
        datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps(dict(report=str(path),**proof)))
    if proof['status']!='SHORT_PAGE_ONE_EMPTY_PAGE_TWO_VERIFIED':raise SystemExit(1)


if __name__=='__main__':main()
