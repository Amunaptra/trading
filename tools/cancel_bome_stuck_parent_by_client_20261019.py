"""One exact old-parent cancel, only while authenticated replacement SL+TP live."""
from decimal import Decimal
import json
import os
from pathlib import Path
import time

ROOT=Path('/srv/ai-server/trading')


def main():
    assert os.readlink('/proc/self/ns/mnt')=='mnt:[4026532620]'
    from tools.successor_writer_namespace import singleton_owner
    stat=Path('/tmp/successor-v4-consumer-v2.lock').stat()
    pid=singleton_owner(Path('/proc/locks').read_text(),(os.major(stat.st_dev),os.minor(stat.st_dev),stat.st_ino))
    assert b'execution_layer_v4.successor_demo_consumer_v2' in Path(f'/proc/{pid}/cmdline').read_bytes()
    from tools.repair_successor_velvet_incident import maintenance_lock
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    folder=ROOT/'backups/bome_cancel_by_client_20261019_v1';folder.mkdir(exist_ok=False)
    state=dict(reads=[],actions=[],operator_authorized=True)
    def save():atomic(folder/'proof.json',state)
    client=DemoTransport(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    def get(label,path,params):
        reply=client.demo_get(path,params);state['reads'].append(dict(label=label,response=reply,at_ms=int(time.time()*1000)));save()
        assert reply.get('ok'), label
        return reply['data']
    with maintenance_lock():
        position=get('position','/fapi/v3/positionRisk',dict(symbol='BOMEUSDT'))
        pos=next(p for p in position if p['positionSide']=='BOTH')
        assert Decimal(pos['positionAmt'])==162919 and Decimal(pos['entryPrice'])==Decimal('.0006123')
        for kind,identity in [('STOP_MARKET',1000000246915621),('TAKE_PROFIT_MARKET',1000000246873679)]:
            row=get('replacement_'+kind,'/fapi/v1/algoOrder',dict(algoId=identity))
            assert row['symbol']=='BOMEUSDT' and row['side']=='SELL' and row['positionSide']=='BOTH'
            assert row['orderType']==kind and row['algoStatus']=='NEW' and row['reduceOnly'] is True
            assert Decimal(row['quantity'])==162919 and row['workingType']=='MARK_PRICE'
            if kind=='STOP_MARKET':assert Decimal(pos['markPrice'])>Decimal(row['triggerPrice'])
        old=get('original_exact','/fapi/v1/algoOrder',dict(clientAlgoId='v4stop_BOMEUSDT_e69a4d562059'))
        assert old['algoId']==1000000246666931 and old['symbol']=='BOMEUSDT' and old['reduceOnly'] is True
        if old['algoStatus'] not in ('CANCELED','EXPIRED','REJECTED','FINISHED'):
            assert old['algoStatus']=='TRIGGERING' and not old['actualOrderId']
            action=dict(kind='DELETE_EXACT_CLIENT_ALGO',client_id=old['clientAlgoId'],claimed_at_ms=int(time.time()*1000),response=None)
            state['actions'].append(action);save()
            action['response']=client.cancel_algo_order(symbol='BOMEUSDT',client_algo_id=old['clientAlgoId']);save()
        for _ in range(3):
            final=get('original_after','/fapi/v1/algoOrder',dict(algoId=old['algoId']))
            if final['algoStatus'] in ('CANCELED','EXPIRED','REJECTED','FINISHED'):break
            time.sleep(.5)
        state['original_terminal']=final['algoStatus'] in ('CANCELED','EXPIRED','REJECTED','FINISHED')
        state['original_final']=final;save()
    print(json.dumps(dict(folder=str(folder),terminal=state['original_terminal'],actions=state['actions'])))


if __name__=='__main__':main()
