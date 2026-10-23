"""Replay actual authenticated incident payloads through REAL protection code.

Only network transport is simulated; isolated temp ledger; NO exchange writes.
"""
import json
from pathlib import Path
import sqlite3
import tempfile
from decimal import Decimal
from execution_layer_v4.src.successor_dispatch_v2 import DemoDispatcher
from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway

ROOT=Path('/srv/ai-server/trading')

class RecordedTransport:
    def __init__(self,tick):self.algos=[];self.tick=Decimal(tick)
    def open_algo_orders(self,symbol):return dict(ok=True,data=self.algos)
    def submit_algo_order(self,request):
        assert Decimal(str(request['triggerPrice']))%self.tick==0, 'INVALID_EXCHANGE_TRIGGER_PRECISION'
        row=dict(request,orderType=request['type'],algoStatus='NEW',algoId=len(self.algos)+1)
        self.algos.append(row)
        return dict(ok=True,data=row)

def main():
    outcomes=[]
    with sqlite3.connect('file:'+str(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')+'?mode=ro',uri=True) as db:
        for symbol,proof_name in (('VELVETUSDT','successor_velvet_incident_exchange.json'),('BRUSDT','successor_br_incident_recovery.json')):
            proof=json.loads((ROOT/'research_lab/reports'/proof_name).read_text())
            order=proof['lookup']['order'] if symbol=='VELVETUSDT' else proof['entry_order']
            # The newest row may be a later synthetic test. Select the exact
            # incident candidate from its authenticated client order ID.
            rows=db.execute('SELECT payload FROM reservations WHERE symbol=?',(symbol,)).fetchall()
            matches=[json.loads(row[0]) for row in rows if json.loads(row[0])['binding']['entry_request']['newClientOrderId']==order['clientOrderId']]
            if len(matches)!=1:raise ValueError('exact_incident_reservation_required')
            payload=matches[0]
            position=proof['position'] if symbol=='VELVETUSDT' else proof['position_before']
            with tempfile.TemporaryDirectory() as folder:
                ledger=SuccessorReservations(Path(folder)/'ledger.sqlite3')
                initial={k:v for k,v in payload.items() if k not in ('intent','entry_order','verified_protection','exit_order','emergency_exit_attempted')}
                with ledger._transaction() as test_db:
                    test_db.execute('INSERT INTO reservations VALUES(?,?,?,?,?,?)',(payload['candidate_id'],payload['signal_plan_hash'],symbol,'SUBMITTING',payload['expires_at_ms'],json.dumps(initial)))
                tick='0.00001'
                gateway=DemoGateway.__new__(DemoGateway);gateway.settings={};gateway.client=RecordedTransport(tick)
                gateway.symbol_ticks={symbol:tick}
                gateway.lookup=lambda request:dict(status='FOUND',order=order)
                gateway.position=lambda name:position
                gateway.submit_entry=lambda request:(_ for _ in ()).throw(AssertionError('ENTRY_RESUBMIT_FORBIDDEN'))
                gateway.emergency_close=lambda *args,**kwargs:(_ for _ in ()).throw(AssertionError('UNEXPECTED_PROTECTION_FAILURE'))
                dispatcher=DemoDispatcher(ledger,gateway,Path(folder)/'intents.jsonl',lambda:payload['submitted_at_ms'])
                result=dispatcher.recover(ledger.active()[0])
                second=dispatcher.recover(ledger.active()[0])
                assert result['status']==second['status']=='PROTECTED_OPEN'
                assert len(gateway.client.algos)==2
                assert len((Path(folder)/'intents.jsonl').read_text().splitlines())==1
                outcomes.append(dict(symbol=symbol,result=result,protection=gateway.client.algos,
                    repeat_did_not_duplicate=True,exchange_writes=0))
    report=dict(status='ACTUAL_INCIDENT_PAYLOAD_REPLAY_PASSED',outcomes=outcomes)
    (ROOT/'research_lab/reports/successor_actual_fill_replay.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
