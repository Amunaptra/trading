from copy import deepcopy
from unittest import TestCase
from tools.analyze_successor_joint_cash_contract import analyze


def fixture():
    return dict(actual_new_count=1,rows=[dict(candidate='a',symbol='TESTUSDT',side='long',outcome='stop',
        canonical_order_cash_exact=True,initial_bracket_recorded_and_child_matched=True,
        entry_cash_identity=dict(quantity='2'),filled_entry='101',signal_entry='100',
        original_exchange_stop='95',original_exchange_target='110',gross='-13',commission='1',net='-14',
        adverse_entry_displacement_usdt='2',exchange_trigger_risk='12',close_delay_from_source_ms=7000,
        protective_children=[dict(trigger_price='95',quantity='2')])])


class JointCashTests(TestCase):
    def test_decomposition_and_non_executable_substitution(self):
        result=analyze([fixture()]);r=result['rows'][0]
        self.assertEqual('-12',r['closing_child_trigger_gross'])
        self.assertEqual('-1',r['exit_fill_minus_child_trigger_cash'])
        self.assertEqual('-12',r['fixed_actual_exit_source_entry_net'])
        self.assertEqual('1.5',r['target_trigger_rr'])
        self.assertFalse(result['actual_manager_path_replayed'])
        self.assertFalse(result['trigger_prices_guaranteed_fills'])

    def test_short_mirror(self):
        source=fixture();r=source['rows'][0];r.update(side='short',filled_entry='99',
            signal_entry='100',original_exchange_stop='105',original_exchange_target='90')
        r['protective_children'][0]['trigger_price']='105'
        self.assertEqual(analyze([source])['groups']['ALL']['net'],'-14')
        self.assertEqual(analyze([source])['rows'][0]['source_entry_displacement'],'2')

    def test_duplicates_and_broken_identities_fail(self):
        with self.assertRaisesRegex(ValueError,'duplicate'):analyze([fixture(),fixture()])
        for field,value in [('net','0'),('exchange_trigger_risk','0'),('adverse_entry_displacement_usdt','0')]:
            source=deepcopy(fixture());source['rows'][0][field]=value
            with self.assertRaises(ValueError):analyze([source])

    def test_missing_ownership_or_quantity_not_silently_dropped(self):
        source=fixture();source['rows'][0]['canonical_order_cash_exact']=False
        with self.assertRaisesRegex(ValueError,'owned_cash'):analyze([source])
        source=fixture();source['rows'][0]['protective_children'][0]['quantity']='1'
        with self.assertRaisesRegex(ValueError,'full_exit'):analyze([source])
