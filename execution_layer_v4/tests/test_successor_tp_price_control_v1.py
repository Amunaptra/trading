"""No network. Protocol fixtures are NOT real exchange race/fill proof."""
from copy import deepcopy
import json
import unittest

from execution_layer_v4.src.successor_tp_price_control_v1 import assess, freeze
from execution_layer_v4.tests.test_successor_exit_execution_v2 import fixture


class PriceControlTests(unittest.TestCase):
    def case(self, side='BUY', action='KEEP_LIMIT'):
        entry, position, order = fixture(side)
        target = dict(symbol='ETHUSDT', side='SELL' if side == 'BUY' else 'BUY',
                      positionSide='BOTH', reduceOnly=True, quantity='10',
                      stopPrice='110' if side == 'BUY' else '90', workingType='MARK_PRICE',
                      newClientOrderId='original-owned-tp')
        contract = freeze(entry=entry, target=target, stop='95' if side == 'BUY' else '105',
                          submitted_at_ms=1000, timeout_ms=5000, timeout_action=action)
        child = dict(order(2, 0, 'NEW', 10), type='LIMIT', timeInForce='GTC', price=target['stopPrice'],
                     avgPrice=target['stopPrice'])
        algo = dict(algoId=5, clientAlgoId=target['newClientOrderId'], symbol='ETHUSDT',
                    side=target['side'], positionSide='BOTH', orderType='TAKE_PROFIT',
                    reduceOnly=True, workingType='MARK_PRICE', timeInForce='GTC',
                    price=target['stopPrice'], triggerPrice=target['stopPrice'], quantity='10',
                    actualOrderId='2', triggerTime=2000)
        stop = dict(algoId=3, symbol='ETHUSDT', positionSide='BOTH', side=target['side'],
                    orderType='STOP_MARKET', algoStatus='NEW', reduceOnly=True, quantity='10',
                    workingType='MARK_PRICE', triggerPrice=contract['original_stop'])
        args = dict(position=position, exits=[child], owned_order_ids=[2], tp_algo=algo,
                    stop=stop, stop_algo_id=3, observed_at_ms=3000,
                    now_ms=3001, max_read_age_ms=2000)
        return contract, args, order

    def test_both_sides_price_bound_frozen_and_restart_does_not_renew_clock(self):
        for side in ('BUY', 'SELL'):
            c, a, _ = self.case(side)
            self.assertEqual(assess(c, **a)['state'], 'WAIT_LIMIT')
            a.update(observed_at_ms=7000, now_ms=7000)
            out = assess(json.loads(json.dumps(c)), **a)
            self.assertEqual(out['state'], 'TIMEOUT_LIMIT_RETAINED')
            self.assertEqual(out['actions'], [])
            self.assertFalse(out['market_fallback_allowed'])
            self.assertFalse(out['release_reservation'])

    def test_contract_tamper_rejected(self):
        c, a, _ = self.case(); c['target']['price'] = '109'
        with self.assertRaisesRegex(ValueError, 'contract_changed'): assess(c, **a)

    def test_partial_then_stop_race_requires_cleanup(self):
        for side in ('BUY', 'SELL'):
            c, a, order = self.case(side)
            a['position']['positionAmt'] = '6' if side == 'BUY' else '-6'
            a['exits'][0].update(status='PARTIALLY_FILLED', executedQty='4')
            self.assertEqual(assess(c, **a)['state'], 'PARTIAL_LIMIT')
            a['exits'].append(order(4, 6)); a['owned_order_ids'].append(4)
            a['position']['positionAmt'] = '0'
            self.assertEqual(assess(c, **a)['state'], 'FLAT_CLEANUP_PENDING')
            a['exits'][0]['status'] = 'CANCELED'
            self.assertEqual(assess(c, **a)['state'], 'FLAT_CLEANUP_PENDING')
            a['cleanup_verified'] = True
            out = assess(c, **a)
            self.assertEqual(out['state'], 'CLOSED_ELIGIBLE')
            self.assertFalse(out['release_reservation'])  # existing V4 owner only

    def test_cancel_timeout_no_ack_assumption_or_market_fallback(self):
        c, a, _ = self.case(action='CANCEL_AND_HOLD_STOP')
        a.update(observed_at_ms=7000, now_ms=7000)
        before = deepcopy(a)
        out = assess(c, **a)
        self.assertEqual(out['state'], 'CANCEL_CHILD_REQUIRED')
        self.assertEqual(out['actions'][0]['order_id'], 2)
        # Lost cancel ACK: same deterministic cancel identity, no replacement POST.
        self.assertEqual(out, assess(c, **deepcopy(a)))
        self.assertEqual(a, before)
        a['exits'][0]['status'] = 'CANCELED'
        self.assertEqual(assess(c, **a)['state'], 'HOLD_STOP')

    def test_late_partial_during_cancel_uses_authenticated_residual(self):
        c, a, _ = self.case(action='CANCEL_AND_HOLD_STOP')
        a.update(observed_at_ms=7000, now_ms=7000)
        a['exits'][0].update(status='CANCELED', executedQty='3')
        a['position']['positionAmt'] = '7'
        out = assess(c, **a)
        self.assertEqual(out['state'], 'HOLD_STOP')
        self.assertEqual(out['progress']['remaining_quantity'], '7')
        self.assertEqual(out['actions'], [])

    def test_disconnect_stale_future_missing_child_no_writes(self):
        for change in (dict(observed_at_ms=0), dict(now_ms=6000), dict(observed_at_ms=4000),
                       dict(exits=[]), dict(owned_order_ids=[])):
            c, a, _ = self.case(); a.update(change)
            out = assess(c, **a)
            self.assertEqual(out['state'], 'RECONCILE_REQUIRED')
            self.assertEqual(out['actions'], [])

    def test_exact_original_algo_child_and_trigger_clock_required(self):
        for change in (dict(clientAlgoId='foreign'), dict(price='109'), dict(triggerPrice='109'),
                       dict(quantity='9'), dict(actualOrderId=0), dict(actualOrderId=True),
                       dict(triggerTime=None), dict(triggerTime=8000)):
            c, a, _ = self.case(); a['tp_algo'].update(change)
            out = assess(c, **a)
            self.assertEqual(out['state'], 'RECONCILE_REQUIRED')
            self.assertEqual(out['actions'], [])

    def test_filled_limit_requires_bound_cash_and_cleanup(self):
        for side in ('BUY', 'SELL'):
            c, a, _ = self.case(side)
            a['exits'][0].update(status='FILLED', executedQty='10')
            a['position']['positionAmt'] = '0'; a['cleanup_verified'] = True
            self.assertEqual(assess(c, **a)['state'], 'CLOSED_ELIGIBLE')
            a['exits'][0]['avgPrice'] = '109' if side == 'BUY' else '91'
            self.assertEqual(assess(c, **a)['reason'], 'tp_fill_outside_frozen_price_bound')

    def test_missing_weakened_foreign_or_undersized_stop_never_cancels_tp(self):
        for change in (dict(algoId=9), dict(algoStatus='CANCELED'), dict(quantity='1'),
                       dict(triggerPrice='94'), dict(reduceOnly=False), dict(workingType='CONTRACT_PRICE')):
            c, a, _ = self.case(action='CANCEL_AND_HOLD_STOP')
            a.update(observed_at_ms=7000, now_ms=7000); a['stop'].update(change)
            out = assess(c, **a)
            self.assertEqual(out['reason'], 'stop_protection_not_verified')
            self.assertEqual(out['actions'], [])

    def test_price_change_unowned_quantity_disappearance_and_reversal_rejected(self):
        for mode in ('price', 'quantity', 'reversal'):
            c, a, _ = self.case()
            if mode == 'price':
                a['exits'][0]['price'] = '109'
                self.assertEqual(assess(c, **a)['state'], 'RECONCILE_REQUIRED')
            else:
                a['position']['positionAmt'] = '9' if mode == 'quantity' else '-10'
                with self.assertRaises(ValueError): assess(c, **a)

    def test_invalid_policy_and_geometry_rejected(self):
        c, _, _ = self.case()
        for change in (dict(timeout_ms=True), dict(timeout_ms=0), dict(timeout_action='MARKET'),
                       dict(stop='101')):
            args = dict(entry=c['entry'], target=c['target'], stop='95',
                        submitted_at_ms=1000, timeout_ms=5000); args.update(change)
            with self.assertRaises(ValueError): freeze(**args)


if __name__ == '__main__': unittest.main()
