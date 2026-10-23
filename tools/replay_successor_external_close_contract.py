"""Cold GET-only replay of confirmed ENA incident against staged generic contract."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime,timezone
import importlib.util,json,time,hashlib
from pathlib import Path

ROOT=Path('/srv/ai-server/trading');STAGE=Path('/tmp/external_close_stage')

def main():
    spec=importlib.util.spec_from_file_location('external_contract',STAGE/'successor_external_close_v2.py')
    contract=importlib.util.module_from_spec(spec);spec.loader.exec_module(contract)
    from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway,data
    gateway=DemoGateway(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    request=gateway.client._request;calls=[]
    def read_only(method,base,path,*a,**kw):
        if method!='GET' or base!='https://demo-fapi.binance.com':raise ValueError('cold_demo_get_only')
        calls.append(path);return request(method,base,path,*a,**kw)
    gateway.client._request=read_only
    old=json.loads((ROOT/'backups/successor_ena_manual_close_20261008T223436Z/before.json').read_text())
    owner=deepcopy(old['owner']);owner['plan_hash']=old['plan_hash']
    symbol=owner['symbol'];eid=owner['entry_order']['orderId'];xid=520256654
    entry=data(gateway.client.demo_get('/fapi/v1/order',dict(symbol=symbol,orderId=eid)))
    exit_order=data(gateway.client.demo_get('/fapi/v1/order',dict(symbol=symbol,orderId=xid)))
    owned=gateway.owned_exit_evidence(owner)
    at=int(time.time()*1000)
    reads={
        'positions':('/fapi/v2/positionRisk',dict(symbol=symbol)),
        'trades':('/fapi/v1/userTrades',dict(symbol=symbol,startTime=entry['time'],endTime=at,limit=1000)),
        'normal':('/fapi/v1/openOrders',dict(symbol=symbol)),
        'algos':('/fapi/v1/openAlgoOrders',dict(symbol=symbol)),
    }
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs={k:pool.submit(gateway.client.demo_get,path,params) for k,(path,params) in reads.items()}
            results={k:data(job.result(timeout=9)) for k,job in jobs.items()}
        matches=[p for p in results['positions'] if p['symbol']==symbol and p['positionSide']=='BOTH']
        if len(matches)!=1:raise ValueError('exact_authenticated_position_required')
        algos=results['algos'];algos=algos['orders'] if isinstance(algos,dict) else algos
        args=dict(reservation=owner,state=old['state'],entry=entry,exit_order=exit_order,
            position=matches[0],trades=results['trades'],normal_orders=results['normal'],algo_orders=algos,
            owned_exit_ids=owned['owned_order_ids'],observed_at_ms=at,now_ms=int(time.time()*1000),
            window_start_ms=entry['time'],window_end_ms=at)
        result=contract.validate_external_close(**args)
        proof=dict(at_utc=datetime.now(timezone.utc).isoformat(),
            evidence_type='HISTORICAL_INCIDENT_FRESH_SIGNED_READ_REPLAY_NOT_AUTO_RECOVERY',
            contract_sha256=hashlib.sha256((STAGE/'successor_external_close_v2.py').read_bytes()).hexdigest(),
            result=result,inputs=args,exchange_gets=len(calls),exchange_writes=0,ledger_writes=0,
            current_closed_record_unchanged=True,canonical_code_changed=False)
        target=ROOT/'research_lab/reports'/('successor_external_contract_replay_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
        target.write_text(json.dumps(proof,indent=2)+'\n')
        print(json.dumps(dict(report=str(target),result=result,exchange_gets=len(calls),
            exchange_writes=0,ledger_writes=0,canonical_code_changed=False)),flush=True)
    finally:gateway.pool.shutdown(wait=True)

if __name__=='__main__':main()
