import importlib.util
from pathlib import Path
import unittest
from copy import deepcopy
from decimal import Decimal as D

SOURCE=Path(__file__).resolve().parents[1]/'tmp/successor_exit_contract/exit_contract_v3.py'
spec=importlib.util.spec_from_file_location('owned_exit',SOURCE)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


def signal(side='long',risk='1'):
    sign=D(1 if side=='long' else -1);risk=D(risk)
    return module.seal_signal(dict(engine='cpc_successor_entry_v2',timeframe='5m',side=side,
        candidate_id='same_candidate',runtime_authority='NONE',execution_authority='NONE',orders_enabled=False,
        expires_at_ms=1791569414999,stop_price=str(D(100)-sign*risk),
        target_price=str(D(100)+sign*risk*2)),module.reference_policy())


def recommend(plan,**kw):
    risk=abs(D(plan['stop_price'])-D(100));sign=D(1 if plan['side']=='long' else -1)
    args=dict(filled_entry='100',filled_quantity='1',mark=str(D(100)+sign*risk*D('1.3')),
        current_stop=plan['stop_price'],tick_size='.000001')
    args.update(kw)
    return module.recommendation(plan,**args)


class ExitOwnershipTests(unittest.TestCase):
    def test_scale_invariant_both_sides(self):
        for side in ('long','short'):
            for risk in ('.5','1','2','4'):
                result=recommend(signal(side,risk))
                self.assertTrue(result['active'])
                self.assertEqual(D(result['locked_gross_r']),D('.75'))
                self.assertFalse(result['net_pnl_guaranteed'])
                self.assertEqual(result['execution_authority'],'NONE')

    def test_policy_and_signal_tampering(self):
        plan=signal();plan['exit_policy']['tiers'][0]['lock_r']='.9'
        with self.assertRaisesRegex(ValueError,'signal_hash'):recommend(plan)
        plan['plan_hash']=module.digest({k:v for k,v in plan.items() if k!='plan_hash'})
        with self.assertRaisesRegex(ValueError,'policy_hash'):recommend(plan)

    def test_no_retrofit_or_legacy_default(self):
        plan=signal()
        with self.assertRaisesRegex(ValueError,'unsealed'):module.seal_signal(plan,module.reference_policy())
        del plan['exit_policy'];plan['plan_hash']=module.digest({k:v for k,v in plan.items() if k!='plan_hash'})
        with self.assertRaisesRegex(ValueError,'explicit_exit_policy'):recommend(plan)

    def test_no_existing_stop_loosen(self):
        for side,stop in (('long','100.9'),('short','99.1')):
            self.assertFalse(recommend(signal(side),current_stop=stop)['active'])

    def test_coarse_tick_cannot_cross_mark(self):
        self.assertEqual(recommend(signal(),mark='101.21',tick_size='2')['reason'],'rounded_stop_not_behind_mark')

    def test_fill_does_not_recompute_target_or_deadline(self):
        plan=signal();before=deepcopy(plan)
        result=recommend(plan,filled_entry='100.05',mark='101.5')
        self.assertEqual(result['fixed_target'],plan['target_price'])
        self.assertEqual(plan,before)
        self.assertEqual(plan['expires_at_ms'],1791569414999)

    def test_invalid_risk_and_numbers(self):
        for kw in ({'filled_entry':'98'},{'filled_quantity':False},{'tick_size':'NaN'}):
            with self.assertRaises(ValueError):recommend(signal(),**kw)

    def test_invalid_policy_tiers_and_explicit_version(self):
        p=module.reference_policy();p['tiers'][1]['trigger_r']='1'
        p['policy_hash']=module.digest({k:v for k,v in p.items() if k!='policy_hash'})
        with self.assertRaisesRegex(ValueError,'tier_geometry'):module.validate_policy(p)

if __name__=='__main__':unittest.main()
