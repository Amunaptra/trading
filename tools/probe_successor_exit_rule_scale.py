"""Execute current pure management recommendations at equal R, no orders."""
import argparse
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from unittest.mock import patch
from execution_layer_v4 import profit_lock_mirror_once as manager


def probe(policy):
    settings=dict(profit_lock_mirror=policy['profit_lock_mirror'],apply_stop_update_enabled=True)
    rows=[]
    for side in ('long','short'):
        sign=D(1 if side=='long' else -1)
        for risk in (D('0.5'),D('1'),D('2'),D('5')):
            entry=D(100);stop=entry-sign*risk;mark=entry+sign*D('1.2')*risk
            plan=dict(engine='cpc_successor_entry_v2',timeframe='5m',symbol='TESTUSDT',side=side,
                entry=str(entry),stop=str(stop),initial_stop=str(stop),tp1=str(entry+sign*2*risk),tp2=None)
            original=dict(plan_snapshot=plan,position=dict(symbol='TESTUSDT',positionAmt=str(sign),
                entryPrice=str(entry),markPrice=str(mark)),protection=dict(current_stop=str(stop)))
            with patch.object(manager,'quote_cache_snapshot',return_value={}),patch.object(manager,'BinanceClient',side_effect=AssertionError('network_forbidden')):
                result=manager.mirror_row(original,tick_size=D('0.000001'),settings=settings)
            lock=result['profit_lock'];recommended=lock['recommended_stop_update']
            price=D(recommended['new_stop']) if recommended else None
            rows.append(dict(side=side,initial_cash_risk=str(risk),quantity='1',entry_notional='100',
                unrealized_r='1.2',rule=recommended['reason'] if recommended else None,
                protected_gross_r=str(sign*(price-entry)/risk) if price is not None else None,
                staged_reason=lock['staged_profit_lock'].get('reason'),
                fee_buffer_usdt=lock['usdt_profit_lock'].get('fee_buffer_usdt')))
    return dict(rows=rows,synthetic_policy_diagnostic=True,actual_trade_path_replayed=False,
        position_allocation_or_leverage_simulated=False,exchange_requests=0,financial_writes=0,
        root_stop_cure_proved=False,management_module_sha256=hashlib.sha256(Path(manager.__file__).read_bytes()).hexdigest())


def main():
    p=argparse.ArgumentParser();p.add_argument('--policy',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();raw=args.policy.read_bytes();out=probe(json.loads(raw));out['policy_snapshot_sha256']=hashlib.sha256(raw).hexdigest()
    with args.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps(out))


if __name__=='__main__':main()
