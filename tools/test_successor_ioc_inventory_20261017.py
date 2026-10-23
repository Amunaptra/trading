import copy
import unittest

from execution_layer_v4.tests import test_successor_reservations_v2 as fixtures
from research_lab.cpc_successor_v1.signal_plan_v2 import digest
from tools.analyze_successor_ioc_inventory_20261017 import analyze


class IocInventoryTests(unittest.TestCase):
    def fixture(self):
        args = fixtures.candidate()
        plan = args['signal_plan']; binding = args['prepared']['binding']
        row = dict(candidate=plan['candidate_id'], plan_hash=plan['plan_hash'], symbol=plan['symbol'],
                   state='TERMINAL_ZERO_FILL', source_plan=plan, binding=binding, entry_order=None)
        inventory = dict(source='MODE_RO_QUERY_ONLY_LEDGER_TRANSACTION',
            current_authenticated_exchange_audit=False, exchange_requests=0, financial_writes=0,
            runtime_changes=0, captured_at='2026-10-17T00:00:00+00:00',
            state_counts={'TERMINAL_ZERO_FILL':1, 'CLOSED':3}, zero_fill_count=1,
            stored_zero_fill_order_count=0, zero_fill_rows=[row])
        selection = dict(count=1, rows=[dict(candidate='closed-control', contract={'source_clock':plan['close_time']})])
        return inventory, selection

    def test_in_window_retained_as_unknown_not_a_lost_winner(self):
        inventory, selection = self.fixture(); before=copy.deepcopy((inventory, selection))
        out=analyze(inventory,selection)
        self.assertEqual(out['zero_fill_orders_in_selected_source_window_count'],1)
        self.assertEqual(out['rows'][0]['counterfactual_profitability'],'UNKNOWN_NOT_SIMULATED')
        self.assertEqual(out['archived_zero_fill_order_count'],0)
        self.assertFalse(out['expected_return_identified'])
        self.assertEqual((inventory,selection),before)

    def test_no_recorded_dropout_does_not_explain_absent_reservations(self):
        inventory,selection=self.fixture()
        selection['rows'][0]['contract']['source_clock']+=300000
        out=analyze(inventory,selection)
        self.assertEqual(out['zero_fill_orders_in_selected_source_window_count'],0)
        self.assertFalse(out['absent_reservations_explained'])
        self.assertFalse(out['historical_ledger_genesis_proved'])

    def test_wrong_candidate_or_binding_hash_rejected(self):
        for key in ('candidate','binding_hash'):
            inventory,selection=self.fixture()
            if key=='candidate':inventory['zero_fill_rows'][0]['candidate']='foreign'
            else:inventory['zero_fill_rows'][0]['binding']['binding_hash']='foreign'
            with self.assertRaisesRegex(ValueError,'source_binding_identity'):
                analyze(inventory,selection)

    def test_wrong_rehashed_ioc_id_still_rejected(self):
        inventory,selection=self.fixture();binding=inventory['zero_fill_rows'][0]['binding']
        binding['entry_request']['newClientOrderId']='foreign'
        binding['binding_hash']=digest({k:v for k,v in binding.items() if k!='binding_hash'})
        with self.assertRaisesRegex(ValueError,'original_ioc_request_identity'):
            analyze(inventory,selection)

    def test_duplicate_or_incomplete_inventory_rejected(self):
        inventory,selection=self.fixture();inventory['zero_fill_rows']*=2
        inventory['zero_fill_count']=2;inventory['state_counts']['TERMINAL_ZERO_FILL']=2
        with self.assertRaisesRegex(ValueError,'duplicate_candidate'):
            analyze(inventory,selection)
        inventory,selection=self.fixture();inventory['zero_fill_count']=2
        with self.assertRaisesRegex(ValueError,'complete_bounded_state_inventory'):
            analyze(inventory,selection)

    def test_changed_selection_clock_or_claimed_exchange_write_rejected(self):
        inventory,selection=self.fixture();selection['rows'][0]['contract']['source_clock']+=1
        with self.assertRaisesRegex(ValueError,'selection_clock'):
            analyze(inventory,selection)
        inventory,selection=self.fixture();inventory['exchange_requests']=1
        with self.assertRaisesRegex(ValueError,'read_only_inventory'):
            analyze(inventory,selection)


if __name__=='__main__':
    unittest.main()
