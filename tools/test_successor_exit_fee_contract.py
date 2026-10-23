"""Pure AST-isolated native functions: no auth/runtime/exchange initialization."""
import ast
from decimal import Decimal
from pathlib import Path
import unittest

SOURCE=Path(__file__).resolve().parents[1]/'tmp/successor_exit_fee_contract/profit_lock_mirror_once.py'


def candidate_from_source(path=SOURCE):
    tree=ast.parse(path.read_text(encoding='utf-8-sig'))
    functions={n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
    wanted={'usdt_profit_lock_candidate'}
    while True:
        called={n.id for name in wanted for n in ast.walk(functions[name]) if isinstance(n,ast.Name)}
        expanded=wanted|(called&functions.keys())
        if expanded==wanted:break
        wanted=expanded
    ns=dict(Decimal=Decimal,Any=object)
    module=ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in wanted],type_ignores=[])
    exec(compile(module,str(path),'exec'),ns)
    return ns['usdt_profit_lock_candidate']


def run(buffer_by_tf,scalar=None):
    cfg=dict(enabled=True,primary=True,require_min_unrealized_r=False,fee_buffer_usdt_by_timeframe=buffer_by_tf)
    if scalar is not None:cfg['fee_buffer_usdt']=scalar
    settings=dict(profit_lock_mirror=dict(usdt_profit_lock=cfg))
    return candidate_from_source()(settings,dict(timeframe='5m',engine='cpc_successor_entry_v2',initial_stop='96'),
        'long',Decimal('100'),Decimal('102'),Decimal('96'),Decimal('1'),Decimal('.00001'))


class FeeContractTests(unittest.TestCase):
    def test_missing_5m_uses_dict_default(self):
        result=run(dict(default='.08'))
        self.assertEqual('0.08',result['fee_buffer_usdt'])
        self.assertEqual('1.92',result['open_profit_net_usdt'])
        self.assertEqual('0.75',result['lock_profit_net_usdt'])
        self.assertEqual('0.83',result['lock_profit_usdt'])

    def test_explicit_profile_zero_wins(self):
        result=run({'5m':'0','default':'.08'},'.2')
        self.assertEqual('0',result['fee_buffer_usdt'])
        self.assertEqual('1.25',result['lock_profit_net_usdt'])
        self.assertEqual('0',run({'5m':0,'default':'.08'},'.2')['fee_buffer_usdt'])

    def test_explicit_profile_wins_over_default_and_scalar(self):
        self.assertEqual('0.1',run({'5m':'.1','default':'.08'},'.2')['fee_buffer_usdt'])

    def test_scalar_legacy_fallback_and_no_cost(self):
        self.assertEqual('0.2',run({},'.2')['fee_buffer_usdt'])
        self.assertEqual('0',run({})['fee_buffer_usdt'])

    def test_fixed_policy_never_loosens_existing_stop(self):
        candidate=candidate_from_source()
        settings=dict(profit_lock_mirror=dict(usdt_profit_lock=dict(enabled=True,
            fee_buffer_usdt_by_timeframe=dict(default='.08'))))
        for side,stop,price,current in (('long','96','102','101.25'),('short','104','98','98.75')):
            result=candidate(settings,dict(timeframe='5m',initial_stop=stop),side,
                Decimal('100'),Decimal(price),Decimal(current),Decimal('1'),Decimal('.00001'))
            self.assertFalse(result['active'])

if __name__=='__main__':unittest.main()
