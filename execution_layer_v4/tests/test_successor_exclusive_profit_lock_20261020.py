"""Scoped R ownership: no USD or hard fallback, including subsequent loops."""
import copy
import json
from decimal import Decimal as D
from pathlib import Path
import unittest
from unittest.mock import patch
from execution_layer_v4 import profit_lock_mirror_once as m
SETTINGS_PATH=Path(m.__file__).parent/'config/settings.json'


class ExclusiveProfitLockTests(unittest.TestCase):
    def setUp(self):
        self.settings=json.loads(SETTINGS_PATH.read_text())

    def row(self,side='long',r='0',stop=None,risk='2',qty='1',tf='5m',engine='cpc_successor_entry_v2'):
        sign=D(1) if side=='long' else D(-1);initial=D(100)-sign*D(risk)
        return dict(source_plan=dict(symbol='TESTUSDT',engine=engine,timeframe=tf,side=side,
            entry='100',initial_stop=str(initial),stop=str(initial),tp1=str(D(100)+sign*D(risk)*4),
            break_even_after_tp1=False),position=dict(symbol='TESTUSDT',entryPrice='100',
            positionAmt=str(sign*D(qty)),markPrice=str(D(100)+sign*D(risk)*D(r))),
            protection=dict(current_stop=str(initial if stop is None else stop)))

    def mirror(self,row,settings=None):
        with patch.object(m,'quote_cache_snapshot',return_value={}),patch.object(m,'tp2_capture_evidence',return_value={'active':False}),\
                patch.object(m,'strategy_trail_shadow_candidate',return_value={'active':False}),\
                patch.object(m,'llm_invalidation_guard_candidate',return_value={'active':False}):
            return m.mirror_row(row,D('.000001'),settings or self.settings)

    def test_both_sides_no_early_dollar_lock_even_at_large_notional(self):
        for side in ('long','short'):
            for qty in ('1','100'):
                self.assertIsNone(self.mirror(self.row(side,'1.19',qty=qty))['profit_lock']['recommended_stop_update'])

    def test_exact_r_tiers_both_sides(self):
        for side in ('long','short'):
            sign=D(1) if side=='long' else D(-1)
            for trigger,lock in [('1.2','.3'),('2','1.2'),('3','2.2')]:
                result=self.mirror(self.row(side,trigger))['profit_lock']
                self.assertTrue(result['exclusive_staged_r_owner'])
                self.assertEqual(result['policy_id'],'successor_5m_r_lock_v1_20261020')
                self.assertEqual(result['recommended_stop_update']['reason'],'staged_profit_lock')
                self.assertEqual(D(result['recommended_stop_update']['new_stop']),D(100)+sign*D(2)*D(lock))

    def test_following_loop_cannot_tighten_via_hard_or_dollar_fallback(self):
        for side,stop in [('long','100.6'),('short','99.4')]:
            result=self.mirror(self.row(side,'1.3',stop=stop,qty='100'))['profit_lock']
            self.assertIsNone(result['recommended_stop_update'])

    def test_never_widens_already_tighter_exchange_stop(self):
        for side,stop in [('long','101.8'),('short','98.2')]:
            self.assertIsNone(self.mirror(self.row(side,'1.3',stop=stop))['profit_lock']['recommended_stop_update'])

    def test_missing_tiers_does_not_silently_reenable_old_lock(self):
        settings=copy.deepcopy(self.settings)
        del settings['profit_lock_mirror']['exclusive_staged_r']['tiers']
        result=self.mirror(self.row(r='1.5',qty='100'),settings)['profit_lock']
        self.assertEqual(result['staged_profit_lock']['reason'],'missing_tiers')
        self.assertIsNone(result['recommended_stop_update'])

    def test_other_engine_and_timeframe_preserve_legacy_selection(self):
        off=copy.deepcopy(self.settings);del off['profit_lock_mirror']['exclusive_staged_r']
        for tf,engine in [('1h','cpc_successor_entry_v2'),('5m','legacy_engine')]:
            row=self.row(r='1.3',qty='100',tf=tf,engine=engine)
            actual=self.mirror(row)['profit_lock'];before=self.mirror(row,off)['profit_lock']
            self.assertFalse(actual['exclusive_staged_r_owner'])
            self.assertEqual(actual['recommended_stop_update'],before['recommended_stop_update'])

    def test_agreement_is_r_scaled_not_fixed_dollars(self):
        for risk in ('1','5'):
            result=self.mirror(self.row(r='1.2',risk=risk))['profit_lock']['recommended_stop_update']
            self.assertEqual(D(result['new_stop']),D(100)+D(risk)*D('.3'))

if __name__=='__main__':unittest.main()
