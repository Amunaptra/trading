"""One symbol-scoped official algo batch cancel; no exposure-increasing writes.

Official DELETE /fapi/v1/algoOpenOrders contract:
https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade
This operator-only adapter does NOT widen the production Demo transport allowlist.
"""
from decimal import Decimal
import json
import os
from pathlib import Path
import time

ROOT=Path('/srv/ai-server/trading')


def main():
    assert os.readlink('/proc/self/ns/mnt')=='mnt:[4026532620]'
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.successor_writer_namespace import singleton_owner
    stat=Path('/tmp/successor-v4-consumer-v2.lock').stat()
    pid=singleton_owner(Path('/proc/locks').read_text(),(os.major(stat.st_dev),os.minor(stat.st_dev),stat.st_ino))
    assert b'execution_layer_v4.successor_demo_consumer_v2' in Path(f'/proc/{pid}/cmdline').read_bytes()
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport,DEMO
    from execution_layer_v4.src.binance_client import BinanceClient
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    class ScopedCancel(DemoTransport):
        def _request(self,method,base,path,params=None,signed=False):
            if method=='DELETE' and path=='/fapi/v1/algoOpenOrders':
                assert base==DEMO and signed and params==dict(symbol='BOMEUSDT')
                return BinanceClient._request(self,method,base,path,params,signed=True)
            if method!='GET':raise RuntimeError('operator_cancel_only_no_close_or_entry')
            return super()._request(method,base,path,params,signed)
    client=ScopedCancel(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    folder=ROOT/'backups/bome_algo_batch_cancel_20261019_v1';folder.mkdir(exist_ok=False)
    state=dict(operator_authorized=True,reads=[],actions=[],new_closing_posts=0,production_allowlist_unchanged=True)
    def save():atomic(folder/'proof.json',state)
    def get(label,path,params):
        reply=client.demo_get(path,params);state['reads'].append(dict(label=label,response=reply,at_ms=int(time.time()*1000)));save()
        assert reply.get('ok'),label
        return reply['data']
    with maintenance_lock():
        position=get('position','/fapi/v3/positionRisk',dict(symbol='BOMEUSDT'))
        pos=next(p for p in position if p['symbol']=='BOMEUSDT' and p['positionSide']=='BOTH')
        assert Decimal(pos['positionAmt'])==162919 and Decimal(pos['entryPrice'])==Decimal('.0006123')
        assert get('normal_orders','/fapi/v1/openOrders',dict(symbol='BOMEUSDT'))==[]
        algos=get('open_algos','/fapi/v1/openAlgoOrders',dict(symbol='BOMEUSDT'))
        assert all(r['symbol']=='BOMEUSDT' and r['side']=='SELL' and r['reduceOnly'] is True and r['positionSide']=='BOTH' for r in algos)
        old=get('original_exact','/fapi/v1/algoOrder',dict(algoId=1000000246666931))
        assert old['clientAlgoId']=='v4stop_BOMEUSDT_e69a4d562059' and old['algoStatus']=='TRIGGERING' and not old['actualOrderId']
        action=dict(kind='DELETE_BOME_ALGO_OPEN_ORDERS',claimed_at_ms=int(time.time()*1000),response=None)
        state['actions'].append(action);save()
        action['response']=client.signed_delete('/fapi/v1/algoOpenOrders',dict(symbol='BOMEUSDT'));save()
        for _ in range(8):
            final=get('original_after','/fapi/v1/algoOrder',dict(algoId=old['algoId']))
            if final['algoStatus']!='TRIGGERING':break
            time.sleep(.5)
        state['original_final']=final
        state['open_algos_after']=get('open_algos_after','/fapi/v1/openAlgoOrders',dict(symbol='BOMEUSDT'))
        state['position_after']=get('position_after','/fapi/v3/positionRisk',dict(symbol='BOMEUSDT'));save()
    print(json.dumps({k:v for k,v in state.items() if k!='reads'}))


if __name__=='__main__':main()
