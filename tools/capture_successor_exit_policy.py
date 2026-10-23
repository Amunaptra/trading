"""Read only non-secret exit/sizing policy fields; no API or runtime changes."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output')
    raw=(ROOT/'execution_layer_v4/config/settings.json').read_bytes()
    if len(raw)>1048576:raise ValueError('settings_bound')
    settings=json.loads(raw);activation_raw=(ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json').read_bytes()
    activation=json.loads(activation_raw)
    module=ROOT/'execution_layer_v4/profit_lock_mirror_once.py'
    result=dict(captured_at=datetime.now(timezone.utc).isoformat(),settings_sha256=hashlib.sha256(raw).hexdigest(),
        management_module_sha256=hashlib.sha256(module.read_bytes()).hexdigest(),
        activation_sha256=hashlib.sha256(activation_raw).hexdigest(),
        profit_lock_mirror=settings['profit_lock_mirror'],
        activation_fields={k:activation.get(k) for k in ('mode','orders_enabled','selected_notional_usdt')},
        exchange_requests=0,financial_writes=0,runtime_authority='NONE')
    with args.output.open('x',encoding='utf-8') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='profit_lock_mirror'}))


if __name__=='__main__':main()
