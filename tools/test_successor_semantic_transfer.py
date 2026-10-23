"""Pure staged plan/adapter/fill transfer; synthetic fills, no exchange proof."""
import copy
import importlib.util
import sys
import unittest
from decimal import Decimal
from unittest.mock import patch

from tools.test_successor_semantic_planner import ROOT,CANDIDATE_POLICY,staged_builder
from execution_layer_v4.tests.test_successor_demo_binding_v2 import fixture,MEMBERSHIP
from execution_layer_v4.src.successor_demo_binding_v2 import prepare_demo_binding
from execution_layer_v4.src import successor_demo_binding_v2 as binding_module
from research_lab.cpc_successor_v1 import entry_market_join_v2 as join_module
from research_lab.cpc_successor_v1.setup_owner_v3 import create_owner,consume_bar
from tools.test_successor_owned_planner import OWNER_POLICY


def load_staged(name,filename):
    spec=importlib.util.spec_from_file_location(name,ROOT/'tmp/successor_semantic_contract'/filename)
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module
    spec.loader.exec_module(module)
    return module


signal=load_staged('research_lab.cpc_successor_v1.signal_plan_semantic_candidate','signal_plan_v2.py')
intent=load_staged('execution_layer_v4.src.successor_v4_intent_semantic_candidate','successor_v4_intent_v2.py')


def staged_fixture(side='long',owned=False):
    args,old_join,binding_args=fixture(side)
    args=copy.deepcopy(args);args['policy']=copy.deepcopy(OWNER_POLICY if owned else CANDIDATE_POLICY)
    build=staged_builder()
    def produce(**kwargs):
        if owned:
            structure=kwargs['structure'];bars=kwargs['closed_5m_bars'];decision=structure['decision_time']
            seed=[b for b in bars if b['close_time']<=decision][-12:]
            state=create_owner(structure['symbol'],side,seed,context_close=decision,as_of_ms=decision)
            for row in bars:
                if decision<row['close_time']<=kwargs['as_of_ms']:
                    state=consume_bar(state,row,as_of_ms=row['close_time'])
            kwargs['setup_owner']=state
        return build(**kwargs)
    with patch.object(join_module,'build_entry_window',produce):
        joined=join_module.join_entry_market(**args)
    result=signal.prepare_signal_plan(joined=joined,membership=MEMBERSHIP,
        policy=args['policy'],now_ms=args['as_of_ms'])
    if result['status']!='SIGNAL_PLAN_DRAFT_READY':raise AssertionError(result)
    binding_args=copy.deepcopy(binding_args)
    plan=result['plan'];binding_args['signal_plan']=plan
    binding_args['reservation']['candidate_id']=plan['candidate_id']
    binding_args['reservation']['signal_plan_hash']=plan['plan_hash']
    return args,joined,binding_args


class SemanticTransferTests(unittest.TestCase):
    def test_old_join_cannot_be_relabelled_new_policy(self):
        args,joined,_=fixture()
        result=signal.prepare_signal_plan(joined=joined,membership=MEMBERSHIP,
            policy=CANDIDATE_POLICY,now_ms=args['as_of_ms'])
        self.assertEqual('entry_policy_provenance_mismatch',result['reason'])

    def test_numeric_policy_change_without_rebuild_rejected(self):
        args,joined,_=staged_fixture()
        changed=dict(args['policy'],gross_target_r=3)
        result=signal.prepare_signal_plan(joined=joined,membership=MEMBERSHIP,
            policy=changed,now_ms=args['as_of_ms'])
        self.assertEqual('entry_policy_provenance_mismatch',result['reason'])

    def test_legacy_join_legacy_policy_preserved(self):
        args,joined,_=fixture()
        self.assertEqual('SIGNAL_PLAN_DRAFT_READY',signal.prepare_signal_plan(
            joined=joined,membership=MEMBERSHIP,policy=args['policy'],now_ms=args['as_of_ms'])['status'])

    def test_same_close_candidate_identity_unchanged(self):
        for side in ('long','short'):
            old=fixture(side)[2]['signal_plan'];new=staged_fixture(side)[2]['signal_plan']
            self.assertEqual(old['candidate_id'],new['candidate_id'])
            self.assertEqual(old['expires_at_ms'],new['expires_at_ms'])
            self.assertNotEqual(old['plan_hash'],new['plan_hash'])
            for key in ('entry_reference','stop_price','target_price'):
                self.assertEqual(old[key],new[key])

    def test_rehashed_impossible_phase_rejected(self):
        plan=copy.deepcopy(staged_fixture()[2]['signal_plan'])
        plan['setup_provenance']['setup_lifecycle']['phase']='FAILED_RANGE_CROSS'
        plan['plan_hash']=signal.digest({k:v for k,v in plan.items() if k!='plan_hash'})
        self.assertEqual(['setup_route_phase_mismatch'],signal.validate_signal_plan(plan))
        args=staged_fixture()[2];args['signal_plan']=plan
        args['reservation']['signal_plan_hash']=plan['plan_hash']
        with patch.object(binding_module,'validate_signal_plan',signal.validate_signal_plan):
            self.assertEqual('setup_route_phase_mismatch',prepare_demo_binding(**args)['reason'])

    def test_setup_metadata_cannot_be_silently_dropped(self):
        plan=copy.deepcopy(staged_fixture()[2]['signal_plan'])
        del plan['setup_provenance']
        plan['plan_hash']=signal.digest({k:v for k,v in plan.items() if k!='plan_hash'})
        self.assertTrue(signal.validate_signal_plan(plan))

    def test_new_join_cannot_be_downgraded_to_old_policy(self):
        args,joined,_=staged_fixture();old_policy=fixture()[0]['policy']
        result=signal.prepare_signal_plan(joined=joined,membership=MEMBERSHIP,
            policy=old_policy,now_ms=args['as_of_ms'])
        self.assertEqual('entry_policy_provenance_mismatch',result['reason'])

    def test_owned_plan_provenance_survives_fill_intent(self):
        for side in ('long','short'):
            args=staged_fixture(side,owned=True)[2]
            with patch.object(binding_module,'validate_signal_plan',signal.validate_signal_plan):
                binding=prepare_demo_binding(**args)['binding']
            request=binding['entry_request'];qty=request['quantity']
            order=dict(symbol=request['symbol'],side=request['side'],type='LIMIT',timeInForce='IOC',
                status='FILLED',orderId=123,positionSide='BOTH',clientOrderId=request['newClientOrderId'],
                origQty=qty,executedQty=qty,avgPrice=request['price'])
            position=dict(symbol=request['symbol'],positionSide='BOTH',entryPrice=request['price'],
                positionAmt=str(Decimal(qty)*(1 if side=='long' else -1)))
            out=intent.build_verified_fill_intent(signal_plan=args['signal_plan'],binding=binding,
                order=order,position=position,submitted_at_ms=args['now_ms'])
            self.assertEqual('VERIFIED_FILL_INTENT_READY',out['status'],out)
            self.assertEqual(args['signal_plan']['setup_provenance'],out['intent']['source_plan']['setup_provenance'])
            self.assertIn('setup_owner',out['intent']['source_plan']['setup_provenance'])

    def test_owned_metadata_mismatch_is_not_a_legacy_fallback(self):
        args=staged_fixture(owned=True)[2];plan=copy.deepcopy(args['signal_plan'])
        plan['setup_provenance']['setup_owner']['setup_lifecycle']['setup_id']='0'*64
        plan['plan_hash']=signal.digest({k:v for k,v in plan.items() if k!='plan_hash'})
        self.assertEqual(['setup_owner_provenance_mismatch'],signal.validate_signal_plan(plan))

    def test_geometry_provenance_full_partial_both_sides(self):
        for side in ('long','short'):
            for partial in (False,True):
                args=staged_fixture(side)[2]
                with patch.object(binding_module,'validate_signal_plan',signal.validate_signal_plan):
                    binding=prepare_demo_binding(**args)
                self.assertEqual('DEMO_BINDING_DRAFT_READY',binding['status'],binding)
                binding=binding['binding'];request=binding['entry_request']
                qty=Decimal(request['quantity'])/(2 if partial else 1)
                order=dict(symbol=request['symbol'],side=request['side'],type='LIMIT',timeInForce='IOC',
                    status='EXPIRED' if partial else 'FILLED',orderId=123,positionSide='BOTH',
                    clientOrderId=request['newClientOrderId'],origQty=request['quantity'],executedQty=str(qty),avgPrice=request['price'])
                position=dict(symbol=request['symbol'],positionSide='BOTH',entryPrice=request['price'],
                    positionAmt=str(qty*(1 if side=='long' else -1)))
                out=intent.build_verified_fill_intent(signal_plan=args['signal_plan'],binding=binding,
                    order=order,position=position,submitted_at_ms=args['now_ms'])
                self.assertEqual('VERIFIED_FILL_INTENT_READY',out['status'],out)
                source=out['intent']['source_plan'];plan=args['signal_plan']
                self.assertEqual(plan['setup_provenance'],source['setup_provenance'])
                self.assertEqual(plan['stop_price'],source['stop'])
                self.assertEqual(plan['target_price'],source['tp1'])
                self.assertIsNot(plan['setup_provenance'],source['setup_provenance'])


if __name__=='__main__':unittest.main()
