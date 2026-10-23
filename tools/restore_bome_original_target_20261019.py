"""Restore the original target after failed operator close, without claiming SL health."""
from decimal import Decimal
import json
import os
from pathlib import Path
import time

ROOT=Path('/srv/ai-server/trading')
CID='95cc0e33e2246d3700e060423755c2f79a0cf7e5808478fdd2fe7990cd4e5d00'


def main():
    assert os.readlink('/proc/self/ns/mnt')=='mnt:[4026532620]'
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.successor_writer_namespace import singleton_owner
    stat=Path('/tmp/successor-v4-consumer-v2.lock').stat()
    pid=singleton_owner(Path('/proc/locks').read_text(),(os.major(stat.st_dev),os.minor(stat.st_dev),stat.st_ino))
    assert b'execution_layer_v4.successor_demo_consumer_v2' in Path(f'/proc/{pid}/cmdline').read_bytes()
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    folder=ROOT/'backups/bome_original_target_restored_20261019_v1';folder.mkdir(exist_ok=False)
    client=DemoTransport(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    state=dict(actions=[],reads=[],operator_authorized=True,stop_verified=False)
    def save():atomic(folder/'proof.json',state)
    def get(label,path,params):
        reply=client.demo_get(path,params);state['reads'].append(dict(label=label,response=reply,at_ms=int(time.time()*1000)));save()
        return reply
    with maintenance_lock():
        ledger=SuccessorReservations(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')
        owner=next(r for r in ledger.active() if r['candidate_id']==CID)
        assert owner['entry_order']['orderId']==227296804 and owner['emergency_exit_attempted'] and owner.get('execution_incident')
        pos=get('position','/fapi/v3/positionRisk',dict(symbol='BOMEUSDT'));assert pos.get('ok')
        row=next(p for p in pos['data'] if p['symbol']=='BOMEUSDT' and p['positionSide']=='BOTH')
        assert Decimal(row['positionAmt'])==162919 and Decimal(row['entryPrice'])==Decimal('.0006123')
        assert Decimal(row['markPrice'])<Decimal('.0006236')
        target=get('prior_target','/fapi/v1/algoOrder',dict(algoId=1000000246873679));assert target.get('ok')
        assert target['data']['algoStatus']=='CANCELED'
        identity='op_bome_restore_tp_227296804_1'
        prior=get('new_identity','/fapi/v1/algoOrder',dict(clientAlgoId=identity))
        assert prior.get('ok') is False and prior.get('error',{}).get('code')==-2013
        req=dict(symbol='BOMEUSDT',side='SELL',positionSide='BOTH',type='TAKE_PROFIT_MARKET',
            quantity='162919',reduceOnly='true',triggerPrice='0.0006236',workingType='MARK_PRICE',clientAlgoId=identity)
        action=dict(request=req,claimed_at_ms=int(time.time()*1000),response=None)
        state['actions'].append(action);save();action['response']=client.submit_algo_order(req);save()
        reply=get('restored_exact','/fapi/v1/algoOrder',dict(clientAlgoId=identity));assert reply.get('ok')
        target=reply['data'];assert target['clientAlgoId']==identity and target['symbol']=='BOMEUSDT' and target['reduceOnly'] is True
        with ledger._transaction() as db:
            raw=db.execute("SELECT state,payload FROM reservations WHERE candidate=?",(CID,)).fetchone()
            assert raw['state']=='FILLED';payload=json.loads(raw['payload'])
            history={r['algoId']:r for r in payload.get('protection_history',[])+payload.get('verified_protection',[])}
            history[target['algoId']]=target;assert len(history)<=64
            payload['protection_history']=list(history.values())
            db.execute('UPDATE reservations SET payload=? WHERE candidate=?',(json.dumps(payload,sort_keys=True),CID))
        state['original_target_restored']=target;state['bracket_verified']=False;save()
    print(json.dumps(dict(folder=str(folder),target=target,stop_verified=False)))


if __name__=='__main__':main()
