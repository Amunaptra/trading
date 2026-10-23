"""Frozen-capture diagnostic tests, not a performance validation."""
import copy
import hashlib
import json
import unittest
from decimal import Decimal as D,localcontext
from tools.audit_successor_entry_geometry_20261018 import analyze,CAPTURE,PIN


class GeometryAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw=CAPTURE.read_bytes()
        assert hashlib.sha256(raw).hexdigest()==PIN
        cls.frozen=json.loads(raw)

    def setUp(self):self.capture=copy.deepcopy(self.frozen)

    def owner(self):
        return next(r['owner'] for r in self.capture['owners'] if r['owner'].get('entry_order',{}).get('executedQty'))

    def test_full_executed_population(self):
        r=analyze(self.capture)
        self.assertEqual(r['actual_entries'],42)
        self.assertEqual(r['stops']['count'],18)
        self.assertEqual(r['other_closes']['count'],23)
        self.assertEqual(r['all_entries']['risk_above_reservation'],0)
        self.assertEqual(r['all_entries']['initial_ratio_below_two'],14)
        self.assertIsNone(r['whole_cohort_net'])
        self.assertEqual(r['all_entries']['unknown_cash_count'],1)
        self.assertTrue(all(x['evaluation_eligible'] is None for x in r['rows'] if x['state']!='CLOSED'))

    def test_partial_expired_fills_preserved(self):
        partial=[r for r in self.capture['owners'] if r['owner'].get('entry_order',{}).get('status')=='EXPIRED']
        rows={r['candidate'] for r in analyze(self.capture)['rows']}
        self.assertEqual(len(partial),2)
        self.assertTrue(all(r['candidate'] in rows for r in partial))

    def test_entry_and_leg_effects_telescope(self):
        with localcontext() as ctx:
            ctx.prec=50
            for r in analyze(self.capture)['rows']:
                delta=D(r['initial_exchange_reward_risk'])-D(r['source_reward_risk'])
                pieces=D(r['ratio_change_from_entry'])+D(r['ratio_change_from_leg_prices'])
                self.assertLessEqual(abs(delta-pieces),D('1e-47'))

    def test_plan_tamper_refused(self):
        self.owner()['signal_plan']['stop_price']='0.01'
        with self.assertRaises(ValueError):analyze(self.capture)

    def test_bound_geometry_tamper_refused(self):
        self.owner()['binding']['protection_spec']['target_price']='0.01'
        with self.assertRaises(ValueError):analyze(self.capture)

    def test_cash_tamper_refused(self):
        self.owner()['entry_order']['cumQuote']='99'
        with self.assertRaises(ValueError):analyze(self.capture)

    def test_leg_missing_refused(self):
        o=self.owner();o['protection_history']=[];o['verified_protection']=[]
        with self.assertRaises(ValueError):analyze(self.capture)

    def test_owner_duplicate_refused(self):
        self.capture['owners'].append(copy.deepcopy(self.capture['owners'][0]))
        with self.assertRaises(ValueError):analyze(self.capture)

    def test_risk_violation_reported_not_hidden(self):
        self.owner()['max_loss_usdt']='0.0001'
        self.assertEqual(analyze(self.capture)['all_entries']['risk_above_reservation'],1)


if __name__=='__main__':unittest.main()
