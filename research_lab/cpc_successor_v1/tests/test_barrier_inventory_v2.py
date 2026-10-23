import copy
import unittest

from research_lab.cpc_successor_v1.barrier_inventory_v2 import build_inventory, compare_room, HOUR


def bars(highs, closes=None):
    closes = closes or [v-1 for v in highs]
    return [{'open_time': i*HOUR, 'close_time': (i+1)*HOUR-1,
             'open': closes[i], 'close': closes[i], 'high': value, 'low': closes[i]-1}
            for i,value in enumerate(highs)]


class InventoryTests(unittest.TestCase):
    def test_legacy_price_and_confirmation_parity(self):
        data = bars([10,11,14,12,11,15,16,15,12])
        decision = data[-1]['close_time']
        inventory = build_inventory(data, decision, 'long')
        # These are the original five-bar pivot rule's two confirmed highs.
        self.assertEqual([(r['price'],r['confirmed_at_ms']) for r in inventory],
                         [(14,data[4]['close_time']),(16,data[8]['close_time'])])

    def test_closed_cross_and_return_are_not_called_unbroken(self):
        data = bars([10,11,14,12,11,16,16,13], [9,10,13,11,10,15,15,12])
        inventory = build_inventory(data, data[-1]['close_time'], 'long')
        pivot = next(r for r in inventory if r['price'] == 14)
        self.assertEqual(pivot['lifecycle_state'], 'CROSSED_AND_RETURNED')
        self.assertEqual(pivot['closed_breach_count'], 2)
        self.assertEqual(pivot['first_closed_breach_ms'], data[5]['close_time'])

    def test_wick_touch_is_not_a_closed_breach(self):
        data = bars([10,11,14,12,11,15,13], [9,10,13,11,10,13,12])
        pivot = next(r for r in build_inventory(data, data[-1]['close_time'], 'long') if r['price'] == 14)
        self.assertEqual(pivot['closed_breach_count'], 0)
        self.assertEqual(pivot['wick_touch_count'], 1)

    def test_short_long_lifecycle_and_room_are_symmetric(self):
        data = bars([10,11,14,12,11,16,16,13], [9,10,13,11,10,15,15,12])
        mirror = [dict(r, open=40-r['open'], close=40-r['close'],
                       high=40-r['low'], low=40-r['high']) for r in data]
        decision = data[-1]['close_time']
        left = compare_room(build_inventory(data, decision, 'long'), side='long', reference=12,
                            risk_distance=1, context_time=decision, as_of_ms=decision+300000, minimum_room_r=2.25)
        right = compare_room(build_inventory(mirror, decision, 'short'), side='short', reference=28,
                             risk_distance=1, context_time=decision, as_of_ms=decision+300000, minimum_room_r=2.25)
        for name in ('ALL_CONFIRMED_LEGACY','UNBROKEN_ONLY_HYPOTHESIS'):
            self.assertEqual(left[name]['remaining_target_space_r'], right[name]['remaining_target_space_r'])
            self.assertEqual(left[name]['geometry_state'], right[name]['geometry_state'])
        self.assertFalse(left['eligible_for_execution'])

    def test_future_bar_never_changes_predecision_lifecycle(self):
        data = bars([10,11,14,12,11,13,12])
        decision = data[-1]['close_time']
        expected = build_inventory(data, decision, 'long')
        future = dict(data[-1], open_time=7*HOUR, close_time=8*HOUR-1, high=100, close=99)
        self.assertEqual(build_inventory(data+[future], decision, 'long'), expected)

    def test_gap_duplicate_missing_latest_and_nonfinite_fail_closed(self):
        data = bars([10,11,14,12,11,13,12]);decision=data[-1]['close_time']
        bad = copy.deepcopy(data);bad[2]['high']=float('nan')
        for rows in (data[:2]+data[3:],data+[data[0]],data[:-1],bad):
            with self.assertRaises(ValueError):build_inventory(rows,decision,'long')

    def test_no_unbroken_barrier_is_unknown_not_infinite_room(self):
        data = bars([10,11,14,12,11,16,13], [9,10,13,11,10,15,12]);decision=data[-1]['close_time']
        inventory = [r for r in build_inventory(data,decision,'long') if r['price']==14]
        result = compare_room(inventory,side='long',reference=12,risk_distance=1,
                              context_time=decision,as_of_ms=decision,minimum_room_r=2.25)
        self.assertIsNone(result['UNBROKEN_ONLY_HYPOTHESIS']['remaining_target_space_r'])
        self.assertEqual(result['UNBROKEN_ONLY_HYPOTHESIS']['geometry_state'],'WAIT_GEOMETRY')

    def test_future_breach_or_wrong_identity_cannot_enter_room(self):
        data=bars([10,11,14,12,11,13,12]);decision=data[-1]['close_time']
        inventory=build_inventory(data,decision,'long')
        for key,value in [('side','short'),('confirmed_at_ms',decision+1),
                          ('last_closed_breach_ms',decision+1),('evaluated_at_ms',decision-1)]:
            changed=copy.deepcopy(inventory);changed[0][key]=value
            with self.assertRaises(ValueError):
                compare_room(changed,side='long',reference=12,risk_distance=1,
                             context_time=decision,as_of_ms=decision,minimum_room_r=2.25)
