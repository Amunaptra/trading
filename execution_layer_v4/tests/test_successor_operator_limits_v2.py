import copy
import json
from pathlib import Path
import unittest

from execution_layer_v4.src.successor_operator_limits_v2 import assess_selected_size, validate_limits

LIMITS=json.loads((Path(__file__).resolve().parents[2]/
    'research_lab/config/cpc_successor_operator_limits_v2.json').read_text())


def inputs(**changes):
    return dict(dict(limits=copy.deepcopy(LIMITS),side='long',entry='100',stop='98',
        notional_usdt='100',leverage=5,open_and_reserved_positions=0),**changes)


class OperatorLimitsTests(unittest.TestCase):
    def test_caps_are_exact_and_inert(self):
        validate_limits(LIMITS)
        self.assertIsNone(LIMITS['fixed_target_risk_usdt'])
        self.assertFalse(LIMITS['orders_enabled'])

    def test_both_sides_variable_loss_and_leverage_does_not_multiply_size(self):
        for side,stop in [('long','98'),('short','102')]:
            for leverage,margin in [(5,'20'),(20,'5')]:
                result=assess_selected_size(**inputs(side=side,stop=stop,leverage=leverage))
                self.assertEqual(result['notional_usdt'],'100')
                self.assertEqual(result['geometric_stop_loss_usdt'],'2.00')
                self.assertEqual(result['initial_margin_estimate_usdt'],margin)
                self.assertFalse(result['liquidation_safety_verified'])
                self.assertFalse(result['executable'])

    def test_one_and_four_percent_stops_change_loss_not_strategy_geometry(self):
        for stop,loss in [('99','1.00'),('96','4.00')]:
            args=inputs(stop=stop);before=copy.deepcopy(args)
            result=assess_selected_size(**args)
            self.assertEqual(result['geometric_stop_loss_usdt'],loss)
            self.assertEqual(args,before)

    def test_ceiling_not_mandatory_full_allocation(self):
        result=assess_selected_size(**inputs(notional_usdt='50'))
        self.assertEqual(result['geometric_stop_loss_usdt'],'1.00')
        self.assertEqual(result['notional_usdt'],'50')

    def test_nine_occupied_allows_proposal_ten_blocks(self):
        self.assertEqual(assess_selected_size(**inputs(open_and_reserved_positions=9))['status'],
                         'WITHIN_OPERATOR_LIMITS_NOT_RESERVED')
        self.assertEqual(assess_selected_size(**inputs(open_and_reserved_positions=10))['reason'],
                         'operator_position_limit_reached')

    def test_out_of_range_and_bad_geometry_fail_closed(self):
        for changed in [dict(notional_usdt='100.01'),dict(leverage=4),dict(leverage=21),
            dict(leverage=True),dict(open_and_reserved_positions=True),dict(stop='101'),
            dict(side='short'),dict(notional_usdt=0)]:
            self.assertEqual(assess_selected_size(**inputs(**changed))['status'],'REJECTED')

    def test_no_fixed_loss_or_production_authority_from_card(self):
        for key,value in [('fixed_target_risk_usdt','1.5'),('orders_enabled',True),
                          ('environment','production'),('max_notional_usdt','2000')]:
            args=inputs();args['limits'][key]=value
            self.assertEqual(assess_selected_size(**args)['status'],'REJECTED')


if __name__=='__main__':unittest.main()
