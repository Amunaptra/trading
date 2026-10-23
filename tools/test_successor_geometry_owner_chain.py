"""Isolated geometry-owner/planner/plan chain, with no financial authority."""
import copy
import importlib
import json
import os
from pathlib import Path
import sys
import types
import unittest
from decimal import Decimal
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
STAGE=ROOT/'tmp/successor_setup_geometry'
BASE=Path(os.environ.get('SUCCESSOR_CONTRACT_BASELINE_ROOT') or ROOT)
POLICY_PATH=Path(os.environ.get('SUCCESSOR_GEOMETRY_POLICY_PATH') or BASE/'tmp/successor_semantic_contract/candidate_policy.json')
name='successor_geometry_chain_stage'
package=types.ModuleType(name);package.__path__=[str(STAGE),str(BASE/'research_lab/cpc_successor_v1')]
sys.modules[name]=package
owner=importlib.import_module(name+'.setup_owner_v3')
planner=importlib.import_module(name+'.entry_window_v2')
signals=importlib.import_module(name+'.signal_plan_v2')
intent=importlib.import_module(name+'.successor_v4_intent_v2')
FIVE=300000


def bar(i,o=100,h=101,l=99,c=100,side='long'):
    if side=='short':o,h,l,c=200-o,200-l,200-h,200-c
    return dict(open_time=i*FIVE,close_time=(i+1)*FIVE-1,open=o,high=h,low=l,close=c)


def scenario(side='long',long_leg=True,symbol='TESTUSDT'):
    seed=[bar(i,side=side) for i in range(12)]
    state=owner.create_owner(symbol,side,seed,context_close=12*FIVE-1,as_of_ms=12*FIVE-1)
    events=[bar(12,100,104,100,103,side),bar(13,103,104,100.5,102,side)]
    end=44 if long_leg else 17
    events.extend(bar(i,102.2,103,101.5,102.2,side) for i in range(14,end))
    events.append(bar(end,102.2,106,102,105,side))
    states=[]
    for b in events:
        state=owner.consume_bar(state,b,as_of_ms=b['close_time']);states.append(state)
    context=((state.state.last_bar.close_time+1)//3600000)*3600000-1
    state=owner.refresh_context(state,context,as_of_ms=state.state.last_bar.close_time)
    structure=dict(schema_version='CPCSuccessorCausalStructureV1',symbol=symbol,side=side,
        decision_time=context,source_1h_close=context,closed_bar_only=True,status='EVIDENCE_READY',
        runtime_authority='NONE',execution_authority='NONE',regime={},liquidity_context={'quote_volume_24h':20000000})
    policy=json.loads(POLICY_PATH.read_text())
    policy.update(policy_id='cpc_successor_owned_correction_geometry_research_20261010',
        setup_lifecycle_contract='CPCSuccessorSetupLifecycleV3.0.1-geometry-research',setup_owner_contract=owner.VERSION,
        stop_geometry_contract='ENTIRE_COMPLETED_CORRECTION_V3')
    barriers=[dict(price=120 if side=='long' else 80,confirmed_at_ms=context)]
    return state,states,structure,policy,barriers


def plan(state,s,policy,barriers):
    return planner.build_owned_entry_window(structure=s,setup_owner=state,barriers=barriers,
        policy=policy,as_of_ms=state.state.last_bar.close_time)


class GeometryOwnerChainTests(unittest.TestCase):
    def test_sealed_signal_binding_and_full_partial_fill_preserve_stop_source(self):
        from execution_layer_v4.tests.test_successor_demo_binding_v2 import fixture,MEMBERSHIP
        from execution_layer_v4.src import successor_demo_binding_v2 as binding_module
        from research_lab.cpc_successor_v1 import entry_market_join_v2 as join_module
        for side in ('long','short'):
            for partial,retest in ((False,False),(True,False),(False,True),(True,True)):
                args,_,binding_args=fixture(side)
                p=json.loads(POLICY_PATH.read_text())
                p.update(policy_id='cpc_successor_owned_correction_geometry_research_20261010',
                    setup_lifecycle_contract='CPCSuccessorSetupLifecycleV3.0.1-geometry-research',
                    setup_owner_contract=owner.VERSION,stop_geometry_contract='ENTIRE_COMPLETED_CORRECTION_V3')
                args['policy']=p
                ready_owner=None
                if retest:
                    ready_owner,_,s,p,barriers=scenario(side,symbol='ARPAUSDT')
                    now=ready_owner.state.last_bar.close_time+200
                    args.update(structure=s,barriers=barriers,policy=p,as_of_ms=now)
                    args['receipts']=[dict(args['receipts'][-1],**vars(b),
                        open_time=b.close_time-FIVE+1,
                        event_time_ms=b.close_time+1,received_at_ms=b.close_time+100)
                        for b in ready_owner.recent]
                    price=ready_owner.state.last_bar.close
                    args['quote'].update(best_bid=price-.01,best_ask=price+.01,observed_at_ms=now)
                    args['depth'].update(bids=[[price-.01,100]],asks=[[price+.01,100]],observed_at_ms=now)
                    args['commission']['observed_at_ms']=now
                    binding_args.update(now_ms=now,quote=dict(args['quote'],market_environment='binance_futures_demo',ok=True))
                    binding_args['compatibility']['observed_at_ms']=now
                    binding_args['reservation']['reserved_at_ms']=now
                def produce(**kw):
                    if ready_owner is not None:
                        return planner.build_entry_window(**kw,setup_owner=ready_owner)
                    s=kw['structure'];decision=s['decision_time']
                    seed=[b for b in kw['closed_5m_bars'] if b['close_time']<=decision][-12:]
                    state=owner.create_owner(s['symbol'],side,seed,context_close=decision,as_of_ms=decision)
                    for b in kw['closed_5m_bars']:
                        if decision<b['close_time']<=kw['as_of_ms']:state=owner.consume_bar(state,b,as_of_ms=b['close_time'])
                    return planner.build_entry_window(**kw,setup_owner=state)
                with patch.object(join_module,'build_entry_window',produce):joined=join_module.join_entry_market(**args)
                self.assertEqual(joined['status'],'ENTRY_MARKET_WINDOW_OBSERVED',joined)
                prepared=signals.prepare_signal_plan(joined=joined,membership=MEMBERSHIP,policy=p,now_ms=args['as_of_ms'])
                self.assertEqual(prepared['status'],'SIGNAL_PLAN_DRAFT_READY',prepared)
                signal=prepared['plan'];binding_args['signal_plan']=signal
                binding_args['reservation'].update(candidate_id=signal['candidate_id'],signal_plan_hash=signal['plan_hash'],expires_at_ms=signal['expires_at_ms'])
                if retest:
                    self.assertEqual(signal['setup_provenance']['stop_geometry']['origin'],'COMPLETED_RETEST_LEG_ADVERSE_EXTREME')
                with patch.object(binding_module,'validate_signal_plan',signals.validate_signal_plan):
                    binding=binding_module.prepare_demo_binding(**binding_args)['binding']
                req=binding['entry_request'];qty=Decimal(req['quantity'])/(2 if partial else 1)
                order=dict(symbol=req['symbol'],side=req['side'],type='LIMIT',timeInForce='IOC',
                    status='EXPIRED' if partial else 'FILLED',orderId=123,positionSide='BOTH',
                    clientOrderId=req['newClientOrderId'],origQty=req['quantity'],executedQty=str(qty),avgPrice=req['price'])
                position=dict(symbol=req['symbol'],positionSide='BOTH',entryPrice=req['price'],
                    positionAmt=str(qty*(1 if side=='long' else -1)))
                filled=intent.build_verified_fill_intent(signal_plan=signal,binding=binding,order=order,
                    position=position,submitted_at_ms=binding_args['now_ms'])
                self.assertEqual(filled['status'],'VERIFIED_FILL_INTENT_READY',filled)
                source=filled['intent']['source_plan']
                self.assertEqual(source['setup_provenance']['stop_geometry'],signal['setup_provenance']['stop_geometry'])
                self.assertEqual(source['stop'],signal['stop_price'])
                self.assertEqual(source['tp1'],signal['target_price'])
                self.assertEqual(signal['expires_at_ms'],binding['expires_at_ms'])

    def test_entire_leg_replaces_recent_stop_both_sides(self):
        for side,expected in (('long',100.5),('short',99.5)):
            state,_,s,p,b=scenario(side)
            out=plan(state,s,p,b)
            self.assertEqual(out['status'],'ENTRY_WINDOW_OBSERVED',out)
            self.assertEqual(out['stop_price'],expected)
            recent=min(x.low for x in state.recent[-3:]) if side=='long' else max(x.high for x in state.recent[-3:])
            self.assertNotEqual(recent,expected)
            self.assertFalse(out['economic_validation'])

    def test_restore_every_bar_and_bounded_recent_history(self):
        for side in ('long','short'):
            final,states,s,p,b=scenario(side)
            for state in states:
                restored=owner.restore_checkpoint(owner.checkpoint(state),as_of_ms=state.state.last_bar.close_time)
                self.assertEqual(state,restored)
            self.assertEqual(len(final.recent),24)
            recovered=owner.restore_checkpoint(owner.checkpoint(final),as_of_ms=final.state.last_bar.close_time)
            self.assertEqual(plan(final,s,p,b),plan(recovered,s,p,b))

    def test_old_schema_or_forged_extreme_not_reconstructed(self):
        state,_,_,_,_=scenario(long_leg=False)
        payload=owner.checkpoint(state);payload['schema_version']='CPCSuccessorSetupOwnerV3.1.0-research'
        payload['checkpoint_sha256']=owner.digest({k:v for k,v in payload.items() if k!='checkpoint_sha256'})
        with self.assertRaisesRegex(ValueError,'contract'):owner.restore_checkpoint(payload,as_of_ms=state.state.last_bar.close_time)
        payload=owner.checkpoint(state);payload['state']['completed_correction_extreme']=101
        payload['checkpoint_sha256']=owner.digest({k:v for k,v in payload.items() if k!='checkpoint_sha256'})
        with self.assertRaisesRegex(ValueError,'extreme_conflict'):owner.restore_checkpoint(payload,as_of_ms=state.state.last_bar.close_time)

    def test_changed_context_does_not_move_geometry(self):
        state,_,_,_,_=scenario()
        at=state.context_close+3600000
        refreshed=owner.refresh_context(state,at,as_of_ms=at)
        self.assertEqual(state.state,refreshed.state)
        self.assertEqual(state.state.setup_id,refreshed.state.setup_id)

    def test_policy_requires_explicit_geometry_contract(self):
        state,_,s,p,b=scenario();del p['stop_geometry_contract']
        self.assertEqual(plan(state,s,p,b)['reason_codes'],['setup_owner_policy_unbound'])

    def test_signal_provenance_checks_stop_and_completed_leg(self):
        state,_,s,p,b=scenario();out=plan(state,s,p,b)
        provenance=dict(planner_version=out['version'],setup_contract=p['setup_lifecycle_contract'],
            entry_policy_sha256=out['entry_policy_sha256'],policy_id=p['policy_id'],route=out['route'],
            setup_lifecycle=out['setup_lifecycle'],setup_owner_contract=p['setup_owner_contract'],
            setup_owner=out['setup_owner'],stop_geometry=out['stop_geometry'])
        args=dict(symbol='TESTUSDT',side='long',close=state.state.last_bar.close_time,
            policy_hash=out['entry_policy_sha256'],stop_price=out['stop_price'])
        signals.validate_setup_provenance(provenance,**args)
        with self.assertRaisesRegex(ValueError,'correction_mismatch'):
            signals.validate_setup_provenance(provenance,**dict(args,stop_price=101.5))
        bad=copy.deepcopy(provenance);bad['stop_geometry']['correction_started']+=FIVE
        with self.assertRaisesRegex(ValueError,'correction_mismatch'):signals.validate_setup_provenance(bad,**args)

if __name__=='__main__':unittest.main()
