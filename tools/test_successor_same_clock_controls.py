from copy import deepcopy
import unittest
from tools.analyze_successor_same_clock_controls import analyze,realized_payoff
from tools.test_successor_latest_cash_execution import fixture


def source(with_owner=True):
    row,owner=fixture();p=owner['intent']['successor_signal_plan']
    native=dict(status='ENTRY_WINDOW_OBSERVED',stop_price='9',target_price='12',frozen_breakout_level='9.9',
        reason_codes=['closed_5m_structure_window'])
    p['frozen_breakout_level']='9.9'
    # Adding a source field changes the seal and original protective IDs.
    from research_lab.cpc_successor_v1.signal_plan_v2 import digest
    p.pop('plan_hash');p['plan_hash']=digest(p);row['plan_hash']=p['plan_hash']
    for item,kind in zip(owner['protection_history'],('stop','tp1')):
        item['clientAlgoId']=f"v4{kind}_ABCUSDT_{p['plan_hash'][:12]}"
    owner['exit_orders'][0]['clientOrderId']=owner['protection_history'][0]['clientAlgoId']
    owner['binding']['signal_plan_hash']=p['plan_hash'];owner['binding'].pop('binding_hash')
    owner['binding']['binding_hash']=digest(owner['binding'])
    row.update(status='closed',evaluation_eligible=True)
    return dict(selection_used_outcome=False,missing_patterns=[],observed_receipt_symbols=['ABCUSDT'],clocks=[299999],
        expected_pairs=1,patterns=[dict(symbol='ABCUSDT',close_time=299999,results=dict(long=native,
            short=dict(status='WAIT_BREAKOUT',reason_codes=['no_closed_5m_breakout'])),pointer={},
            entry_policy_sha256=p['entry_policy_sha256'],membership_sha256=p['membership_sha256'])],
        owners=[dict(candidate=p['candidate_id'],state='CLOSED',payload=owner)] if with_owner else [],
        attempts=[],canonical_cash=[row] if with_owner else [],captured_at='example')


class ControlTests(unittest.TestCase):
    def test_realized_payoff_not_nominal_two_r_and_no_funding_forecast(self):
        r=realized_payoff([dict(net='1',exchange_trigger_risk='2'),dict(net='-2',exchange_trigger_risk='2')])
        self.assertEqual(r['mean_realized_net_r'],'-0.25')
        self.assertEqual(r['mean_positive_net_r'],'0.5')
        self.assertEqual(r['mean_loss_magnitude_r'],'1')
        self.assertEqual(r['break_even_share_if_observed_magnitudes_repeated'],str(__import__('decimal').Decimal(2)/3))
        self.assertFalse(r['funding_included']);self.assertFalse(r['predictive_expectancy_claimed'])
        self.assertIsNone(realized_payoff([])['mean_realized_net_r'])
        with self.assertRaises(ValueError):realized_payoff([dict(net='1',exchange_trigger_risk='0')])
    def test_retrospective_clock_selection_is_not_mislabeled_prospective(self):
        s=source();s['clock_selection_used_closure_outcome']=True
        s['within_clock_arm_selection_used_outcome']=False
        r=analyze(s)
        self.assertTrue(r['source_time_selection_used_outcome'])
        self.assertFalse(r['within_clock_arm_selection_used_outcome'])

    def test_all_sides_and_actual_cash(self):
        r=analyze(source())
        self.assertEqual((r['exact_pattern_pairs'],r['side_arms'],r['eligible_cash_closures']),(1,2,1))
        self.assertEqual(r['exact_net'],'-11');self.assertEqual(r['cash_outcomes'],{'stop':1})

    def test_no_owner_or_attempt_not_inferred_as_rejection(self):
        r=analyze(source(False));self.assertEqual(r['native_entry_without_matched_attempt'],1)
        self.assertFalse(r['missing_attempt_reason_inferred']);self.assertEqual(r['cash_outcomes'],{})

    def test_unclosed_owner_retained_not_losing(self):
        s=source();s['canonical_cash']=[]
        r=analyze(s);self.assertEqual(r['owners_without_canonical_eligible_closure'],1)
        self.assertEqual(r['rows'][0]['cash_state'],'NO_CANONICAL_CLOSURE_ASOF')

    def test_ineligible_closure_not_counted_as_natural_loss(self):
        s=source();s['canonical_cash'][0].update(evaluation_eligible=False,evaluation_reason='MANUAL')
        r=analyze(s);self.assertEqual(r['eligible_cash_closures'],0)
        self.assertEqual(r['rows'][0]['cash_state'],'CLOSURE_NOT_ELIGIBLE')

    def test_missing_duplicate_and_outcome_selection_rejected(self):
        s=source();s['missing_patterns']=[{}]
        with self.assertRaises(ValueError):analyze(s)
        s=source();s['patterns'].append(deepcopy(s['patterns'][0]))
        with self.assertRaises(ValueError):analyze(s)
        s=source();s['selection_used_outcome']=True
        with self.assertRaises(ValueError):analyze(s)

    def test_source_version_and_geometry_corruption_rejected(self):
        s=source();s['patterns'][0]['entry_policy_sha256']='e'*64
        with self.assertRaises(ValueError):analyze(s)
        s=source();s['patterns'][0]['results']['long']['stop_price']='8'
        with self.assertRaises(ValueError):analyze(s)

    def test_unavailable_reason_not_assumed_feed_failure(self):
        s=source(False);s['patterns'][0]['results']['long']=dict(status='UNAVAILABLE',reason_codes=['quote_volume_below_floor'])
        r=analyze(s);self.assertIn(dict(side='long',status='UNAVAILABLE',reason='quote_volume_below_floor',count=1),r['native_reason_counts'])


if __name__=='__main__':unittest.main()
