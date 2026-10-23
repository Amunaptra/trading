"""Offline safety checks for actual-Demo QA wrappers; never use credentials."""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

try:
    from test_successor_full_universe_demo import cleanup_owned_test
    from test_successor_full_lost_ack_demo import LostAckConsumer
    from test_successor_full_ui_demo import matched_ui_position
except ModuleNotFoundError:
    from tools.test_successor_full_universe_demo import cleanup_owned_test
    from tools.test_successor_full_lost_ack_demo import LostAckConsumer
    from tools.test_successor_full_ui_demo import matched_ui_position
from execution_layer_v4.successor_demo_consumer_v2 import Consumer
from research_lab.cpc_successor_v1.signal_plan_v2 import ENGINE
from execution_layer_v4.ui.app import normalize_order


class QaHelperSafetyTests(unittest.TestCase):
    def cleanup_owner(self):
        gateway=Mock()
        gateway.position.return_value={'positionAmt':'0'}
        gateway.find_exit.return_value={'status':'FILLED'}
        gateway.client.open_algo_orders.return_value={'ok':True,'data':[{'algoId':7},{'algoId':99}]}
        ledger=Mock();ledger.active.return_value=[]
        return SimpleNamespace(full_test_plan={'candidate_id':'controlled'},
            full_test_owned_row=dict(candidate_id='controlled',symbol='ETHUSDT',state='FILLED',
                entry_order={'side':'SELL'},verified_protection=[{'algoId':7},{'algoId':8}]),
            gateway=gateway,ledger=ledger)

    def test_uncertain_cancel_is_claimed_before_transport_and_not_repeated(self):
        owner=self.cleanup_owner()
        def cancel(**kwargs):
            self.assertIn(kwargs['algo_id'],owner.full_test_cancel_attempts)
            return {'ok':False,'error':{'code':'UNKNOWN'}}
        owner.gateway.client.cancel_algo_order.side_effect=cancel
        for _ in range(2):
            result=cleanup_owned_test(owner)
            self.assertEqual(result['status'],'FLAT_OWN_LEG_CANCEL_UNCERTAIN_NO_RETRY')
        owner.gateway.client.cancel_algo_order.assert_called_once_with(symbol='ETHUSDT',algo_id=7)
        self.assertEqual(owner.full_test_cancel_attempts,{7})
        owner.gateway.emergency_close.assert_not_called()
        owner.ledger.save_closure.assert_not_called()

    def test_cancel_exception_preserves_claim_for_next_cleanup(self):
        owner=self.cleanup_owner()
        owner.gateway.client.cancel_algo_order.side_effect=TimeoutError('local fixture lost cancel ACK')
        with self.assertRaises(TimeoutError):cleanup_owned_test(owner)
        self.assertEqual(owner.full_test_cancel_attempts,{7})
        result=cleanup_owned_test(owner)
        self.assertEqual(result['status'],'FLAT_OWN_LEG_CANCEL_UNCERTAIN_NO_RETRY')
        self.assertEqual(owner.gateway.client.cancel_algo_order.call_count,1)

    def lost_ack_owner(self, transport):
        gateway=SimpleNamespace(submit_entry=transport)
        def init(instance,*args,**kwargs):instance.gateway=gateway
        with patch.object(Consumer,'__init__',init):return LostAckConsumer('NO_LIVE_ROOT')

    def test_local_ack_discard_exactly_one_transport_and_second_blocked_before_post(self):
        transport=Mock(return_value={'ok':True,'data':{'orderId':42}})
        owner=self.lost_ack_owner(transport)
        with self.assertRaisesRegex(TimeoutError,'controlled_local_ack_discard'):
            owner.gateway.submit_entry({'symbol':'ETHUSDT'})
        with self.assertRaisesRegex(ValueError,'second_actual_entry_post_forbidden_before_transport'):
            owner.gateway.submit_entry({'symbol':'ETHUSDT'})
        transport.assert_called_once()
        self.assertEqual((owner.actual_entry_submit_calls,owner.local_ack_discards),(1,1))

    def test_real_transport_uncertainty_also_blocks_second_post(self):
        transport=Mock(side_effect=TimeoutError('local fixture actual transport uncertainty'))
        owner=self.lost_ack_owner(transport)
        with self.assertRaises(TimeoutError):owner.gateway.submit_entry({})
        with self.assertRaisesRegex(ValueError,'before_transport'):owner.gateway.submit_entry({})
        self.assertEqual(transport.call_count,1)
        self.assertEqual((owner.actual_entry_submit_calls,owner.local_ack_discards),(1,0))

    def ui_fixture(self):
        plan=dict(symbol='ETHUSDT',side='short',stop_price='101',target_price='98')
        legs=[dict(symbol='ETHUSDT',algoId=7,clientAlgoId='v4stop_42',side='BUY',
            orderType='STOP_MARKET',algoStatus='NEW',reduceOnly=True,triggerPrice='101'),
            dict(symbol='ETHUSDT',algoId=8,clientAlgoId='v4tp1_42',side='BUY',
            orderType='TAKE_PROFIT_MARKET',algoStatus='NEW',reduceOnly=True,triggerPrice='98')]
        owned=dict(entry_order=dict(avgPrice='100',executedQty='1'),verified_protection=legs)
        position=dict(symbol='ETHUSDT',side='short',qty='1',engine=ENGINE,state='PROTECTED_OPEN',
            entry_actual='100',stop_actual='101',tp1_plan='98',stop_order_count=1,tp_order_count=1)
        return dict(positions=[position],open_orders=[normalize_order(leg) for leg in legs]),owned,plan

    def test_actual_normalized_ui_geometry_and_algo_ids_required(self):
        snapshot,owned,plan=self.ui_fixture()
        self.assertEqual(matched_ui_position(snapshot,owned,plan),snapshot['positions'][0])
        for change in (dict(symbol='BTCUSDT'),dict(side='long'),dict(engine='retired_engine'),
                       dict(state='UNMATCHED_EXCHANGE_POSITION'),dict(stale_exchange_read=True),
                       dict(qty='2'),dict(entry_actual='100.1'),dict(stop_actual=None),dict(tp1_plan='97'),
                       dict(stop_order_count=0),dict(tp_order_count=0)):
            bad=deepcopy(snapshot);bad['positions'][0].update(change)
            self.assertIsNone(matched_ui_position(bad,owned,plan),change)
        for change in (dict(order_id=99),dict(client_order_id='other'),dict(symbol='BTCUSDT'),
                       dict(status='CANCELED'),dict(side='SELL'),dict(type='MARKET'),
                       dict(reduce_only=False),dict(stop_price='102')):
            bad=deepcopy(snapshot);bad['open_orders'][0].update(change)
            self.assertIsNone(matched_ui_position(bad,owned,plan),change)
        bad=deepcopy(snapshot);bad['open_orders'].pop()
        self.assertIsNone(matched_ui_position(bad,owned,plan))
        self.assertIsNone(matched_ui_position(snapshot,dict(owned,verified_protection=[]),plan))

    def test_short_signed_position_amount_matches_positive_executed_quantity(self):
        snapshot,owned,plan=self.ui_fixture()
        snapshot['positions'][0]['qty']='-0.036'
        owned['entry_order']['executedQty']='0.036'
        self.assertEqual(matched_ui_position(snapshot,owned,plan),snapshot['positions'][0])
        snapshot['positions'][0]['side']='long'
        self.assertIsNone(matched_ui_position(snapshot,owned,plan))
        snapshot['positions'][0].update(side='short',qty='-0.035')
        self.assertIsNone(matched_ui_position(snapshot,owned,plan))


if __name__=='__main__':unittest.main()
