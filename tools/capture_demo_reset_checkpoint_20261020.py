"""Authorized Futures Demo reset before/after evidence. Exchange GET-only."""
import argparse
from datetime import datetime,timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time

ROOT=Path('/srv/ai-server/trading')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=('before','after'))
    parser.add_argument('--backup',type=Path);a=parser.parse_args()
    assert os.readlink('/proc/self/ns/mnt')=='mnt:[4026532620]'
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.successor_writer_namespace import singleton_owner
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    settings=json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text())
    assert settings['environment']=='binance_futures_demo'
    class ReadOnly(DemoTransport):
        def _request(self,method,*args,**kwargs):
            if method!='GET':raise RuntimeError('reset_checkpoint_cannot_write_exchange')
            return super()._request(method,*args,**kwargs)
    client=ReadOnly(settings)
    with maintenance_lock():
        status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
        assert 0<=int(time.time()*1000)-status['generated_at_ms']<10000
        assert status['orders_enabled'] is False and status['state']=='ENTRY_PAUSED_RECOVERY_REQUIRED'
        stat=Path('/tmp/successor-v4-consumer-v2.lock').stat()
        pid=singleton_owner(Path('/proc/locks').read_text(),(os.major(stat.st_dev),os.minor(stat.st_dev),stat.st_ino))
        assert pid==status['demo_quotes']['price_evidence']['process_id']
        if a.phase=='before':
            backup=ROOT/'backups'/('futures_demo_reset_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
            backup.mkdir()
            for name in ('successor_reservations_v2.sqlite3','successor_attempts_v2.sqlite3'):
                with sqlite3.connect(ROOT/'execution_layer_v4/runtime'/name) as source:
                    with sqlite3.connect(backup/(name+'.EVIDENCE_ONLY')) as destination:source.backup(destination)
            for relative in ('execution_layer_v4/config/settings.json',
                'execution_layer_v4/config/successor_demo_activation_v2.json',
                'execution_layer_v4/runtime/successor_demo_consumer_v2.json',
                'research_lab/reports/v4_closed_trades_db_read_model.json'):
                path=ROOT/relative
                assert path.stat().st_size<20*1024**2
                target=backup/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
        else:
            backup=a.backup
            assert backup and backup.resolve().parent==(ROOT/'backups').resolve()
            assert (backup/'before.json').is_file() and not (backup/'after.json').exists()
        proof=dict(phase=a.phase,operator_authorized_futures_demo_only=True,
            observed_at_ms=int(time.time()*1000),consumer_status=status,
            ledger_restore_forbidden=True,exchange_writes=0,responses={})
        for label,path,params in [
            ('account','/fapi/v2/account',{}),('positions','/fapi/v3/positionRisk',{}),
            ('normal_orders','/fapi/v1/openOrders',{}),('algo_orders','/fapi/v1/openAlgoOrders',{}),
            ('old_stop','/fapi/v1/algoOrder',dict(algoId=1000000246666931))]:
            proof['responses'][label]=dict(observed_at_ms=int(time.time()*1000),response=client.demo_get(path,params))
            atomic(backup/(a.phase+'.json'),proof)
        r=proof['responses']
        assert all(r[k]['response'].get('ok') for k in ('account','positions','normal_orders','algo_orders'))
        positions=[p for p in r['positions']['response']['data'] if Decimal(p['positionAmt'])!=0]
        summary=dict(backup=str(backup),phase=a.phase,consumer_pid=pid,
            positions=positions,normal_orders=len(r['normal_orders']['response']['data']),
            algo_orders=len(r['algo_orders']['response']['data']),
            usdt_wallet=next((p['walletBalance'] for p in r['account']['response']['data']['assets'] if p['asset']=='USDT'),None),
            old_stop=r['old_stop']['response'],exchange_writes=0,
            proof_sha256=hashlib.sha256((backup/(a.phase+'.json')).read_bytes()).hexdigest())
        atomic(backup/(a.phase+'_summary.json'),summary)
    print(json.dumps(summary))


if __name__=='__main__':main()
