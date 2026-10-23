"""Verify deployed code plus the natural manager's policy projection; no API."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    p=argparse.ArgumentParser();p.add_argument('--backup',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if not args.backup.resolve().is_relative_to(ROOT/'backups') or args.output.resolve().parent!=STAGE or args.output.exists():
        raise ValueError('exact_backup_and_new_stage_output')
    deployment=json.loads((args.backup/'deployment.json').read_bytes())
    module=ROOT/'execution_layer_v4/profit_lock_mirror_once.py'
    if hashlib.sha256(module.read_bytes()).hexdigest()!=deployment['new_sha256']:raise ValueError('deployed_module_drift')
    for name,pin in deployment['unchanged_pins'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=pin:raise ValueError('other_runtime_drift')
    raw=(ROOT/'execution_layer_v4/runtime/profit_lock_mirror.json').read_bytes();report=json.loads(raw)
    if int(datetime.fromisoformat(report['updated_at']).timestamp()*1000)<=deployment['applied_at_ms']:
        raise ValueError('natural_postdeployment_report_required')
    rows=[]
    for row in report['positions']:
        if row['plan_meta']['engine']!='cpc_successor_entry_v2' or row['plan_meta']['timeframe']!='5m':continue
        fee=row['profit_lock']['usdt_profit_lock'];value=fee.get('fee_buffer_usdt')
        if value is not None and value!='0.08':raise ValueError('natural_default_fee_mismatch')
        rows.append(dict(symbol=row['symbol'],side=row['side'],fee_buffer_usdt=value,reason=fee.get('reason'),
            staged_profile_reason=row['profit_lock']['staged_profit_lock'].get('reason')))
    if not rows or not any(r['fee_buffer_usdt']=='0.08' for r in rows):raise ValueError('applicable_natural_projection_not_observed')
    result=dict(deployment=deployment,natural_report_updated_at=report['updated_at'],rows=rows,
        private_read_errors=report.get('private_read_errors'),report_sha256=hashlib.sha256(raw).hexdigest(),
        economic_cure_proved=False,exchange_requests=0,financial_writes=0)
    with args.output.open('x',encoding='utf-8') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps(result))


if __name__=='__main__':main()
