"""Bounded live proof and exact incident evidence backfill; no exchange writes."""
import hashlib
import json
import os
from pathlib import Path
import time

ROOT=Path('/srv/ai-server/trading')
BACKUP=ROOT/'backups/successor_emergency_repair_20261019T170454Z'
CANDIDATE='95cc0e33e2246d3700e060423755c2f79a0cf7e5808478fdd2fe7990cd4e5d00'


def main():
    assert os.readlink('/proc/self/ns/mnt')=='mnt:[4026532620]'
    from tools.repair_successor_velvet_incident import maintenance_lock
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    class ReadOnly(DemoTransport):
        def _request(self,method,*args,**kwargs):
            if method!='GET':raise RuntimeError('verification_cannot_write_exchange')
            return super()._request(method,*args,**kwargs)
    client=ReadOnly(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    ledger=SuccessorReservations(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')
    deployment=json.loads((BACKUP/'deployment.json').read_text())
    state=dict(reads=[],exchange_writes=0,backup=str(BACKUP))
    def get(label,path,params):
        response=client.demo_get(path,params)
        state['reads'].append(dict(label=label,at_ms=int(time.time()*1000),response=response))
        atomic(BACKUP/'live_proof.json',state)
        return response
    with maintenance_lock():
        status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
        assert 0<=int(time.time()*1000)-status['generated_at_ms']<10000
        pid=status['demo_quotes']['price_evidence']['process_id']
        assert pid!=deployment['old_consumer_pid']
        assert Path(f'/proc/{pid}/cmdline').read_bytes().decode().rstrip('\0').split('\0')==[
            'python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
        for relative,expected in deployment['installed_hashes'].items():
            assert hashlib.sha256((ROOT/relative).read_bytes()).hexdigest()==expected
        for relative,expected in deployment['before_hashes'].items():
            if '/config/' in relative:assert hashlib.sha256((ROOT/relative).read_bytes()).hexdigest()==expected
        state.update(consumer_pid=pid,consumer_epoch_ms=status['counters']['started_at_ms'],
            status=status,source_hashes_verified=True,policy_unchanged=True)
        rows=[r for r in ledger.active() if r['candidate_id']==CANDIDATE]
        assert len(rows)==1 and rows[0]['entry_order']['orderId']==227296804
        original=Path('/tmp/bome_write_tail_20261019_v1.json')
        frozen=json.loads(original.read_text())
        assert frozen['chunk_sha256']=='f46039685ce16b5dec8690ee5c5df26c6e4de3eeb0f6ffa27a53bc1024912fe9'
        events=[e for e in frozen['matches'] if e.get('params',{}).get('newClientOrderId')=='sv2exit_227296804']
        assert len(events)==1
        event=events[0];assert event['created_at_ms']==1792422141217 and event['error']['code']==-2022
        # Repair missing durable reply using the already-frozen original event.
        ledger.save_emergency_result(candidate_id=CANDIDATE,result=dict(attempted=True,
            request=event['params'],attempted_at_ms=event['created_at_ms'],
            submit_response=dict(ok=event['ok'],http_status=event['http_status'],error=event['error'])))
        rescue=json.loads((ROOT/'backups/bome_close_all_rescue_20261019_v1/proof.json').read_text())
        history=[]
        identities=[(a['response']['data']['algoId'],a['request']['clientAlgoId']) for a in rescue['actions'] if a['response'].get('ok')]
        identities.extend([(1000000246915621,'v4stopfix_f1a3d35cd3844973eb'),
                           (1000000246873679,'v4tp1_BOMEUSDT_e69a4d562059')])
        for identity,client_id in identities:
            response=get('incident_parent','/fapi/v1/algoOrder',dict(algoId=identity))
            assert response.get('ok')
            row=response['data']
            assert row['algoId']==identity and row['clientAlgoId']==client_id and row['symbol']=='BOMEUSDT' and row['side']=='SELL'
            assert row['positionSide']=='BOTH' and row['reduceOnly'] is True
            history.append(row)
            if row.get('actualOrderId'):get('incident_child','/fapi/v1/order',dict(symbol='BOMEUSDT',orderId=row['actualOrderId']))
        # Retain authenticated operator-parent ownership, NOT a healthy bracket.
        with ledger._transaction() as db:
            record=db.execute("SELECT state,payload FROM reservations WHERE candidate=?",(CANDIDATE,)).fetchone()
            assert record['state']=='FILLED'
            owner=json.loads(record['payload']);assert owner['entry_order']['orderId']==227296804
            combined={int(r['algoId']):r for r in owner.get('protection_history',[])+owner.get('verified_protection',[])}
            for row in history:
                if row['algoId'] in combined:assert combined[row['algoId']]['clientAlgoId']==row['clientAlgoId']
                combined[row['algoId']]=row
            assert len(combined)<=64
            owner['protection_history']=list(combined.values())
            owner.setdefault('operator_close_all_rescue',dict(evidence='backups/bome_close_all_rescue_20261019_v1/proof.json',
                entry_order_id=227296804,engineering_incident=True,natural_strategy_sample=False))
            assert owner.get('execution_incident') and owner['emergency_exit_attempted']
            db.execute('UPDATE reservations SET payload=? WHERE candidate=?',(json.dumps(owner,sort_keys=True,allow_nan=False),CANDIDATE))
        state['original_receipt_retained']=owner['emergency_exit_transport']
        state['position']=get('position','/fapi/v3/positionRisk',dict(symbol='BOMEUSDT'))
        state['old_stop']=get('old_stop','/fapi/v1/algoOrder',dict(algoId=1000000246666931))
        state['proof_at_ms']=int(time.time()*1000);atomic(BACKUP/'live_proof.json',state)
    print(json.dumps({k:v for k,v in state.items() if k not in ('reads','status')}))


if __name__=='__main__':main()
