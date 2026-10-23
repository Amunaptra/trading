import copy
import unittest

from research_lab.cpc_successor_v1.entry_market_join_v2 import join_entry_market
from research_lab.cpc_successor_v1.tests.test_entry_window_v2 import fixture, POLICY


def inputs(side='long'):
    structure,bars,barriers=fixture(side)
    end=bars[-1]['close_time'];now=end+200
    receipts=[dict(b,schema_version='CPCSuccessorClosed5mReceiptV2',symbol='AAAUSDT',
        timeframe='5m',market_environment='binance_usdm_public',closed=True,
        runtime_authority='NONE',execution_authority='NONE',source_ref=f'fixture:{i}',
        event_time_ms=b['close_time']+1,received_at_ms=b['close_time']+100)
        for i,b in enumerate(bars)]
    bid,ask=(101.99,102.01) if side=='long' else (97.99,98.01)
    quote=dict(symbol='AAAUSDT',market_environment='binance_usdm_public',
        best_bid=bid,best_ask=ask,observed_at_ms=now,source_ref='fixture:quote')
    depth=dict(symbol='AAAUSDT',market_environment='binance_usdm_public',
        bids=[[bid,100]],asks=[[ask,100]],observed_at_ms=now,source_ref='fixture:depth')
    fee=dict(symbol='AAAUSDT',execution_environment='binance_futures_demo',
        taker_rate=.0005,observed_at_ms=now,source_ref='fixture:fee')
    return dict(structure=structure,receipts=receipts,barriers=barriers,policy=POLICY,
        quote=quote,depth=depth,commission=fee,as_of_ms=now,
        max_close_delay_ms=1000,notional_usdt=100)


class EntryMarketJoinTests(unittest.TestCase):
    def test_long_short_current_book_cost_join_without_execution(self):
        for side in ('long','short'):
            args=inputs(side);r=join_entry_market(**args)
            self.assertEqual(r['status'],'ENTRY_MARKET_WINDOW_OBSERVED',r)
            self.assertFalse(r['eligible_for_execution'])
            self.assertFalse(r['economic_validation'])
            self.assertEqual(r['execution_authority'],'NONE')
            self.assertGreater(r['cost']['estimated_cost_r'],0)
            sign=1 if side=='long' else -1
            g=r['current_geometry'];e=r['entry']
            self.assertEqual(g['stop_price'],e['stop_price'])
            self.assertEqual(g['target_price'],e['target_price'])
            self.assertAlmostEqual(g['risk_distance'],sign*(g['entry_vwap']-g['stop_price']))
            self.assertAlmostEqual(g['gross_target_r'],sign*(g['target_price']-g['entry_vwap'])/g['risk_distance'])

    def test_late_worse_entry_does_not_move_target_to_restore_reward(self):
        for side in ('long','short'):
            args=inputs(side);price=105.5 if side=='long' else 94.5
            args['quote'].update(best_bid=price-.01,best_ask=price+.01)
            args['depth'].update(bids=[[price-.01,100]],asks=[[price+.01,100]])
            r=join_entry_market(**args)
            self.assertEqual(r['status'],'WAIT_MARKET_GEOMETRY',r)
            self.assertIn('current_net_target_r_below_floor',r['reason_codes'])
            self.assertLess(r['current_geometry']['gross_target_r'],2)
            self.assertEqual(r['current_geometry']['target_price'],r['entry']['target_price'])

    def test_source_stale_conflicting_or_demo_fails_closed(self):
        for change in ('stale','conflict','demo'):
            args=inputs()
            if change=='stale':args['as_of_ms']+=2000
            elif change=='demo':args['receipts'][-1]['market_environment']='binance_futures_demo'
            else:args['receipts'].append(dict(args['receipts'][-1],close=101.5))
            self.assertEqual(join_entry_market(**args)['status'],'UNAVAILABLE')

    def test_current_book_below_level_or_beyond_target_rejects(self):
        for price,reason in ((100,'current_book_lost_frozen_breakout'),(109,'current_book_outside_fixed_stop_target')):
            args=inputs();args['quote'].update(best_bid=price-.01,best_ask=price+.01)
            args['depth'].update(bids=[[price-.01,100]],asks=[[price+.01,100]])
            r=join_entry_market(**args)
            self.assertEqual(r['status'],'UNAVAILABLE',r)
            self.assertIn(reason,r['reason_codes'])

    def test_cost_gate_applies_and_old_book_cannot_join_new_close(self):
        args=inputs();args['commission']['taker_rate']=.05
        self.assertIn('current_cost_r_above_ceiling',join_entry_market(**args)['reason_codes'])
        args=inputs();args['quote']['observed_at_ms']=args['receipts'][-1]['close_time']-1
        self.assertIn('quote_predates_current_closed_5m',join_entry_market(**args)['reason_codes'])

    def test_waiting_for_pattern_does_not_invent_cost_geometry(self):
        args=inputs();args['receipts'][-1].update(close=100,high=101)
        r=join_entry_market(**args)
        self.assertEqual(r['status'],'WAIT_BREAKOUT')
        self.assertNotIn('cost',r)

    def test_future_fee_and_cross_environment_book_reject(self):
        args=inputs();args['commission']['observed_at_ms']+=1
        self.assertEqual(join_entry_market(**args)['status'],'UNAVAILABLE')
        args=inputs();args['quote']['market_environment']='binance_futures_demo'
        self.assertIn('entry_market_not_public',join_entry_market(**args)['reason_codes'])

    def test_legacy_geometry_failure_does_not_become_a_market_pass(self):
        args=inputs();args['barriers'][0]['price']=102.5
        r=join_entry_market(**args)
        self.assertEqual(r['status'],'WAIT_MARKET_GEOMETRY')
        self.assertIn('insufficient_remaining_target_space',r['reason_codes'])

    def test_result_is_deterministic_and_inputs_immutable(self):
        args=inputs();before=copy.deepcopy(args)
        self.assertEqual(join_entry_market(**args),join_entry_market(**args))
        self.assertEqual(args,before)
