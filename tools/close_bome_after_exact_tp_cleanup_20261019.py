"""Scoped authorized close after terminal exact TP cancellation; never reverses."""
from decimal import Decimal
import json
import os
from pathlib import Path
import time

ROOT=Path('/srv/ai-server/trading')
CLIENT='op_bome_tpclean_227296804_1'


def main():
    assert os.readlink('/proc/self/ns/mnt')=='mnt:[4026532620]'
    from tools.successor_writer_namespace import singleton_owner
    stat=Path('/tmp/successor-v4-consumer-v2.lock').stat()
    pid=singleton_owner(Path('/proc/locks').read_text(),(os.major(stat.st_dev),os.minor(stat.st_dev),stat.st_ino))
    assert b'execution_layer_v4.successor_demo_consumer_v2' in Path(f'/proc/{pid}/cmdline').read_bytes()
    from tools.repair_successor_velvet_incident import maintenance_lock
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    folder=ROOT/'backups/bome_exact_tp_cleanup_close_20261019_v1'
    import sys
    if '--resume' in sys.argv:
        state=json.loads((folder/'proof.json').read_text())
        assert state['entry_order_id']==227296804
    else:
        folder.mkdir(exist_ok=False)
        state=dict(operator_authorized=True,actions=[],reads=[],entry_order_id=227296804,
            natural_strategy_sample=False,ledger_claim_reset=False)
    def save():atomic(folder/'proof.json',state)
    client=DemoTransport(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    def get(label,path,params):
        reply=client.demo_get(path,params);state['reads'].append(dict(label=label,at_ms=int(time.time()*1000),response=reply));save()
        return reply
    def position():
        reply=get('position','/fapi/v3/positionRisk',dict(symbol='BOMEUSDT'));assert reply.get('ok')
        row=next(p for p in reply['data'] if p['symbol']=='BOMEUSDT' and p['positionSide']=='BOTH')
        assert Decimal(row['positionAmt']) in (Decimal(0),Decimal(162919))
        if Decimal(row['positionAmt']):assert Decimal(row['entryPrice'])==Decimal('.0006123')
        return row
    with maintenance_lock():
        mode=get('mode','/fapi/v1/positionSide/dual',{});assert mode.get('ok') and mode['data']['dualSidePosition'] is False
        p=position()
        for identity,cid in [(1000000246873679,'v4tp1_BOMEUSDT_e69a4d562059'),
                             (1000000246939931,'op_bome_closeall_tp_227296804_1')]:
            reply=get('exact_tp','/fapi/v1/algoOrder',dict(algoId=identity));assert reply.get('ok')
            row=reply['data']
            assert row['symbol']=='BOMEUSDT' and row['side']=='SELL' and row['positionSide']=='BOTH'
            assert row['algoId']==identity and row['clientAlgoId']==cid and row['reduceOnly'] is True
            assert row['orderType']=='TAKE_PROFIT_MARKET'
            if row['algoStatus']=='NEW':
                prior=[a for a in state['actions'] if a.get('algoId')==identity and a['kind']=='EXACT_TP_CANCEL']
                if not prior:
                    action=dict(kind='EXACT_TP_CANCEL',algoId=identity,claimed_at_ms=int(time.time()*1000),response=None)
                    state['actions'].append(action);save()
                    action['response']=client.cancel_algo_order(symbol='BOMEUSDT',algo_id=identity);save()
                for _ in range(8):
                    reply=get('terminal_tp','/fapi/v1/algoOrder',dict(algoId=identity));assert reply.get('ok');row=reply['data']
                    if row['algoStatus']!='NEW':break
                    time.sleep(.5)
            assert row['algoStatus'] in ('CANCELED','EXPIRED','REJECTED','FINISHED')
            actual=row.get('actualOrderId')
            if actual:
                child=get('tp_child','/fapi/v1/order',dict(symbol='BOMEUSDT',orderId=actual))
                assert child.get('ok') and child['data']['status'] in ('FILLED','CANCELED','EXPIRED','EXPIRED_IN_MATCH')
        p=position()
        if Decimal(p['positionAmt']):
            assert not any(a['kind']=='OPERATOR_REDUCE_ONLY_CLOSE_AFTER_EXACT_TP_TERMINAL' for a in state['actions']), 'claimed_close_must_not_be_retried'
            normal=get('normal_orders','/fapi/v1/openOrders',dict(symbol='BOMEUSDT'));assert normal.get('ok') and normal['data']==[]
            for cid in ('sv2exit_227296804','op_bome_pending_227296804_1',CLIENT):
                reply=get('exact_exit_not_found','/fapi/v1/order',dict(symbol='BOMEUSDT',origClientOrderId=cid))
                assert reply.get('ok') is False and reply.get('error',{}).get('code')==-2013
            p=position();assert Decimal(p['positionAmt'])==162919
            req=dict(symbol='BOMEUSDT',side='SELL',positionSide='BOTH',type='MARKET',reduceOnly='true',
                quantity='162919',newClientOrderId=CLIENT,newOrderRespType='RESULT')
            action=dict(kind='OPERATOR_REDUCE_ONLY_CLOSE_AFTER_EXACT_TP_TERMINAL',request=req,
                claimed_at_ms=int(time.time()*1000),response=None)
            state['actions'].append(action);save()
            action['response']=client.signed_post('/fapi/v1/order',req);save()
            get('operator_exit','/fapi/v1/order',dict(symbol='BOMEUSDT',origClientOrderId=CLIENT))
        state['final_position']=position();state['flat_verified']=Decimal(state['final_position']['positionAmt'])==0;save()
    print(json.dumps(dict(folder=str(folder),flat_verified=state['flat_verified'],actions=state['actions'],position=state['final_position'])))


if __name__=='__main__':main()
