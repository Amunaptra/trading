"""No-network Long/Short boundary tests; fixtures are NOT capital approvals."""
import copy
import json
from pathlib import Path
import unittest

from research_lab.cpc_successor_v1.entry_market_join_v2 import join_entry_market
from research_lab.cpc_successor_v1.signal_plan_v2 import prepare_signal_plan, digest, validate_signal_plan
from research_lab.cpc_successor_v1.tests.test_entry_market_join_v2 import inputs
from execution_layer_v4.src.successor_demo_binding_v2 import prepare_demo_binding

ROOT = Path(__file__).resolve().parents[2]
MEMBERSHIP = json.loads((ROOT/'research_lab/config/cpc_successor_coverage_membership_v2_1.json').read_text())


def fixture(side='long'):
    args = inputs(side)
    symbol = 'ARPAUSDT'
    for field in ('structure', 'quote', 'depth', 'commission'):
        args[field]['symbol'] = symbol
    for r in args['receipts']: r['symbol'] = symbol
    joined = join_entry_market(**args)
    signal = prepare_signal_plan(joined=joined, membership=MEMBERSHIP, policy=args['policy'], now_ms=args['as_of_ms'])
    if signal['status'] != 'SIGNAL_PLAN_DRAFT_READY': raise AssertionError(signal)
    plan, now = signal['plan'], args['as_of_ms']
    # Test fixture only: no live reservation writer or risk-card modification.
    reservation = dict(status='RESERVED', environment='binance_futures_demo',
        signal_plan_hash=plan['plan_hash'], candidate_id=plan['candidate_id'], symbol=symbol, side=side,
        reference='fixture-only:reservation', reserved_at_ms=now, expires_at_ms=plan['expires_at_ms'],
        max_loss_usdt='2', max_notional_usdt='200', leverage=10, margin_type='ISOLATED')
    compatibility = dict(symbol=symbol, environment='binance_futures_demo', tradeable=True,
                         position_mode='ONE_WAY', observed_at_ms=now)
    quote = dict(args['quote'], market_environment='binance_futures_demo', ok=True)
    rules = dict(symbol=symbol, market_environment='binance_futures_demo', tick_size='.01',
                 step_size='.001', min_qty='.001', max_qty='100', min_notional='1')
    policy = dict(mode='PREPARATION_ONLY', environment='binance_futures_demo', orders_enabled=False,
                  max_quote_age_ms=2000, max_entry_adverse_band_bp='3', max_demo_spread_bp='20',
                  max_public_demo_basis_r='.25')
    return args, joined, dict(signal_plan=plan, quote=quote, rules=rules,
        compatibility=compatibility, reservation=reservation, policy=policy, now_ms=now)


class SuccessorDemoBindingTests(unittest.TestCase):
    def test_both_sides_fixed_geometry_and_no_legacy_authority(self):
        for side in ('long', 'short'):
            _, joined, args = fixture(side)
            before = copy.deepcopy(args)
            result = prepare_demo_binding(**args)
            self.assertEqual(result['status'], 'DEMO_BINDING_DRAFT_READY', result)
            binding = result['binding']
            self.assertFalse(binding['orders_enabled'])
            self.assertFalse(binding['eligible_for_execution'])
            self.assertEqual(binding['execution_authority'], 'NONE')
            self.assertEqual(binding['engine'], 'cpc_successor_entry_v2')
            self.assertEqual(binding['entry_request']['side'], 'BUY' if side == 'long' else 'SELL')
            self.assertEqual(binding['entry_request']['timeInForce'], 'IOC')
            self.assertEqual(float(binding['protection_spec']['stop_price']), joined['entry']['stop_price'])
            self.assertEqual(float(binding['protection_spec']['target_price']), joined['entry']['target_price'])
            self.assertLessEqual(float(binding['risk_evidence']['stop_risk_usdt']), 2)
            self.assertNotEqual(binding['schema_version'], 'CPCExecutionPlanV2')
            self.assertNotEqual(binding['engine'], 'cpc_alpha_program_v1')
            self.assertEqual(binding['integration_state'], 'NOT_REGISTERED_NOT_SUBMITTABLE')
            self.assertEqual(args, before)

    def test_same_close_keeps_client_id_and_never_renews_deadline(self):
        source_args, joined, args = fixture()
        a = prepare_demo_binding(**args)['binding']
        old_plan = args['signal_plan']
        repeat = prepare_signal_plan(joined=joined, membership=MEMBERSHIP,
            policy=source_args['policy'], now_ms=args['now_ms']+100)
        self.assertEqual(repeat['plan'], old_plan)
        args['now_ms'] += 100
        b = prepare_demo_binding(**args)['binding']
        self.assertEqual(a['entry_request']['newClientOrderId'], b['entry_request']['newClientOrderId'])
        self.assertEqual(a['expires_at_ms'], b['expires_at_ms'])
        args['now_ms'] = old_plan['expires_at_ms']
        self.assertIn('expired', prepare_demo_binding(**args)['reason'])

    def test_full_join_required_and_original_geometry_immutable(self):
        source_args, joined, _ = fixture()
        for changed in ('geometry', 'partial', 'authority', 'hash'):
            j = copy.deepcopy(joined)
            if changed == 'geometry':
                j['current_geometry']['target_price'] += 1
                j['evidence_id'] = digest({k:v for k,v in j.items() if k != 'evidence_id'})
            elif changed == 'partial': j.pop('entry')
            elif changed == 'authority': j['execution_authority'] = 'V4'
            else: j['evidence_id'] = 'bad'
            result = prepare_signal_plan(joined=j, membership=MEMBERSHIP,
                policy=source_args['policy'], now_ms=source_args['as_of_ms'])
            self.assertEqual(result['status'], 'REJECTED')

    def test_missing_matching_allocation_and_demo_facts_rejected(self):
        original = fixture()[2]
        changes = [
            lambda d:d.update(reservation={}),
            lambda d:d['reservation'].update(signal_plan_hash='wrong'),
            lambda d:d['reservation'].update(environment='production'),
            lambda d:d['quote'].update(market_environment='binance_usdm_public'),
            lambda d:d['rules'].update(symbol='BTCUSDT'),
            lambda d:d['compatibility'].update(tradeable=False),
            lambda d:d['compatibility'].update(position_mode='HEDGE'),
            lambda d:d['policy'].update(orders_enabled=True),
            lambda d:d['reservation'].update(leverage=21),
            lambda d:d['reservation'].update(margin_type='CROSSED'),
            lambda d:d['reservation'].update(max_loss_usdt=True),
        ]
        for change in changes:
            args = copy.deepcopy(original); change(args)
            self.assertEqual(prepare_demo_binding(**args)['status'], 'REJECTED', args)

    def test_basis_quote_age_and_target_cross_reject_without_chasing(self):
        for side in ('long', 'short'):
            _, _, args = fixture(side)
            args['quote']['observed_at_ms'] -= 3000
            self.assertEqual(prepare_demo_binding(**args)['status'], 'REJECTED')
            _, _, args = fixture(side)
            price = float(args['signal_plan']['target_price'])+ (1 if side=='long' else -1)
            args['quote'].update(best_bid=price-.01, best_ask=price+.01)
            self.assertEqual(prepare_demo_binding(**args)['status'], 'REJECTED')

    def test_duplicate_identity_and_tampered_plan_are_detected(self):
        _, _, args = fixture()
        plan = args['signal_plan']
        plan['stop_price'] = '1'
        self.assertIn('successor_plan_hash_mismatch', validate_signal_plan(plan))
        plan['plan_hash'] = digest({k:v for k,v in plan.items() if k != 'plan_hash'})
        plan['candidate_id'] = 'a'*64
        plan['plan_hash'] = digest({k:v for k,v in plan.items() if k != 'plan_hash'})
        self.assertIn('candidate_identity_invalid', validate_signal_plan(plan))

    def test_quantization_and_min_notional_fail_explicitly(self):
        for side in ('long', 'short'):
            _, _, args = fixture(side)
            args['rules']['step_size'] = '1000'
            self.assertEqual(prepare_demo_binding(**args)['status'], 'REJECTED')
            _, _, args = fixture(side)
            args['rules']['min_notional'] = '10000'
            self.assertEqual(prepare_demo_binding(**args)['reason'], 'rounded_ioc_below_demo_min_notional')


if __name__ == '__main__': unittest.main()
