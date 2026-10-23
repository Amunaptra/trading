"""Approved BOME-only reset quarantine and resume others. Never fabricates exit cash."""
import argparse
from contextlib import closing
from datetime import datetime,timezone
from decimal import Decimal
import hashlib,json,os,shutil,signal,sqlite3,time
from pathlib import Path

ROOT=Path('/srv/ai-server/trading');STAGE=Path('/tmp/reset_quarantine_20261020')
RESET=ROOT/'backups/futures_demo_reset_20261019T210506Z'
CID='95cc0e33e2246d3700e060423755c2f79a0cf7e5808478fdd2fe7990cd4e5d00'
PLAN='e69a4d562059c6d70d099a5558f6328b9f2d73b7e81439269a5beb47b7b2b1f1'
CODE='execution_layer_v4/src/successor_reservations_v2.py'
AUTH='HUMAN_USER: Yalnız Futures Demo sıfırlamayı onaylıyorum; BOME işlem dışında; diğerleri devam etsin'
def ms():return int(time.time()*1000)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def validate_owner(state,owner):
    entry=owner.get('entry_order') or {}
    if (state!='FILLED' or owner.get('candidate_id')!=CID or owner.get('symbol')!='BOMEUSDT'
            or entry.get('orderId')!=227296804 or entry.get('symbol')!='BOMEUSDT' or entry.get('side')!='BUY'
            or entry.get('status')!='FILLED' or Decimal(entry['executedQty'])!=162919
            or Decimal(entry['avgPrice'])!=Decimal('.0006123') or entry.get('clientOrderId')!='csv2_'+CID[:30]
            or owner.get('intent',{}).get('plan_hash')!=PLAN or not owner.get('emergency_exit_attempted')
            or not owner.get('execution_incident') or owner.get('exit_order') or owner.get('exit_orders')):
        raise ValueError('exact_incident_owner_required')

def validate_flat(fact,now):
    if (fact.get('environment')!='binance_futures_demo' or fact.get('complete') is not True
            or fact.get('position_mode')!='ONE_WAY' or not 0<=now-fact['observed_at_ms']<=10000
            or fact.get('entry_orders')!=[] or fact.get('algo_orders')!=[]):
        raise ValueError('fresh_complete_flat_account_required')
    if not isinstance(fact.get('positions'),list):raise ValueError('positions_missing')
    for row in fact['positions']:
        qty=Decimal(row['positionAmt'])
        if not qty.is_finite() or qty!=0:raise ValueError('nonzero_account_position')
    exact=fact.get('exact_position') or {};old=fact.get('old_stop') or {}
    if (exact.get('symbol')!='BOMEUSDT' or exact.get('positionSide')!='BOTH'
            or Decimal(exact['positionAmt'])!=0 or old.get('algoId')!=1000000246666931
            or old.get('clientAlgoId')!='v4stop_BOMEUSDT_e69a4d562059'
            or old.get('symbol')!='BOMEUSDT' or old.get('algoStatus')!='TRIGGERING'
            or old.get('actualOrderId') not in ('',None)):
        raise ValueError('flat_symbol_and_unresolved_original_parent_required')

def archive(db,facts,now,operation):
    db.row_factory=sqlite3.Row;db.execute('PRAGMA synchronous=FULL');db.execute('BEGIN IMMEDIATE')
    try:
        row=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(CID,)).fetchone()
        if row is None:raise ValueError('owner_missing')
        owner=json.loads(row['payload'])
        if row['state']=='ACCOUNT_RESET_UNRESOLVED':
            if owner.get('account_reset',{}).get('operation_id')!=operation:raise ValueError('reset_operation_conflict')
            if not owner['account_reset'].get('symbol_quarantine_active'):raise ValueError('quarantine_not_retained')
            db.rollback();return dict(changed=False,state=row['state'])
        validate_owner(row['state'],owner)
        if len(facts)!=2 or facts[0]['observed_at_ms']>=facts[1]['observed_at_ms']:raise ValueError('two_distinct_flat_reads_required')
        for fact in facts:validate_flat(fact,now)
        active=[r[0] for r in db.execute("SELECT candidate FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED')")]
        if active!=[CID]:raise ValueError('other_active_owner_no_release')
        owner['account_reset']=dict(schema='SuccessorHumanDemoWalletResetV1',operation_id=operation,authorization=AUTH,
            archived_at_ms=now,backup=str(RESET),original_state='FILLED',account_flat_verified=True,
            exit_fill_verified=False,outcome='UNKNOWN_ACCOUNT_RESET',net_pnl_usdt=None,
            strategy_evaluation_eligible=False,symbol_quarantine_active=True,
            unresolved_protection_algo_ids=[1000000246666931],evidence=facts,exchange_writes=0)
        raw=json.dumps(owner,sort_keys=True,allow_nan=False)
        changed=db.execute("UPDATE reservations SET state='ACCOUNT_RESET_UNRESOLVED',payload=? WHERE candidate=? AND state='FILLED' AND payload=?",(raw,CID,row['payload'])).rowcount
        if changed!=1:raise ValueError('owner_compare_and_swap_failed')
        from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
        if not SuccessorReservations._reset_quarantine(db,'BOMEUSDT'):raise ValueError('durable_quarantine_missing')
        if SuccessorReservations._reset_quarantine(db,'ETHUSDT'):raise ValueError('quarantine_scope_expanded')
        db.commit()
        return dict(changed=True,state='ACCOUNT_RESET_UNRESOLVED',candidate=CID,operation_id=operation,
            owner_before_sha256=hashlib.sha256(row['payload'].encode()).hexdigest(),
            owner_after_sha256=hashlib.sha256(raw.encode()).hexdigest(),symbol_quarantine_active=True,
            net_pnl_usdt=None,exit_fill_verified=False,strategy_evaluation_eligible=False)
    except BaseException:
        if db.in_transaction:db.rollback()
        raise

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=('deploy','archive'));p.add_argument('--backup',type=Path);a=p.parse_args()
    assert os.readlink('/proc/self/ns/mnt')=='mnt:[4026532620]'
    from tools.repair_successor_velvet_incident import maintenance_lock
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    with maintenance_lock():
        status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
        assert 0<=ms()-status['generated_at_ms']<10000 and status['orders_enabled'] is False
        pid=status['demo_quotes']['price_evidence']['process_id']
        assert Path(f'/proc/{pid}/cmdline').read_bytes().decode().rstrip('\0').split('\0')==[
            'python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
        if a.action=='deploy':
            proof=json.loads((STAGE/'tests.json').read_text())
            assert proof['passed'] and proof['tests']==183 and proof['skips']==0 and proof['production_unchanged']
            assert sha(Path(__file__))==proof['reset_reconciler_sha256']
            assert sha(STAGE/'successor_reservations_v2.py')==proof['installed_candidate_sha256']
            assert all(sha(ROOT/r)==value for r,value in proof['before'].items())
            backup=ROOT/'backups'/('reset_quarantine_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));backup.mkdir()
            for rel in proof['before']:
                target=backup/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,target)
            shutil.copy2(STAGE/'tests.json',backup/'image_tests.json')
            shutil.copy2(STAGE/'tests.txt',backup/'tests.txt')
            source=(STAGE/'successor_reservations_v2.py').read_bytes();compile(source,str(ROOT/CODE),'exec')
            pending=(ROOT/CODE).with_suffix('.reset-quarantine-stage');pending.write_bytes(source);os.chmod(pending,0o644);pending.replace(ROOT/CODE)
            receipt=dict(backup=str(backup),before_hashes=proof['before'],installed_hashes={CODE:sha(ROOT/CODE)},
                tests=183,skips=0,old_consumer_pid=pid,old_consumer_epoch=status['counters']['started_at_ms'],
                operator_authorization=AUTH,strategy_policy_changed=False,financial_execution_repair=True,
                original_seal_unchanged=True,config_changed=False,installed=True)
            atomic(backup/'deployment.json',receipt);os.kill(pid,signal.SIGTERM)
            print(json.dumps(receipt));return
        backup=a.backup;assert backup and backup.resolve().parent==(ROOT/'backups').resolve()
        deployment=json.loads((backup/'deployment.json').read_text())
        assert sha(ROOT/CODE)==deployment['installed_hashes'][CODE] and pid!=deployment['old_consumer_pid']
        assert all(sha(ROOT/r)==value for r,value in deployment['before_hashes'].items() if '/config/' in r)
        assert sha(RESET/'after.json')=='926239fed5ee5822cf6ac91c16ae27a94c7f6785e2d09743e43d789b417036de'
        from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway,data
        gateway=DemoGateway(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
        original=gateway.client._request
        def readonly(method,*args,**kwargs):
            if method!='GET':raise RuntimeError('reconciliation_exchange_get_only')
            return original(method,*args,**kwargs)
        gateway.client._request=readonly
        try:
            facts=[]
            for _ in range(2):
                deadline=ms()+15000;account=gateway.account(deadline_ms=deadline)
                with gateway.client.read_deadline(deadline):
                    account.update(algo_orders=data(gateway.client.open_algo_orders()),
                        exact_position=gateway.position('BOMEUSDT'),
                        old_stop=data(gateway.client.demo_get('/fapi/v1/algoOrder',dict(algoId=1000000246666931))))
                account['observed_at_ms']=ms();validate_flat(account,ms());facts.append(account)
            atomic(backup/'prepared_reset_evidence.json',dict(facts=facts,authorization=AUTH,reset_backup=str(RESET)))
            path=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
            with closing(sqlite3.connect(path)) as source,closing(sqlite3.connect(backup/'reservations_BEFORE_ARCHIVE_EVIDENCE_ONLY.sqlite3')) as saved:source.backup(saved)
            with closing(sqlite3.connect(path,timeout=2,isolation_level=None)) as db:
                result=archive(db,facts,ms(),RESET.name)
            atomic(backup/'reset_reconciliation.json',dict(result,consumer_pid=pid,consumer_epoch_ms=status['counters']['started_at_ms']))
            print(json.dumps(dict(result,backup=str(backup),consumer_pid=pid,exchange_writes=0)))
        finally:gateway.pool.shutdown(wait=True)

if __name__=='__main__':main()
