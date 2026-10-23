"""One explicit NAS-image anonymous Demo GET after terminal local CLI failure."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path('/srv/ai-server/trading')
sys.path.insert(0,str(ROOT))
import requests
from execution_layer_v4.src.successor_demo_dns_v2 import DemoDNSAdapter,DemoResolver

STAGE=Path('/tmp/successor_public_mark_basis_20261017')


def main():
    output=STAGE/'a_demo_mark_transport_v2.json'
    if output.exists():raise ValueError('immutable_output_exists_no_retry')
    raw=(ROOT/'data_lake/research/successor_post_clock_epoch_20261017_v1/capture_v1.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!='0fae1969808df0c6528e84355f402bf2d646fe3a539cd55611f5f81892f92de3':raise ValueError('epoch_pin')
    rows=[r for r in json.loads(raw)['owners'] if r['canonical']['symbol']=='AUSDT']
    if len(rows)!=1:raise ValueError('one_declared_A')
    failed=json.loads((STAGE/'a_demo_mark_observations_v1.json').read_text())
    if failed['ok'] is not False or failed['returncode']!=1:raise ValueError('terminal_prior_transport_required')
    owner=rows[0]['owner'];entry=owner['entry_order']['time']
    exits=owner.get('exit_orders') or [owner['exit_order']];finish=max(o['time'] for o in exits)
    start=entry//60000*60000;end=(finish//60000+1)*60000-1
    args=failed['cli_arguments']
    expected=['request','GET','https://demo-fapi.binance.com/fapi/v1/markPriceKlines','--symbol','AUSDT',
              '--interval','1m','--startTime',str(start),'--endTime',str(end),'--limit','100']
    if args!=expected or failed['candidate']!=rows[0]['candidate']:raise ValueError('same_exact_request')
    resolver=DemoResolver();session=requests.Session();session.trust_env=False
    base='https://demo-fapi.binance.com';session.mount(base+'/',DemoDNSAdapter(resolver))
    result=dict(candidate=rows[0]['candidate'],symbol='AUSDT',market_environment='binance_futures_demo',
                price_type='MARK_PRICE',start_ms=start,end_ms=end,logical_get_calls=1,signed_requests=0,
                exchange_writes=0,runtime_changes=0,financial_writes=0,ok=False,
                failed_cli_sha256=hashlib.sha256((STAGE/'a_demo_mark_observations_v1.json').read_bytes()).hexdigest(),
                runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                protocol_sha256=hashlib.sha256((STAGE/'AProtectiveMarkDiscrepancyTransportV2.md').read_bytes()).hexdigest())
    try:
        response=session.get(base+'/fapi/v1/markPriceKlines',params=dict(symbol='AUSDT',interval='1m',startTime=start,endTime=end,limit=100),
                             timeout=(3,8),allow_redirects=False)
        result['http_status']=response.status_code
        if response.status_code!=200:result['error']='HTTP_FAILED_NO_RETRY'
        else:
            raw=response.content
            if len(raw)>2*1024**2:raise ValueError('body_bound')
            bars=json.loads(raw)
            if not isinstance(bars,list) or len(bars)>100:raise ValueError('row_bound')
            result.update(ok=True,bars=bars,response_sha256=hashlib.sha256(raw).hexdigest())
    except (requests.RequestException,ValueError) as error:result['error']=type(error).__name__
    finally:session.close()
    result['dns_metrics']=resolver.metrics()
    with output.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='bars'}))


if __name__=='__main__':main()
