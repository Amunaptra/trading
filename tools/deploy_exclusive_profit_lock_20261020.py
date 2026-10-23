"""Approved scoped Demo PL policy; existing lock, flat cutover, source rollback."""
from contextlib import closing
from datetime import datetime,timezone
import fcntl,hashlib,json,os,shutil,sqlite3,sys,time
from pathlib import Path
ROOT=Path('/srv/ai-server/trading');STAGE=Path('/tmp/exclusive_profit_lock_20261020')
BACKUP=ROOT/'backups/exclusive_profit_lock_20261020_v1'
PATHS=['execution_layer_v4/profit_lock_mirror_once.py','execution_layer_v4/config/settings.json']
sys.path[:0]=[str(ROOT),str(ROOT/'execution_layer_v4')];sys.dont_write_bytecode=True
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(path,value):path.write_text(json.dumps(value,indent=2,sort_keys=True))
def replace(source,target):
    pending=target.with_name(target.name+'.pl-cutover-pending')
    shutil.copy2(source,pending)
    with pending.open('rb') as f:os.fsync(f.fileno())
    os.replace(pending,target)
def main():
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    class ReadOnly(DemoTransport):
        def _request(self,method,*args,**kwargs):
            if method!='GET':raise RuntimeError('deployment_exchange_write_denied')
            return super()._request(method,*args,**kwargs)
    rollback='--rollback' in sys.argv
    test=json.loads(((BACKUP if rollback else STAGE)/'tests.json').read_text())
    assert test['passed'] and test['tests']==62 and not test['skips'] and test['production_unchanged']
    with open('/tmp/execution-layer-v4-write.lock','a') as lock:
        deadline=time.monotonic()+20
        while True:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);break
            except BlockingIOError:
                if time.monotonic()>deadline:raise RuntimeError('write_lock_busy_no_change')
                time.sleep(.1)
        runtime=ROOT/'execution_layer_v4/runtime'
        status=json.loads((runtime/'successor_demo_consumer_v2.json').read_text())
        assert 0<=int(time.time()*1000)-status['generated_at_ms']<10000
        assert status['state']=='ACTIVE_DEMO' and status['orders_enabled'] and status['active_reservations']==[]
        with closing(sqlite3.connect((runtime/'successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
            assert db.execute("SELECT count(*) FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED')").fetchone()[0]==0
        client=ReadOnly(json.loads((ROOT/PATHS[1]).read_text()))
        reads={}
        for label,path in [('positions','/fapi/v3/positionRisk'),('orders','/fapi/v1/openOrders'),('algos','/fapi/v1/openAlgoOrders')]:
            reply=client.demo_get(path);assert reply.get('ok') is True,('fresh_read_failed',label)
            payload=reply['data'];rows=payload.get('orders',[]) if isinstance(payload,dict) else payload
            assert isinstance(rows,list)
            if label=='positions':rows=[r for r in rows if float(r.get('positionAmt',0))!=0]
            assert rows==[],('account_not_flat',label)
            reads[label]=dict(ok=True,count=0,observed_at_ms=int(time.time()*1000))
        if rollback:
            receipt=json.loads((BACKUP/'deployment.json').read_text())
            assert all(sha(ROOT/p)==receipt['installed_hashes'][p] for p in PATHS)
            for p in PATHS:replace(BACKUP/Path(p).name,ROOT/p)
            save(BACKUP/'rollback.json',dict(at_ms=int(time.time()*1000),exchange_writes=0,reads=reads))
            print('ROLLED_BACK_FLAT_NO_RESTART');return
        assert not (BACKUP/'deployment.json').exists() and not (BACKUP/'prepared.json').exists(),'no_repeat_deploy'
        if BACKUP.exists():
            assert all(sha(BACKUP/Path(p).name)==test['before'][p] for p in PATHS),'incomplete_backup_preimage'
        assert all(sha(ROOT/p)==test['before'][p] for p in PATHS),'production_drift'
        assert all(sha(STAGE/Path(p).name)==test['staged'][p] for p in PATHS),'staging_drift'
        compile((STAGE/'profit_lock_mirror_once.py').read_bytes(),str(ROOT/PATHS[0]),'exec')
        old=json.loads((ROOT/PATHS[1]).read_text());new=json.loads((STAGE/'settings.json').read_text())
        cfg=new['profit_lock_mirror'].pop('exclusive_staged_r');assert new==old
        assert cfg['policy_id']=='successor_5m_r_lock_v1_20261020' and cfg['enabled'] is True
        assert [(t['trigger_r'],t['lock_r']) for t in cfg['tiers']]==[('3','2.2'),('2','1.2'),('1.2','0.3')]
        baseline=Path('/tmp/successor_post_clock_epoch_20261017/pre_profit_lock_20261020_v1.json')
        assert baseline.exists(),'baseline_staging_required'
        BACKUP.mkdir(parents=True,exist_ok=True)
        for p in PATHS:shutil.copy2(ROOT/p,BACKUP/Path(p).name)
        shutil.copy2(STAGE/'tests.json',BACKUP/'tests.json');shutil.copy2(STAGE/'tests.txt',BACKUP/'tests.txt')
        save(BACKUP/'consumer_before.json',status)
        assert baseline.exists();shutil.copy2(baseline,BACKUP/'baseline.json')
        receipt=dict(authorization='HUMAN_USER: profitlock esikleri islemleri kesiyor bunu duzelt',
            installed_at=datetime.now(timezone.utc).isoformat(),cutover_at_ms=int(time.time()*1000),
            before_hashes=test['before'],installed_hashes=test['staged'],tests=62,skips=0,
            policy_id=cfg['policy_id'],financial_policy_changed=True,original_seal_rewritten=False,
            open_reservations_at_cutover=0,reads=reads,exchange_writes=0,restart=False,
            consumer_epoch_ms=status['counters']['started_at_ms'],baseline_sha256=sha(baseline),
            activation_sha256=sha(ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json'),
            evaluation_sha256=sha(ROOT/'execution_layer_v4/config/successor_evaluation_v2.json'))
        save(BACKUP/'prepared.json',receipt)
        for p in PATHS:replace(STAGE/Path(p).name,ROOT/p)
        assert all(sha(ROOT/p)==test['staged'][p] for p in PATHS)
        save(BACKUP/'deployment.json',receipt)
        print(json.dumps(dict(backup=str(BACKUP),receipt_sha256=sha(BACKUP/'deployment.json'),**receipt)))
if __name__=='__main__':main()
