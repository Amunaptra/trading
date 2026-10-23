from copy import deepcopy
from decimal import Decimal as D
import unittest
from tools.analyze_successor_latest_cash_execution import inspect
from research_lab.cpc_successor_v1.signal_plan_v2 import ENGINE,SCHEMA,digest,candidate_identity


def fixture():
    plan=dict(schema_version=SCHEMA,engine=ENGINE,timeframe='5m',symbol='ABCUSDT',side='long',
        economic_validation=False,runtime_authority='NONE',execution_authority='NONE',
        eligible_for_execution=False,orders_enabled=False,executable=False,
        close_time=299999,prepared_at_ms=300001,expires_at_ms=314999,
        candidate_id=candidate_identity('ABCUSDT','long',299999),entry_reference='10',stop_price='9',target_price='12',
        join_evidence_id='a'*64,source_evidence_id='b'*64,membership_sha256='c'*64,entry_policy_sha256='d'*64)
    plan['plan_hash']=digest(plan);suffix=plan['plan_hash'][:12]
    binding=dict(signal_plan_hash=plan['plan_hash'],protection_spec=dict(stop_price='9',target_price='12'))
    binding['binding_hash']=digest(binding)
    history=[dict(clientAlgoId=f'v4{kind}_ABCUSDT_{suffix}',orderType=otype,
        triggerPrice=price,symbol='ABCUSDT',side='SELL',reduceOnly=True,quantity='10',createTime=300050,workingType='MARK_PRICE')
        for kind,otype,price in (('stop','STOP_MARKET','9'),('tp1','TAKE_PROFIT_MARKET','12'))]
    exit_order=dict(orderId=1,clientOrderId=history[0]['clientAlgoId'],symbol='ABCUSDT',side='SELL',reduceOnly=True,
        status='FILLED',executedQty='10',cumQuote='90',avgPrice='9',time=301000)
    row=dict(symbol='ABCUSDT',side='long',outcome='stop',successor_candidate_id=plan['candidate_id'],plan_hash=plan['plan_hash'],
        qty='10',entry_price='10',realized_pnl_usdt='-10',commission_usdt='1',net_pnl_usdt='-11',
        opened_at='1970-01-01T00:05:00.010+00:00',closed_at='1970-01-01T00:05:01+00:00',
        funding_reconciliation=dict(status='RECONCILED_AS_OF',funding_cash_flow_usdt='0',net_including_funding_asof_usdt='-11',final_settlement=False))
    owner=dict(intent=dict(successor_signal_plan=plan),binding=binding,original_stop_price='9',
        entry_order=dict(executedQty='10',avgPrice='10',cumQuote='100'),protection_history=history,
        exit_orders=[exit_order],exit_progress=dict(flat=True,closure_ready=True,remaining_quantity='0'))
    return row,owner


class CashTests(unittest.TestCase):
    def test_exact_cash_and_original_child(self):
        row,owner=fixture();r=inspect(row,owner)
        self.assertTrue(r['canonical_order_cash_exact']);self.assertTrue(r['stop_net_identity_verified'])
        self.assertEqual(r['extra_stop_gross_loss_vs_trigger'],'0')

    def test_adverse_stop_fill_decomposition(self):
        row,owner=fixture();owner['exit_orders'][0].update(avgPrice='8.9',cumQuote='89')
        row.update(realized_pnl_usdt='-11',net_pnl_usdt='-12');row['funding_reconciliation']['net_including_funding_asof_usdt']='-12'
        r=inspect(row,owner);self.assertEqual(D(r['extra_stop_gross_loss_vs_trigger']),D(1))
        self.assertTrue(r['stop_net_identity_verified'])

    def test_favourable_stop_fill_preserved(self):
        row,owner=fixture();owner['exit_orders'][0].update(avgPrice='9.1',cumQuote='91')
        row.update(realized_pnl_usdt='-9',net_pnl_usdt='-10');row['funding_reconciliation']['net_including_funding_asof_usdt']='-10'
        self.assertEqual(D(inspect(row,owner)['extra_stop_gross_loss_vs_trigger']),D(-1))

    def test_exchange_quantization_not_generic_slippage(self):
        row,owner=fixture();owner['protection_history'][0]['triggerPrice']='9.1'
        r=inspect(row,owner)
        self.assertEqual(D(r['rounding_risk_reduction_usdt']),D(1))
        self.assertEqual(D(r['extra_stop_gross_loss_vs_trigger']),D(1))

    def test_target_quantization_not_silent_equality(self):
        row,owner=fixture();owner['protection_history'][1]['triggerPrice']='11.9'
        self.assertEqual(D(inspect(row,owner)['exchange_target_minus_bound_target']),D('-.1'))

    def test_missing_protection_rejected(self):
        row,owner=fixture();owner['protection_history'].pop()
        with self.assertRaises(ValueError):inspect(row,owner)

    def test_same_type_unowned_protection_cannot_replace_original(self):
        row,owner=fixture();owner['protection_history'][0]['clientAlgoId']='external'
        with self.assertRaises(ValueError):inspect(row,owner)

    def test_wrong_exit_child_rejected(self):
        row,owner=fixture();owner['exit_orders'][0]['clientOrderId']='external'
        with self.assertRaises(ValueError):inspect(row,owner)

    def test_reduce_only_quantity_and_flatness(self):
        for change in ('reduce','quantity','flat'):
            row,owner=fixture()
            if change=='reduce':owner['exit_orders'][0]['reduceOnly']=False
            elif change=='quantity':owner['exit_orders'][0]['executedQty']='9'
            else:owner['exit_progress']['flat']=False
            with self.assertRaises(ValueError):inspect(row,owner)

    def test_funding_separate_asof(self):
        row,owner=fixture();row['funding_reconciliation'].update(funding_cash_flow_usdt='-.5',net_including_funding_asof_usdt='-11.5')
        r=inspect(row,owner);self.assertEqual(r['net'],'-11');self.assertEqual(r['net_with_funding_asof'],'-11.5')
        self.assertFalse(r['funding_final_settlement'])

    def test_missing_funding_is_unknown_not_zero(self):
        row,owner=fixture();del row['funding_reconciliation']
        self.assertIsNone(inspect(row,owner)['funding_asof_cash'])

    def test_funding_and_net_corruption_rejected(self):
        row,owner=fixture();row['funding_reconciliation']['net_including_funding_asof_usdt']='-12'
        with self.assertRaises(ValueError):inspect(row,owner)
        row,owner=fixture();row['net_pnl_usdt']='-12'
        with self.assertRaises(ValueError):inspect(row,owner)

    def test_source_or_binding_hash_corruption_rejected(self):
        row,owner=fixture();owner['binding']['protection_spec']['stop_price']='8'
        with self.assertRaises(ValueError):inspect(row,owner)
        row,owner=fixture();owner['intent']['successor_signal_plan']['entry_reference']='11'
        with self.assertRaises(ValueError):inspect(row,owner)

    def test_protection_creation_after_exit_rejected(self):
        row,owner=fixture();owner['protection_history'][0]['createTime']=301001
        with self.assertRaises(ValueError):inspect(row,owner)

    def test_duplicate_exit_order_rejected(self):
        row,owner=fixture();owner['exit_orders'].append(deepcopy(owner['exit_orders'][0]))
        with self.assertRaises(ValueError):inspect(row,owner)


if __name__=='__main__':unittest.main()
