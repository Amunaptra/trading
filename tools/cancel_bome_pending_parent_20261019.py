"""Exact unexecutable TRIGGERING parent cancel by client ID; no new exposure."""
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
    folder=ROOT/'backups/bome_pending_parent_client_cancel_20261019_v1';folder.mkdir(exist_ok=False)
    state=dict(reads=[],actions=[],operator_authorized=True,
        guard='only_original_stuck_triggering_without_child; no working stop removed')
    def save():atomic(folder/'proof.json',state)
    client=DemoTransport(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    def get(label,path,params):
        reply=client.demo_get(path,params);state['reads'].append(dict(label=label,response=reply,at_ms=int(time.time()*1000)));save()
        assert reply.get('ok'), label
        return reply['data']
    with maintenance_lock():
        positions=get('position','/fapi/v3/positionRisk',dict(symbol='BOMEUSDT'))
        pos=next(p for p in positions if p['symbol']=='BOMEUSDT' and p['positionSide']=='BOTH')
        assert Decimal(pos['positionAmt'])==162919 and Decimal(pos['entryPrice'])==Decimal('.0006123')
        row=get('original_exact','/fapi/v1/algoOrder',dict(clientAlgoId='v4stop_BOMEUSDT_e69a4d562059'))
        assert row['algoId']==1000000246666931 and row['symbol']=='BOMEUSDT' and row['side']=='SELL'
        assert row['reduceOnly'] is True and row['algoStatus']=='TRIGGERING' and not row['actualOrderId']
        action=dict(kind='DELETE_ORIGINAL_BY_CLIENT_ID',claimed_at_ms=int(time.time()*1000),response=None)
        state['actions'].append(action);save()
        action['response']=client.cancel_algo_order(symbol='BOMEUSDT',client_algo_id=row['clientAlgoId']);save()
        state['final']=get('original_after','/fapi/v1/algoOrder',dict(algoId=row['algoId']))
        state['position_after']=get('position_after','/fapi/v3/positionRisk',dict(symbol='BOMEUSDT'));save()
    print(json.dumps(state))


if __name__=='__main__':main()
