"""Source-branch ownership tests; no thresholds fitted or exchange calls."""
import copy
import importlib.util
import unittest
from tools.test_successor_semantic_planner import ROOT,CANDIDATE_POLICY
from research_lab.cpc_successor_v1.setup_owner_v3 import (VERSION as OWNER_VERSION,
    create_owner,consume_bar,refresh_context,checkpoint,restore_checkpoint)
from research_lab.cpc_successor_v1.tests.test_entry_window_v2 import fixture

OWNER_POLICY={**CANDIDATE_POLICY,'policy_id':'cpc_successor_owned_semantic_research_20261010',
    'setup_owner_contract':OWNER_VERSION}


def builder():
    path=ROOT/'tmp/successor_semantic_contract/entry_window_v2.py'
    spec=importlib.util.spec_from_file_location('research_lab.cpc_successor_v1.entry_window_owned_candidate',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.build_entry_window


class OwnedPlannerTests(unittest.TestCase):
    def owner(self,side='long'):
        structure,bars,barriers=fixture(side)
        seed=[b for b in bars if b['close_time']<=structure['decision_time']]
        state=create_owner(structure['symbol'],side,seed,context_close=structure['decision_time'],
            as_of_ms=structure['decision_time'])
        for row in bars[len(seed):]:state=consume_bar(state,row,as_of_ms=row['close_time'])
        return structure,bars,barriers,state

    def run_plan(self,s,b,p,state,policy=OWNER_POLICY):
        return builder()(structure=s,closed_5m_bars=b,barriers=p,policy=policy,
            as_of_ms=b[-1]['close_time'],setup_owner=state)

    def append(self,bars,state,index,o,h,l,c):
        row=dict(open_time=index*300000,close_time=(index+1)*300000-1,open=o,high=h,low=l,close=c)
        bars.append(row)
        return consume_bar(state,row,as_of_ms=row['close_time'])

    def test_same_first_break_geometry_both_sides(self):
        for side in ('long','short'):
            s,b,p,state=self.owner(side)
            old=builder()(structure=s,closed_5m_bars=b,barriers=p,policy=CANDIDATE_POLICY,as_of_ms=b[-1]['close_time'])
            new=self.run_plan(s,b,p,state)
            for key in ('status','route','signal_reference','stop_price','target_price','risk_distance','entry_extension_r'):
                self.assertEqual(old[key],new[key])
            self.assertFalse(new['eligible_for_execution'])

    def test_hour_refresh_no_longer_creates_new_first_break(self):
        s,b,p,state=self.owner()
        for i in range(13,24):state=self.append(b,state,i,102,105,102,104)
        state=self.append(b,state,24,104,107,104,106)
        decision=24*300000-1;s=dict(s,decision_time=decision,source_1h_close=decision)
        state=refresh_context(state,decision,as_of_ms=b[-1]['close_time'])
        hourly=builder()(structure=s,closed_5m_bars=b,barriers=p,policy=CANDIDATE_POLICY,as_of_ms=b[-1]['close_time'])
        owned=self.run_plan(s,b,p,state)
        self.assertTrue(hourly['pattern_observed'])
        self.assertEqual('CLOSED_5M_BREAKOUT',hourly['route'])
        self.assertEqual('WAIT_RETEST',owned['status'])
        self.assertEqual('CONTINUING_OLD_CROSS',owned['pattern_wait_reason'])
        self.assertNotEqual(hourly['frozen_breakout_level'],owned['frozen_breakout_level'])

    def test_separate_retest_can_resume_across_hour_without_reseeding(self):
        s,b,p,state=self.owner()
        for i in range(13,24):state=self.append(b,state,i,102,105,102,104)
        identity=state.state.setup_id
        state=self.append(b,state,24,104,105,100.5,102)
        state=refresh_context(state,24*300000-1,as_of_ms=b[-1]['close_time'])
        state=self.append(b,state,25,102,107,101.5,106)
        s=dict(s,decision_time=24*300000-1,source_1h_close=24*300000-1)
        out=self.run_plan(s,b,p,state)
        self.assertEqual('CLOSED_5M_RETEST_RECLAIM',out['route'])
        self.assertEqual(identity,out['setup_lifecycle']['setup_id'])
        self.assertEqual(13*300000-1,out['first_breakout_close_time'])

    def test_restart_preserves_plan_geometry(self):
        s,b,p,state=self.owner()
        recovered=restore_checkpoint(checkpoint(state),as_of_ms=b[-1]['close_time'])
        self.assertEqual(self.run_plan(s,b,p,state),self.run_plan(s,b,p,recovered))

    def test_unbound_owner_policy_and_stale_clock_rejected(self):
        s,b,p,state=self.owner()
        self.assertEqual(['setup_owner_policy_unbound'],self.run_plan(s,b,p,state,CANDIDATE_POLICY)['reason_codes'])
        s=copy.deepcopy(s);s['source_1h_close']+=3600000
        self.assertEqual('UNAVAILABLE',self.run_plan(s,b,p,state)['status'])


if __name__=='__main__':unittest.main()
