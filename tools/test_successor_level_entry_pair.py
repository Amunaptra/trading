import copy
from decimal import Decimal as D
import unittest

from tools.diagnose_successor_level_entry_pair import passive_path, analyze, FIVE


def fixture(side='long'):
    at = 13*FIVE-1
    p = dict(signal_close_time=at, as_of_ms=at+1, decision_time=at-FIVE,
        signal_reference='102', frozen_breakout_level='101', stop_price='99',
        target_price='108', risk_distance='3')
    bars = {}
    for i in range(1, 25):
        end = at+i*FIVE
        bars[end] = [dict(open='102', high='104', low='102', close='103',
            open_time=end-FIVE+1, received_at_ms=end+1)]
    bars[at+FIVE][0].update(low='100', close='101')
    bars[at+2*FIVE][0].update(high='109')
    if side=='short':
        for k in ('signal_reference', 'frozen_breakout_level', 'stop_price', 'target_price'):
            p[k] = str(200-D(p[k]))
        for variants in bars.values():
            b = variants[0]
            op,hi,lo,cl = (D(b[k]) for k in ('open','high','low','close'))
            b.update(open=str(200-op), high=str(200-lo), low=str(200-hi), close=str(200-cl))
    return dict(side=side, symbol='TEST', result=p), {'TEST':bars}


class LevelEntryTests(unittest.TestCase):
    def test_population_identity_mismatch_fails_before_replay(self):
        c,obs = fixture()
        c['candidate_id'] = 'a'
        for controls,old,actual in (
                ([c,c], [], set()),
                ([c], [{'candidate':'a'}, {'candidate':'a'}], set()),
                ([c], [{'candidate':'b'}], set()),
                ([c], [{'candidate':'a'}], {'missing'})):
            with self.assertRaisesRegex(ValueError, 'population_identity_mismatch'):
                analyze(controls, obs, old, actual)

    def test_both_sides_target_retained_original_r_units_not_false_2r(self):
        for side in ('long', 'short'):
            c,obs = fixture(side)
            original = copy.deepcopy((c,obs))
            result = passive_path(c,obs)
            self.assertEqual((c,obs), original)
            self.assertEqual(result['state'], 'TARGET_FIRST')
            self.assertEqual(D(result['original_r_payoff']), D(7)/3)
            self.assertFalse(result['actual_fill_verified'])
            self.assertEqual(result['target'], c['result']['target_price'])

    def test_stop_uses_original_price_and_risk(self):
        c,obs = fixture()
        obs['TEST'][c['result']['signal_close_time']+2*FIVE][0].update(high='103', low='98')
        result = passive_path(c,obs)
        self.assertEqual(result['state'], 'STOP_FIRST')
        self.assertEqual(D(result['original_r_payoff']), -D(2)/3)

    def test_previsible_contact_is_not_replaced_by_a_later_convenient_touch(self):
        c,obs = fixture()
        c['result']['as_of_ms'] += 100
        result = passive_path(c,obs)
        self.assertEqual(result['state'], 'CONTACT_PRE_VISIBLE_AMBIGUOUS')
        self.assertIsNone(result['original_r_payoff'])

    def test_contact_and_exit_same_bar_or_opening_gap_not_guaranteed_fill(self):
        for changes,expected in (({'low':'98'}, 'CONTACT_AND_EXIT_SAME_BAR_UNKNOWN'),
                                 ({'high':'109'}, 'CONTACT_AND_EXIT_SAME_BAR_UNKNOWN'),
                                 ({'open':'100'}, 'OPEN_THROUGH_LIMIT_NOT_FILL')):
            c,obs = fixture()
            obs['TEST'][c['result']['signal_close_time']+FIVE][0].update(changes)
            result = passive_path(c,obs)
            self.assertEqual(result['state'], expected)
            self.assertIsNone(result['original_r_payoff'])

    def test_no_touch_expiry_and_filled_no_exit_not_zero_profit(self):
        c,obs = fixture()
        for values in obs['TEST'].values():
            values[0].update(low='102', high='104')
        result = passive_path(c,obs)
        self.assertEqual(result['state'], 'NO_LEVEL_CONTACT_BEFORE_EXPIRY')
        self.assertIsNone(result['original_r_payoff'])
        obs['TEST'][c['result']['signal_close_time']+FIVE][0].update(low='100')
        result = passive_path(c,obs)
        self.assertEqual(result['state'], 'CONTACT_NO_EXIT_AT_120M')
        self.assertIsNone(result['original_r_payoff'])

    def test_expiry_boundary_touch_unknown_and_expired_source_retained(self):
        c,obs = fixture()
        for values in obs['TEST'].values():
            values[0].update(low='102', high='104')
        expiry = c['result']['decision_time']+12*FIVE
        obs['TEST'][expiry][0].update(low='100')
        self.assertEqual(passive_path(c,obs)['state'], 'CONTACT_EXPIRY_ORDER_UNKNOWN')
        c['result']['decision_time'] = c['result']['signal_close_time']-12*FIVE
        self.assertEqual(passive_path(c,obs)['state'], 'NO_VALID_PENDING_WINDOW')

    def test_missing_conflicting_source_and_nonpositive_limit_risk(self):
        c,obs = fixture()
        del obs['TEST'][c['result']['signal_close_time']+FIVE]
        self.assertEqual(passive_path(c,obs)['state'], 'UNKNOWN_SOURCE')
        c,obs = fixture()
        end = c['result']['signal_close_time']+FIVE
        obs['TEST'][end].append(dict(obs['TEST'][end][0], close='102'))
        self.assertEqual(passive_path(c,obs)['state'], 'UNKNOWN_SOURCE')
        c,obs = fixture()
        c['result']['frozen_breakout_level']='99'
        self.assertEqual(passive_path(c,obs)['state'], 'INVALID_LEVEL_GEOMETRY')


if __name__ == '__main__':
    unittest.main()
