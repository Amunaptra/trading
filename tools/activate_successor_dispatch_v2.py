"""Guarded V4 integration + explicit Demo activation after real E2E proof."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

from tools.deploy_successor_operator_limits_v2_20261004 import owners,ROOT
from tools.deploy_successor_signal_handoff_v2_20261004 import sha

FILES=['execution_layer_v4/run_manage_once.sh','execution_layer_v4/config/successor_demo_activation_v2.json',
    'execution_layer_v4/ui/app.py','execution_layer_v4/ui/static/app.js','execution_layer_v4/ui/templates/index.html',
    'execution_layer_v4/sync_closed_trades_once.py','execution_layer_v4/materialize_closed_trades_duckdb.py',
    'tools/activate_successor_dispatch_v2.py']
SEALED=['execution_layer_v4/config/settings.json','execution_layer_v4/protect_position_once.py',
    'execution_layer_v4/profit_lock_mirror_once.py','execution_layer_v4/lifecycle_reconcile_once.py',
    'research_lab/cpc_successor_v1/run_coverage_feed_v2.py','research_lab/config/cpc_successor_entry_window_v2.json',
    'research_lab/config/cpc_successor_coverage_membership_v2_1.json','research_lab/config/cpc_successor_operator_limits_v2.json']


def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['backup','install','enable']);
    parser.add_argument('--stage',type=Path);parser.add_argument('--backup',type=Path);args=parser.parse_args()
    if args.mode=='backup':
        backup=ROOT/'backups'/('successor_activation_v2_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));backup.mkdir(exist_ok=False)
        before=dict(owners=owners(),targets={n:sha(ROOT/n) for n in FILES},sealed={n:sha(ROOT/n) for n in SEALED})
        (backup/'before.json').write_text(json.dumps(before,indent=2))
        with tarfile.open(backup/'before.tar','w') as archive:
            for n in FILES:
                if (ROOT/n).is_file():archive.add(ROOT/n,arcname=n)
        print(json.dumps(dict(backup=str(backup))));return
    if not args.backup or args.backup.resolve().parent!=(ROOT/'backups').resolve():raise ValueError('exact_activation_backup')
    before=json.loads((args.backup/'before.json').read_text())
    if any(sha(ROOT/n)!=h for n,h in before['sealed'].items()):raise ValueError('source_or_lifecycle_drift')
    record=args.backup/'installed.json';installed=json.loads(record.read_text()) if record.exists() else {}
    if args.mode=='install':
        if owners()!=before['owners']:raise ValueError('owner_drift_before_install')
        for n in FILES:
            if sha(ROOT/n)!=installed.get(n,before['targets'][n]) or not (args.stage/n).is_file():raise ValueError('activation_concurrent_target:'+n)
        for n in FILES:
            target=ROOT/n;target.parent.mkdir(parents=True,exist_ok=True)
            mode=target.stat().st_mode&0o777 if target.exists() else 0o644
            pending=target.with_suffix(target.suffix+'.activation-stage');shutil.copyfile(args.stage/n,pending)
            os.chmod(pending,mode);pending.replace(target);installed[n]=sha(target)
        record.write_text(json.dumps(installed,indent=2));print(json.dumps(dict(installed=installed,orders_enabled=False)));return
    if any(sha(ROOT/n)!=h for n,h in installed.items()):raise ValueError('activation_installed_drift')
    proof=json.loads((ROOT/'research_lab/reports/successor_demo_roundtrip_v2_live.json').read_text())
    if (proof.get('status')!='DEMO_ENTRY_FILL_SL_TP_CLOSE_VERIFIED' or proof.get('reservation_state')!='CLOSED'
            or proof.get('test_cleanup_verified') is not True or float(proof['post_test_position_amount'])!=0
            or proof.get('remaining_test_algo_ids') or proof.get('regular_order_count')!=0):
        raise ValueError('actual_demo_roundtrip_flat_cleanup_proof_required')
    # Actual closed test must be in the canonical DuckDB, not just in UI JSON.
    code='import duckdb,sys; c=duckdb.connect("/srv/ai-server/trading/data_lake/duckdb/trading_research.duckdb",read_only=True); n=c.execute("SELECT count(*) FROM lake.v4_closed_trades_store WHERE plan_hash=?",[sys.argv[1]]).fetchone()[0]; print(n); assert n==1'
    subprocess.run(['docker','exec','ix-trading-v4-manager-1','python3','-c',code,proof['plan']['plan_hash']],check=True)
    target=ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json'
    policy=json.loads(target.read_text());policy.update(orders_enabled=True,mode='ACTIVE_DEMO')
    pending=target.with_suffix('.activation-pending')
    with pending.open('w') as stream:
        json.dump(policy,stream,indent=2);stream.flush();os.fsync(stream.fileno())
    pending.replace(target);installed[str(target.relative_to(ROOT))]=sha(target)
    record.write_text(json.dumps(installed,indent=2))
    print(json.dumps(dict(state='ACTIVE_DEMO',source_authority='NONE',backup=str(args.backup))))


if __name__=='__main__':main()
