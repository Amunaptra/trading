import copy
import unittest

from research_lab.cpc_successor_v1.entry_window_contract_v3 import build_entry_contract
from research_lab.cpc_successor_v1.entry_window_v2 import build_entry_window
from research_lab.cpc_successor_v1.tests.test_entry_window_v2 import fixture, POLICY


class SourceContractMigrationTests(unittest.TestCase):
    def shifted(self,side='long',level=None):
        s,b,p=fixture(side)
        s['decision_time']+=3600000;s['source_1h_close']+=3600000
        for row in b:
            row['open_time']+=3600000;row['close_time']+=3600000;row['received_at_ms']=row['close_time']+1
        old=dict(schema_version='CPCSuccessorEntryWindowV2',symbol=s['symbol'],side=side,
            decision_time=s['decision_time']-3600000,base_close_time=s['decision_time']-3600000,
            as_of_ms=s['decision_time']-3600000+10,frozen_breakout_level=level if level is not None else (103 if side=='long' else 97),
            runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False)
        return dict(structure=s,closed_5m_bars=b,barriers=p,policy=POLICY,as_of_ms=b[-1]['close_time']+10),old

    def test_previous_frozen_reference_survives_new_hour_both_directions_without_gate(self):
        for side in ('long','short'):
            args,prior=self.shifted(side);before=copy.deepcopy(prior)
            result=build_entry_contract(**args,prior_windows=[prior])
            self.assertEqual(prior,before);self.assertEqual(result['status'],'ENTRY_WINDOW_OBSERVED')
            self.assertNotIn('remaining_target_space_r',result)
            self.assertEqual(result['confirmed_pivot_distance_r'],6)
            coverage=result['reference_coverage']
            self.assertEqual(coverage['nearest_known_ahead_reference']['kind'],'PRIOR_FROZEN_BASE_BOUNDARY_NOT_CONFIRMED_PIVOT')
            self.assertAlmostEqual(float(coverage['known_reference_distance_r']),1/3)
            self.assertFalse(coverage['coverage_complete']);self.assertFalse(coverage['admission_rule_changed'])

    def test_reference_behind_entry_not_an_extra_veto_or_clear_path_claim(self):
        args,prior=self.shifted(level=101)
        result=build_entry_contract(**args,prior_windows=[prior])
        self.assertEqual(result['reference_coverage']['nearest_known_ahead_reference']['kind'],'LEGACY_CONFIRMED_PIVOT')
        self.assertFalse(result['reference_coverage']['coverage_complete'])
        self.assertEqual(result['status'],'ENTRY_WINDOW_OBSERVED')

    def test_missing_future_foreign_conflicting_and_corrupt_references_are_not_zero(self):
        args,prior=self.shifted()
        self.assertEqual(build_entry_contract(**args)['reference_coverage']['quality'],'UNAVAILABLE')
        for changes in ({'symbol':'OTHERUSDT'},{'as_of_ms':10**15},{'frozen_breakout_level':'bad'},{'frozen_breakout_level':True}):
            result=build_entry_contract(**args,prior_windows=[dict(prior,**changes)])
            self.assertEqual(result['reference_coverage']['quality'],'UNAVAILABLE')
            self.assertEqual(result['status'],'ENTRY_WINDOW_OBSERVED')
            self.assertNotIn('known_reference_distance_r',result['reference_coverage'])
        result=build_entry_contract(**args,prior_windows=[prior,dict(prior,frozen_breakout_level=104)])
        self.assertEqual(result['reference_coverage']['reason'],'prior_context_price_conflict')

    def run_pair(self, side='long', mutate=None):
        structure, bars, barriers = fixture(side)
        cutoff = bars[-1]['close_time'] + 10
        for bar in bars:
            bar['received_at_ms'] = bar['close_time'] + 1
        if mutate:
            mutate(structure, bars, barriers)
        args = dict(structure=structure, closed_5m_bars=bars, barriers=barriers,
                    policy=POLICY, as_of_ms=cutoff)
        frozen = copy.deepcopy(args)
        old, new = build_entry_window(**args), build_entry_contract(**args)
        self.assertEqual(args, frozen)
        for key in ('status', 'reason_codes', 'signal_close_time', 'route',
                    'signal_reference', 'stop_price', 'target_price', 'risk_distance'):
            self.assertEqual(old.get(key), new.get(key), key)
        self.assertNotIn('entry_extension_r', new)
        self.assertFalse(new['eligible_for_execution'])
        self.assertFalse(new['economic_validation'])
        return old, new

    def test_both_sides_geometry_preserved_new_schema_has_no_fresh_claim(self):
        for side in ('long', 'short'):
            old, new = self.run_pair(side)
            self.assertEqual(new['independent_displacement']['quality'], 'OBSERVED')
            self.assertEqual(new['stop_geometry_fraction'], old['entry_extension_r'])
            self.assertEqual(new['impulse_freshness'], 'NOT_IDENTIFIED')
            self.assertEqual(new['schema_version'], 'CPCSuccessorEntryContractV3')

    def test_signal_range_cannot_dilute_independent_displacement(self):
        _, normal = self.run_pair()
        _, wide = self.run_pair(mutate=lambda s,b,p: b[-1].update(high=200, low=1))
        self.assertEqual(normal['independent_displacement'], wide['independent_displacement'])
        self.assertNotEqual(normal['stop_geometry_fraction'], wide['stop_geometry_fraction'])

    def test_large_cross_is_observed_not_falsely_labelled_fresh_or_rejected(self):
        _, new = self.run_pair(mutate=lambda s,b,p:
                              (b[-1].update(close=10000, high=10001),
                               p[0].update(price=100000)))
        self.assertEqual(new['status'], 'ENTRY_WINDOW_OBSERVED')
        self.assertEqual(new['impulse_freshness'], 'NOT_IDENTIFIED')
        self.assertGreater(float(new['independent_displacement']['displacement_pct_of_level']), 9000)

    def test_missing_and_future_receipts_do_not_become_zero_or_extra_gate(self):
        for mutate in (lambda s,b,p: b[0].pop('received_at_ms'),
                       lambda s,b,p: b[0].update(received_at_ms=10**15)):
            _, new = self.run_pair(mutate=mutate)
            self.assertEqual(new['status'], 'ENTRY_WINDOW_OBSERVED')
            self.assertEqual(new['independent_displacement']['quality'], 'UNAVAILABLE')
            self.assertNotIn('displacement_price', new['independent_displacement'])

    def test_no_pattern_preserves_wait(self):
        _, new = self.run_pair(mutate=lambda s,b,p: b[-1].update(close=100))
        self.assertEqual(new['status'], 'WAIT_BREAKOUT')
        self.assertEqual(new['independent_displacement']['quality'], 'NOT_APPLICABLE')

    def test_signal_receipt_and_closed_status_required_for_causal_measurement(self):
        for mutate in (lambda s,b,p: b[-1].pop('received_at_ms'),
                       lambda s,b,p: b[-1].update(received_at_ms=10**15),
                       lambda s,b,p: b[-1].update(closed=False)):
            _, new = self.run_pair(mutate=mutate)
            self.assertEqual(new['status'], 'ENTRY_WINDOW_OBSERVED')
            self.assertEqual(new['independent_displacement']['quality'], 'UNAVAILABLE')

    def test_nondefault_and_boolean_policy_is_not_silently_migrated(self):
        s,b,p = fixture()
        for changes in ({'max_entry_extension_r': .5}, {'base_bars': 6},
                        {'stop_structure_bars': 1}, {'max_entry_extension_r': True}):
            policy = dict(POLICY, **changes)
            new = build_entry_contract(structure=s, closed_5m_bars=b, barriers=p,
                                       policy=policy, as_of_ms=b[-1]['close_time'])
            self.assertEqual(new['status'], 'UNAVAILABLE')
            self.assertFalse(new['eligible_for_execution'])


if __name__ == '__main__':
    unittest.main()
