"""Consistent audit-source backup and actual isolated DuckDB rebuild, no live writes."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sqlite3
import sys
from datetime import datetime,timezone

ROOT=Path('/srv/ai-server/trading')
sys.path.insert(0,str(ROOT));sys.dont_write_bytecode=True
def sha(raw):return hashlib.sha256(raw).hexdigest()
def main():
    ledger='execution_layer_v4/runtime/closed_trades.jsonl'
    model='research_lab/reports/v4_closed_trades_db_read_model.json'
    raw=(ROOT/ledger).read_bytes();read_raw=(ROOT/model).read_bytes();projection=json.loads(read_raw)
    if len(raw)>32*1024**2 or len(read_raw)>32*1024**2:raise ValueError('bounded_closed_backup')
    if projection['parity']['ok'] is not True or projection['source']['jsonl_sha256']!=sha(raw):
        raise ValueError('consistent_canonical_snapshot_required')
    if (ROOT/ledger).read_bytes()!=raw:raise ValueError('closed_ledger_changed_during_capture')
    rows=[json.loads(line) for line in raw.splitlines() if line.strip()]
    if len(rows)!=projection['parity']['jsonl_count']:raise ValueError('canonical_count')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup=ROOT/'backups'/('v4_clean_display_'+stamp);backup.mkdir(exist_ok=False)
    manifest={}
    for name,body in [(ledger,raw),(model,read_raw)]:
        dst=backup/name;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(body)
        manifest[name]=dict(sha256=sha(body),bytes=len(body))
    extras=['execution_layer_v4/ui/app.py','execution_layer_v4/ui/static/app.js',
            'execution_layer_v4/ui/templates/index.html','execution_layer_v4/config/successor_evaluation_v2.json',
            'execution_layer_v4/config/operator_interventions_v1.json','execution_layer_v4/config/settings.json',
            'execution_layer_v4/runtime/successor_demo_consumer_v2.json',
            'execution_layer_v4/runtime/positions_state.json','execution_layer_v4/runtime/profit_lock_mirror.json',
            'execution_layer_v4/materialize_closed_trades_duckdb.py']
    for name in extras:
        source=ROOT/name
        if not source.exists():continue
        body=source.read_bytes();dst=backup/name;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(body)
        manifest[name]=dict(sha256=sha(body),bytes=len(body))
    sqlites={}
    for name,table in [('successor_reservations_v2.sqlite3','reservations'),('successor_attempts_v2.sqlite3','attempts')]:
        rel='execution_layer_v4/runtime/'+name;dest=backup/rel
        source=sqlite3.connect((ROOT/rel).as_uri()+'?mode=ro',uri=True,timeout=3)
        saved=sqlite3.connect(dest)
        try:source.backup(saved)
        finally:source.close();saved.close()
        check=sqlite3.connect(dest.as_uri()+'?mode=ro',uri=True)
        try:
            assert check.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
            sqlites[name]=dict(rows=check.execute('SELECT COUNT(*) FROM '+table).fetchone()[0],integrity='ok')
        finally:check.close()
        manifest[rel]=dict(sha256=sha(dest.read_bytes()),bytes=dest.stat().st_size)
    restore=backup/'isolated_restore';target=restore/ledger;target.parent.mkdir(parents=True);shutil.copy2(backup/ledger,target)
    for name in ['execution_layer_v4/config/operator_interventions_v1.json']:
        if (backup/name).exists():
            dst=restore/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(backup/name,dst)
    spec=importlib.util.spec_from_file_location('restoration_materializer',backup/'execution_layer_v4/materialize_closed_trades_duckdb.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    result=module.materialize(restore)
    assert result['rows']==len(rows) and all(result['parity'].values())
    assert sha(target.read_bytes())==sha(raw)
    for name,meta in manifest.items():
        if sha((backup/name).read_bytes())!=meta['sha256']:raise ValueError('backup_hash_changed')
    receipt=dict(at=datetime.now(timezone.utc).isoformat(),backup_host='/mnt/SlotEng/Project/trading/backups/'+backup.name,
                 backup_container=str(backup),closed_count=len(rows),canonical_parity=projection['parity'],
                 source_sha256=sha(raw),files=manifest,sqlite_backups=sqlites,
                 actual_isolated_materializer_restore=result,restore_verified=True,
                 production_history_deleted=False,production_database_changed=False,exchange_requests=0)
    with (backup/'backup_verification.json').open('x') as stream:json.dump(receipt,stream,indent=2)
    print(json.dumps(receipt))
if __name__=='__main__':main()
