"""AST-isolated native PL scale behavior, no model auth or exchange setup."""
import ast
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

ROOT=Path('/srv/ai-server/trading')

def load_functions(path):
    tree=ast.parse(path.read_text(encoding='utf-8-sig'))
    functions={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
    wanted={'usdt_profit_lock_candidate','hard_profit_lock_candidate'}
    while True:
        called={n.id for name in wanted for n in ast.walk(functions[name]) if isinstance(n,ast.Name)}
        expanded=wanted|(called&functions.keys())
        if expanded==wanted:break
        wanted=expanded
    ns=dict(Decimal=D,Any=object)
    module=ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in wanted],type_ignores=[])
    exec(compile(module,str(path),'exec'),ns)
    return ns

def probe(ns,settings):
    rows=[]
    # Identical risk-normalized geometry and current 1.3R move; only stop width varies.
    # Notional is fixed at 100 USDT in each context, within the user's size ceiling.
    # Synthetic context, not an admitted order, and not a profitability backtest.
    for side in ('long','short'):
        sign=D(1 if side=='long' else -1)
        qty=D(1)
        for risk in (D('.5'),D('1'),D('2'),D('4')):
            plan=dict(timeframe='5m',engine='cpc_successor_entry_v2',initial_stop=str(D(100)-risk*sign))
            price=D(100)+D('1.3')*risk*sign
            current=D(plan['initial_stop'])
            usdt=ns['usdt_profit_lock_candidate'](settings,plan,side,D(100),price,current,qty,D('.000001'))
            hard=ns['hard_profit_lock_candidate'](plan,side,D(100),price,current)
            rows.append(dict(side=side,notional_usdt='100',initial_risk_usdt=str(risk*qty),current_r='1.3',
                usdt_active=usdt['active'],usdt_reason=usdt['reason'],usdt_tier=usdt.get('tier'),
                usdt_locked_r=str(sign*(D(usdt['candidate_stop'])-D(100))/risk) if usdt.get('candidate_stop') else None,
                hard_active=hard['active'],hard_locked_r=str(hard.get('lock_r')),
                fee_buffer_usdt=usdt.get('fee_buffer_usdt')))
    return rows

if __name__=='__main__':
    source=ROOT/'execution_layer_v4/profit_lock_mirror_once.py'
    cfg=json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text())['profit_lock_mirror']
    report=dict(rows=probe(load_functions(source),{'profit_lock_mirror':cfg}),
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        synthetic=True,order_admission_test=False,economic_validation=False,
        financial_writes=0,exchange_requests=0)
    path=ROOT/'research_lab/reports/successor_pl_native_scale_probe_20261010_v2.json'
    if path.exists():raise ValueError('new_output_required')
    path.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))
