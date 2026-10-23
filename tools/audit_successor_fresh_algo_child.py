"""Six exact-owned exit Algo GETs inside existing manager; no order/fill mutation."""
from datetime import datetime,timezone
import json
from pathlib import Path


def main(cohort):
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport,DEMO
    if len(cohort['rows'])!=6:raise ValueError('six_scope')
    client=DemoTransport(json.loads((Path('/srv/ai-server/trading')/'execution_layer_v4/config/settings.json').read_bytes()))
    original=client._request;calls=[]
    def request(method,base,path,*args,**kwargs):
        if method!='GET' or base!=DEMO or path!='/fapi/v1/algoOrder' or len(calls)>=6:raise ValueError('signed_get_only_six')
        calls.append(path);return original(method,base,path,*args,**kwargs)
    client._request=request;rows=[]
    for r in cohort['rows']:
        cid=r['successor_candidate_id'];o=cohort['owners'][cid];exits=o['exit_progress']['exit_orders']
        if len(exits)!=1:raise ValueError('single_owned_exit')
        e=exits[0];response=client.demo_get('/fapi/v1/algoOrder',dict(clientAlgoId=e['clientOrderId']))
        result=dict(candidate=cid,symbol=r['symbol'],side=r['side'],outcome=r['outcome'],
            http_status=response.get('http_status'),ok=response.get('ok') is True,saved_exit=e)
        if result['ok']:
            algo=response['data'];result['algo']=algo
            result['exact_owned_child']=(algo.get('symbol')==r['symbol'] and algo.get('clientAlgoId')==e['clientOrderId']
                and str(algo.get('actualOrderId'))==str(e['orderId']) and algo.get('reduceOnly') in (True,'true'))
        rows.append(result)
        if response.get('http_status') in (418,429):break
    print(json.dumps(dict(captured_at=datetime.now(timezone.utc).isoformat(),rows=rows,signed_demo_gets=len(calls),
        exchange_writes=0,runtime_writes=0,current_exchange_inventory_verified=False)))
