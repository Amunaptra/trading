import copy
import unittest
from .test_entry_admission_v2 import prepared
from ..run_pilot_barrier_review_v2 import analyze,decode_context,geometric_path
from ..run_entry_feed_v2 import encode_barrier_archive
from ..entry_window_v2 import build_entry_window
from ..barrier_inventory_v2 import HOUR

class PilotReviewTests(unittest.TestCase):
    def rows(self):
        core,args,live=prepared();decision=args['structure']['decision_time']
        barrier=dict(args['barriers'][0],barrier_id='fixture',side='long',evaluated_at_ms=decision,
            pivot_close_time=decision-3*HOUR,confirmed_at_ms=decision-HOUR,closed_breach_count=0,
            first_closed_breach_ms=None,last_closed_breach_ms=None,lifecycle_state='UNBROKEN_SINCE_CONFIRMATION')
        inventories={'long':[barrier],'short':[]}
        result=build_entry_window(structure=args['structure'],closed_5m_bars=args['receipts'],barriers=[barrier],policy=args['policy'],as_of_ms=args['as_of_ms'])
        result['source_evidence_id']='fixture';result['entry_extension_r']=result.get('entry_extension_r',0)
        start=dict(kind='PILOT_STARTED',policy={'market_reads_enabled':True},entry_policy=args['policy'],runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,recorded_at_ms=decision,policy_sha256='p',entry_policy_sha256='e')
        context=dict(kind='CONTEXT_FROZEN',symbol='AAAUSDT',decision_time=decision,**encode_barrier_archive(inventories))
        evaluation=dict(kind='PATTERN_EVALUATION',symbol='AAAUSDT',close_time=live['close_time'],recorded_at_ms=args['as_of_ms'],results={'long':result})
        return [start,context,evaluation]

    def test_frozen_baseline_reproduces_without_requests_or_promotion(self):
        rows=self.rows();original=copy.deepcopy(rows);report=analyze(rows)
        self.assertEqual(rows,original);self.assertEqual(report['observation_summary']['pattern_observations'],1)
        self.assertEqual(report['additional_exchange_requests'],0);self.assertFalse(report['live_policy_changed']);self.assertFalse(report['eligible_for_execution'])

    def test_tampered_archive_fails_before_analysis(self):
        rows=self.rows();rows[1]['barriers_sha256']='bad'
        with self.assertRaisesRegex(ValueError,'archive_hash'):analyze(rows)

    def test_changed_baseline_or_future_confirmation_fails_closed(self):
        rows=self.rows();rows[-1]['results']['long']['remaining_target_space_r']=999
        with self.assertRaisesRegex(ValueError,'room_not_reproduced'):analyze(rows)
        rows=self.rows();inventory=decode_context(rows[1]);inventory['long'][0]['confirmed_at_ms']=rows[1]['decision_time']+1
        rows[1].update(encode_barrier_archive(inventory))
        with self.assertRaisesRegex(ValueError,'future'):analyze(rows)

    def test_repeated_close_is_not_an_independent_setup(self):
        rows=self.rows();rows.append(copy.deepcopy(rows[-1]));report=analyze(rows)
        self.assertEqual(report['observation_summary']['pattern_observations'],2)
        self.assertEqual(report['first_pattern_setup_summary']['pattern_observations'],1)

    def test_disabled_latest_generation_and_mixed_policy_cannot_be_pooled(self):
        rows=self.rows();disabled=copy.deepcopy(rows[0]);disabled['policy']['market_reads_enabled']=False;rows.append(disabled)
        with self.assertRaisesRegex(ValueError,'owner_disabled'):analyze(rows)
        rows=self.rows();rows[-1]['policy_sha256']='other'
        with self.assertRaisesRegex(ValueError,'mixed_generation'):analyze(rows)

    def test_ignoring_revisited_level_does_not_invent_unknown_room(self):
        rows=self.rows();inventory=decode_context(rows[1]);level=inventory['long'][0]
        level.update(closed_breach_count=1,first_closed_breach_ms=level['confirmed_at_ms']+HOUR//2,last_closed_breach_ms=level['confirmed_at_ms']+HOUR//2,lifecycle_state='CROSSED_AND_RETURNED')
        rows[1].update(encode_barrier_archive(inventory));report=analyze(rows)
        self.assertIsNone(report['observations'][0]['comparison']['UNBROKEN_ONLY_HYPOTHESIS']['remaining_target_space_r'])
        self.assertFalse(report['observations'][0]['hypothetical_structural_pass'])

    def path(self,side='long'):
        item=dict(symbol='AAAUSDT',side=side,close_time=0,original_entry=100,original_stop=99 if side=='long' else 101,
            original_target=102 if side=='long' else 98,comparison={'ALL_CONFIRMED_LEGACY':{'nearest_barrier':None}})
        receipts={('AAAUSDT',i*300000):dict(high=100.5,low=99.5) for i in range(1,13)}
        return item,receipts

    def test_first_future_bar_and_same_bar_order_are_unknown(self):
        item,receipts=self.path();receipts[('AAAUSDT',300000)]['high']=103
        self.assertEqual(geometric_path(item,receipts)['state'],'FIRST_FUTURE_BAR_TOUCH_AMBIGUOUS')
        item,receipts=self.path();receipts[('AAAUSDT',600000)]=dict(high=103,low=98)
        self.assertEqual(geometric_path(item,receipts)['state'],'SAME_BAR_STOP_TARGET_AMBIGUOUS')

    def test_missing_future_bar_is_censored_not_flat_or_profitable(self):
        item,receipts=self.path();receipts.pop(('AAAUSDT',600000))
        self.assertEqual(geometric_path(item,receipts)['state'],'CENSORED_OR_SOURCE_GAP')

    def test_long_short_touch_order_symmetric_and_horizon_fixed(self):
        for side in ('long','short'):
            item,receipts=self.path(side);receipts[('AAAUSDT',600000)]=dict(high=102.5,low=99.5) if side=='long' else dict(high=100.5,low=97.5)
            self.assertEqual(geometric_path(item,receipts)['state'],'TARGET_TOUCH_FIRST')
        item,receipts=self.path();receipts[('AAAUSDT',3900000)]=dict(high=120,low=90)
        self.assertEqual(geometric_path(item,receipts)['state'],'NO_STOP_OR_TARGET_TOUCH_60M')
