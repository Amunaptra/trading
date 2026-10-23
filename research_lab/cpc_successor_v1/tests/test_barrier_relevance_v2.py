import copy
import unittest
from .test_barrier_inventory_v2 import bars
from . import test_pilot_barrier_review_v2 as pilot_fixtures
from ..barrier_inventory_v2 import build_inventory,HOUR
from ..barrier_relevance_v2 import classify_roles,compare_relevance,CONTRACT_ID
from ..run_barrier_relevance_review_v2 import review,summarize
from ..run_pilot_barrier_review_v2 import analyze

class RelevanceTests(unittest.TestCase):
    def roles(self,closes,highs=None):
        highs=highs or [10,11,14,12,11,16,13,13,13]
        data=bars(highs,closes);decision=data[-1]['close_time']
        original=build_inventory(data,decision,'long')
        return data,original,classify_roles(data,original,side='long',context_time=decision)

    def test_unbroken_level_remains_opposing_even_when_old(self):
        data,inventory,roles=self.roles([9,10,13,11,10,13,12,12,12])
        self.assertEqual(next(r for r in roles if r['price']==14)['role_hypothesis'],'UNBROKEN_OPPOSING_LEVEL')

    def test_return_candle_is_not_a_new_rejection(self):
        data,inventory,roles=self.roles([9,10,13,11,10,15,12,12,12])
        level=next(r for r in roles if r['price']==14)
        self.assertEqual(level['role_hypothesis'],'RETURNED_UNTESTED_LEVEL')
        self.assertEqual(level['last_return_at_ms'],data[6]['close_time'])
        self.assertIsNone(level['last_return_rejection_confirmed_at_ms'])

    def test_later_rejection_reactivates_returned_level(self):
        data=bars([10,11,14,12,11,16,13,15,13],[9,10,13,11,10,15,12,12,12])
        data[7]['open']=13
        original=build_inventory(data,data[-1]['close_time'],'long')
        roles=classify_roles(data,original,side='long',context_time=data[-1]['close_time'])
        level=next(r for r in roles if r['price']==14)
        self.assertEqual(level['role_hypothesis'],'REACTIVATED_OPPOSING_LEVEL')
        self.assertEqual(level['last_return_rejection_confirmed_at_ms'],data[7]['close_time'])

    def test_later_breach_resets_old_rejection_episode(self):
        data=bars([10,11,14,12,11,16,13,15,16,13],[9,10,13,11,10,15,12,12,15,12])
        data[7]['open']=13
        original=build_inventory(data,data[-1]['close_time'],'long')
        level=next(r for r in classify_roles(data,original,side='long',context_time=data[-1]['close_time']) if r['price']==14)
        self.assertEqual(level['role_hypothesis'],'RETURNED_UNTESTED_LEVEL')
        self.assertEqual(level['last_return_at_ms'],data[-1]['close_time'])

    def test_exact_archive_parity_and_future_noninterference(self):
        data,inventory,roles=self.roles([9,10,13,11,10,15,12,12,12]);decision=data[-1]['close_time']
        future=dict(data[-1],open_time=9*HOUR,close_time=10*HOUR-1,high=100,close=99)
        self.assertEqual(classify_roles(data+[future],inventory,side='long',context_time=decision),roles)
        bad=copy.deepcopy(inventory);bad[0]['wick_touch_count']+=1
        with self.assertRaisesRegex(ValueError,'reconstruction_mismatch'):
            classify_roles(data,bad,side='long',context_time=decision)

    def test_unknown_next_level_is_not_infinite_room(self):
        data,inventory,roles=self.roles([9,10,13,11,10,15,12,12,12]);roles=[r for r in roles if r['price']==14]
        result=compare_relevance(roles,side='long',reference=12,risk_distance=1,
            context_time=data[-1]['close_time'],as_of_ms=data[-1]['close_time'],minimum_room_r=2.25)
        self.assertIsNone(result['RETURN_REJECTION_HYPOTHESIS']['remaining_target_space_r'])
        self.assertEqual(result['RETURN_REJECTION_HYPOTHESIS']['geometry_state'],'WAIT_GEOMETRY')
        self.assertFalse(result['eligible_for_execution'])

    def test_intrahour_return_cannot_silently_remove_flipped_level(self):
        data,inventory,roles=self.roles([9,10,13,11,10,15,15,15,15],[10,11,14,12,11,16,16,16,16])
        result=compare_relevance(roles,side='long',reference=12,risk_distance=1,
            context_time=data[-1]['close_time'],as_of_ms=data[-1]['close_time']+300000,minimum_room_r=2.25)
        self.assertEqual(result['RETURN_REJECTION_HYPOTHESIS']['nearest_barrier']['selection_role'],
            'POST_CONTEXT_RETURN_UNRESOLVED_KEEP')

    def test_long_short_roles_and_room_are_symmetric(self):
        data,inventory,roles=self.roles([9,10,13,11,10,15,12,12,12]);decision=data[-1]['close_time']
        mirror=[dict(r,open=40-r['open'],close=40-r['close'],high=40-r['low'],low=40-r['high']) for r in data]
        right=classify_roles(mirror,build_inventory(mirror,decision,'short'),side='short',context_time=decision)
        left_result=compare_relevance(roles,side='long',reference=12,risk_distance=1,context_time=decision,as_of_ms=decision,minimum_room_r=2.25)
        right_result=compare_relevance(right,side='short',reference=28,risk_distance=1,context_time=decision,as_of_ms=decision,minimum_room_r=2.25)
        self.assertEqual([r['role_hypothesis'] for r in roles],[r['role_hypothesis'] for r in right])
        self.assertEqual(left_result['RETURN_REJECTION_HYPOTHESIS']['remaining_target_space_r'],right_result['RETURN_REJECTION_HYPOTHESIS']['remaining_target_space_r'])

    def test_future_confirmation_or_wrong_contract_is_rejected(self):
        data,inventory,roles=self.roles([9,10,13,11,10,15,12,12,12]);decision=data[-1]['close_time']
        for key,value in [('role_contract','wrong'),('last_return_rejection_confirmed_at_ms',decision+1)]:
            bad=copy.deepcopy(roles);bad[0][key]=value
            with self.assertRaises(ValueError):compare_relevance(bad,side='long',reference=12,risk_distance=1,
                context_time=decision,as_of_ms=decision,minimum_room_r=2.25)

class ReviewTests(unittest.TestCase):
    def test_missing_original_context_is_unavailable_not_promotion(self):
        rows=pilot_fixtures.PilotReviewTests().rows();rows[1]['receipt_cutoff_ms']=rows[0]['recorded_at_ms']
        original=copy.deepcopy(rows);source=analyze(rows)
        def missing(*args):raise ValueError('original_context_missing_or_conflicting')
        report=review(rows,source,missing)
        self.assertEqual(report['observation_summary']['unavailable'],1)
        self.assertEqual(report['observation_summary']['hypothetical_structural_passes'],0)
        self.assertEqual(rows,original)

    def test_source_report_cannot_select_different_observations(self):
        rows=pilot_fixtures.PilotReviewTests().rows();source=analyze(rows);source['observations']=[]
        with self.assertRaisesRegex(ValueError,'observation_mismatch'):review(rows,source,None)

    def test_future_context_cutoff_is_rejected(self):
        rows=pilot_fixtures.PilotReviewTests().rows();source=analyze(rows)
        rows[1]['receipt_cutoff_ms']=rows[-1]['results']['long']['as_of_ms']+1
        with self.assertRaisesRegex(ValueError,'future_context'):review(rows,source,None)
