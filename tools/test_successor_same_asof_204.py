import copy
from decimal import Decimal as D
import unittest

from tools.attribute_successor_same_asof_204 import assemble


def fixture():
    canonical = dict(parity={'ok': True}, closed_trades=[], updated_at='fixed')
    baseline, original = dict(rows=[]), dict(rows=[])
    extra = dict(rows=[], owners={})
    for i in range(204):
        cid = str(i)
        row = dict(successor_candidate_id=cid, evaluation_eligible=True, status='closed',
            symbol='TESTUSDT', side='long', plan_hash='hash' + cid, qty='1',
            entry_price='100', outcome='stop' if i % 2 else 'tp1',
            realized_pnl_usdt='-1' if i % 2 else '2', commission_usdt='.1',
            net_pnl_usdt='-1.1' if i % 2 else '1.9', opened_at='a', closed_at='b')
        owner = dict(intent=dict(fill_verified=True,
            source_plan=dict(candidate_id=cid, plan_hash=row['plan_hash'], symbol=row['symbol'],
                side='long', initial_stop='99'),
            successor_signal_plan=dict(entry_policy_sha256='fixed-policy')),
            entry_order=dict(symbol=row['symbol'], side='BUY', status='FILLED',
                executedQty='1', avgPrice='100'))
        canonical['closed_trades'].append(row)
        if i < 170:
            baseline['rows'].append(dict(candidate=cid, original170_member=True))
            original['rows'].append(dict(candidate=cid, payload=owner))
        else:
            extra['rows'].append(row)
            extra['owners'][cid] = owner
    return canonical, baseline, original, extra


class SameAsOfTests(unittest.TestCase):
    def test_complete_population_components_and_no_input_mutation(self):
        args = fixture()
        frozen = copy.deepcopy(args)
        result = assemble(*args)
        self.assertEqual(args, frozen)
        self.assertEqual(len(result['rows']), 204)
        for g in result['groups']:
            if not g['n']:
                continue
            self.assertLess(abs(D(g['residual'])), D('1e-20'))
            self.assertEqual(D(g['actual_net']), D(g['gross_cash_total'])
                             - D(g['commission_cash_total']) + D(g['other_adjustment_total']))

    def test_terminal_partial_ioc_fill_is_not_discarded(self):
        for status in ('EXPIRED', 'CANCELED'):
            args = fixture()
            args[2]['rows'][0]['payload']['entry_order']['status'] = status
            result = assemble(*args)
            self.assertEqual(result['rows'][0]['entry_order_terminal_status'], status)

    def test_bad_fill_status_or_amount_or_identity_fails_before_output(self):
        for change in ({'status': 'NEW'}, {'executedQty': '0'}, {'avgPrice': '99'},
                       {'side': 'SELL'}, {'symbol': 'WRONG'}):
            args = fixture()
            args[2]['rows'][0]['payload']['entry_order'].update(change)
            with self.assertRaisesRegex(ValueError, 'owner_fill_identity'):
                assemble(*args)

    def test_missing_duplicate_and_ineligible_closures_fail(self):
        for mutate in (lambda c: c['closed_trades'].pop(),
                       lambda c: c['closed_trades'].append(copy.deepcopy(c['closed_trades'][0])),
                       lambda c: c['closed_trades'][0].update(evaluation_eligible=False)):
            args = fixture()
            mutate(args[0])
            with self.assertRaises(ValueError):
                assemble(*args)

    def test_mismatched_baseline_and_parity_fail(self):
        args = fixture()
        args[1]['rows'].pop()
        with self.assertRaisesRegex(ValueError, 'fixed_population'):
            assemble(*args)
        args = fixture()
        args[0]['parity']['ok'] = False
        with self.assertRaisesRegex(ValueError, 'canonical_parity'):
            assemble(*args)

    def test_funding_remains_separate_not_silently_added_to_net(self):
        args = fixture()
        args[0]['closed_trades'][0]['funding_reconciliation'] = dict(
            final_settlement=False, funding_cash_flow_usdt='1000', asof_ms=1)
        result = assemble(*args)
        row = result['rows'][0]
        self.assertEqual(row['net'], '1.9')
        self.assertEqual(row['funding_asof_only']['funding_cash_flow_usdt'], '1000')


if __name__ == '__main__':
    unittest.main()
