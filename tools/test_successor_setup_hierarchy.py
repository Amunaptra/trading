import unittest
from dataclasses import replace
from research_lab.cpc_successor_v1 import setup_hierarchy_v3 as h
from research_lab.cpc_successor_v1.impulse_origin_v3 import Turn
from tools import test_successor_impulse_origin as fixtures
from tools.test_successor_impulse_origin import bar


class HierarchyTests(unittest.TestCase):
    def seeded(self,side='long'):
        s=h.Observer(fixtures.OriginTests().seeded(side))
        return h.advance(s,bar(5,106 if side=='long' else 94),as_of_ms=1799999)

    def birth_child(self,state,side='long'):
        state=h.advance(state,bar(6,110 if side=='long' else 90),as_of_ms=2099999)
        state=h.advance(state,bar(7,109 if side=='long' else 91),as_of_ms=2399999)
        state=h.advance(state,bar(8,110 if side=='long' else 90),as_of_ms=2699999)
        turns=(Turn('HIGH',112,2099999,2399999),Turn('LOW',108,2399999,2699999))
        if side=='short':turns=(Turn('LOW',88,2099999,2399999),Turn('HIGH',92,2399999,2699999))
        state=replace(state,parent=replace(state.parent,turns=turns))
        return h.advance(state,bar(9,113 if side=='long' else 87),as_of_ms=2999999)

    def test_child_keeps_parent_and_has_own_origin(self):
        parent=self.seeded();state=self.birth_child(parent)
        self.assertEqual(state.parent.long.identity,parent.parent.long.identity)
        self.assertNotEqual(state.long_child.identity,state.parent.long.identity)
        self.assertEqual(state.long_child.parent_id,state.parent.long.identity)
        self.assertEqual(state.long_child.structural_class,'PROGRESSIVE')
        self.assertEqual(h.evidence(state,'long')['child_age_bars'],0)

    def test_mirror_short(self):
        state=self.birth_child(self.seeded('short'),'short')
        self.assertIsNotNone(state.short_child);self.assertIsNone(state.long_child)
        self.assertEqual(state.short_child.structural_class,'PROGRESSIVE')

    def test_failed_child_does_not_fail_parent_or_resurrect(self):
        state=self.birth_child(self.seeded());identity=state.long_child.identity
        state=h.advance(state,bar(10,107),as_of_ms=3299999)
        self.assertIsNone(state.parent.long.failed_at);self.assertEqual(state.long_child.failure_reason,'CHILD_ORIGIN_FAILED')
        state=h.advance(state,bar(11,114),as_of_ms=3599999)
        self.assertEqual(state.long_child.identity,identity);self.assertIsNotNone(state.long_child.failed_at)

    def test_parent_failure_propagates_context_not_trade_exit(self):
        state=self.birth_child(self.seeded());state=h.advance(state,bar(10,94),as_of_ms=3299999)
        self.assertEqual(state.long_child.failure_reason,'PARENT_ORIGIN_FAILED')
        self.assertFalse(h.evidence(state,'long')['context_replacement_is_trade_exit'])

    def test_hour_stop_regime_does_not_reset_child(self):
        state=self.birth_child(self.seeded());identity=state.long_child.identity
        for n in range(10,15):
            raw=dict(bar(n,114),decision_time=n,stop_price=n,target_price=n,regime='new')
            state=h.advance(state,raw,as_of_ms=raw['close_time'])
        self.assertEqual(state.long_child.identity,identity)
        self.assertEqual(h.evidence(state,'long')['child_age_bars'],5)

    def test_same_clock_duplicate_and_conflict(self):
        state=self.birth_child(self.seeded())
        self.assertEqual(h.advance(state,bar(9,113),as_of_ms=2999999),state)
        with self.assertRaises(ValueError):h.advance(state,bar(9,115),as_of_ms=2999999)

    def test_classes_are_labels_not_rejection_rules(self):
        reference=self.seeded().parent.long
        self.assertEqual(h.structure_class('long',Turn('LOW',94,1,2),Turn('HIGH',104,0,1),reference),'REGRESSIVE')
        self.assertEqual(h.structure_class('long',Turn('LOW',96,1,2),Turn('HIGH',104,0,1),reference),'MIXED_OR_EQUAL')

    def test_old_pair_cannot_make_child(self):
        state=self.seeded();state=h.advance(state,bar(6,104),as_of_ms=2099999)
        state=h.advance(state,bar(7,106),as_of_ms=2399999)
        self.assertIsNone(state.long_child)

    def test_new_child_preserves_parent_and_links_predecessor(self):
        state=self.birth_child(self.seeded());first=state.long_child
        for n in range(10,14):state=h.advance(state,bar(n,114),as_of_ms=(n+1)*300000-1)
        turns=(Turn('HIGH',117,3299999,3899999),Turn('LOW',112,3599999,4199999))
        state=replace(state,parent=replace(state.parent,turns=turns))
        state=h.advance(state,bar(14,118),as_of_ms=4499999)
        self.assertEqual(state.long_child.sequence,2)
        self.assertEqual(state.long_child.predecessor_id,first.identity)
        self.assertEqual(state.long_child.parent_id,first.parent_id)
        self.assertTrue(any(e['kind']=='CHILD_SUPERSEDED_CONTEXT_NOT_TRADE_EXIT' for e in state.events))

    def test_future_turn_cannot_birth_child(self):
        state=self.seeded()
        for n in range(6,9):state=h.advance(state,bar(n,110),as_of_ms=(n+1)*300000-1)
        turns=(Turn('HIGH',112,2099999,2399999),Turn('LOW',108,2399999,3299999))
        state=replace(state,parent=replace(state.parent,turns=turns))
        state=h.advance(state,bar(9,113),as_of_ms=2999999)
        self.assertIsNone(state.long_child)


if __name__=='__main__':unittest.main()
