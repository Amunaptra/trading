from dataclasses import replace
import unittest
from research_lab.cpc_successor_v1 import hourly_auction_observer_v1 as v1
from research_lab.cpc_successor_v1 import hourly_auction_acceptance_v2 as v2
from tools.test_successor_hourly_failed_auction import bar, seed, VALUES


def before_candidate(mirror=False, escape_index=0):
    state = v1.create('TESTUSDT')
    for i in range(13):
        state = v1.advance(state, bar(i, mirror=mirror), as_of_ms=bar(i)['close_time']).state
    old = replace(seed(mirror), identity='OLD_ESCAPED_REFERENCE',
        upper=99. if not mirror else 121., lower=89. if not mirror else 111.,
        center='94' if not mirror else '116', escaped_at=bar(escape_index)['close_time'],
        escape_side='up' if not mirror else 'down', excursion=120. if not mirror else 90.,
        last=state.recent[-1])
    return replace(state, active=old)


class AcceptanceTests(unittest.TestCase):
    def step(self, state, b):
        return v2.advance(state,b,as_of_ms=b['close_time'])

    def test_exterior_post_escape_balance_replaces_not_suppresses(self):
        state=before_candidate(); result=self.step(state,bar(13))
        self.assertEqual(result.state.active,seed())
        self.assertEqual(result.events[0]['kind'],'EXTERIOR_BALANCE_REPLACED_ESCAPED_REFERENCE')
        self.assertEqual(result.events[-1]['disposition'],'OWNED_VALID_BIRTH')
        self.assertIsNone(result.observation)
        self.assertFalse(result.events[0]['economic_acceptance_proved'])
        self.assertEqual(v1.advance(state,bar(13),as_of_ms=bar(13)['close_time']).state.active.identity,'OLD_ESCAPED_REFERENCE')

    def test_downside_mirror_same_semantics(self):
        result=self.step(before_candidate(True),bar(13,mirror=True))
        self.assertEqual(result.state.active,seed(True))
        self.assertEqual(result.events[0]['escape_side'],'down')

    def test_ancestry_before_or_on_escape_remains_suppressed(self):
        for index in (2,12):
            state=before_candidate(escape_index=index)
            result=self.step(state,bar(13))
            self.assertEqual(result.state.active.identity,'OLD_ESCAPED_REFERENCE')
            self.assertEqual(result.events[-1]['disposition'],'SUPPRESSED_ESCAPED_OWNER')

    def test_touching_old_boundary_is_not_strict_exterior_balance(self):
        state=before_candidate(); state=replace(state,active=replace(state.active,upper=100.))
        # New lower is100: equality is not acceptance, even after the escape.
        result=self.step(state,bar(13))
        self.assertEqual(result.state.active.identity,'OLD_ESCAPED_REFERENCE')

    def test_fully_exterior_case_uses_real_gap_between_ranges(self):
        state=before_candidate(); state=replace(state,active=replace(state.active,upper=99.))
        self.assertEqual(self.step(state,bar(13)).state.active,seed())

    def test_duplicate_and_delayed_receipt_cannot_replace_twice(self):
        state=before_candidate(); state=replace(state,active=replace(state.active,upper=99.))
        result=self.step(state,bar(13)); repeated=v2.advance(result.state,bar(13),as_of_ms=bar(13)['close_time']+999)
        self.assertEqual(repeated.state,result.state)
        self.assertFalse(repeated.events)

    def test_unreplaced_original_failed_return_is_identical(self):
        state=v1.create('TESTUSDT')
        for i in range(14):state=self.step(state,bar(i)).state
        state=self.step(state,bar(14,112,114,111)).state
        b=bar(15,109,113,107)
        self.assertEqual(self.step(state,b),v1.advance(state,b,as_of_ms=b['close_time']))

    def test_replaced_old_reference_cannot_emit_on_later_return(self):
        result=self.step(before_candidate(),bar(13)); state=result.state
        # A close inside the old interval is a FIRST escape of the new owner,
        # not a resurrected failure observation of the retired old reference.
        result=self.step(state,bar(14,95,98,94))
        self.assertIsNone(result.observation)
        self.assertEqual(result.state.active.identity,seed().identity)
        returned=self.step(result.state,bar(15,103,104,94))
        self.assertEqual(returned.observation['range_identity'],seed().identity)
        self.assertEqual(returned.observation['side'],'long')
        self.assertLessEqual(len(returned.state.recent),5)
        self.assertLessEqual(len(returned.state.turns),4)

    def test_future_gap_and_outcome_metadata_do_not_control_acceptance(self):
        state=before_candidate(); state=replace(state,active=replace(state.active,upper=99.)); b=bar(13)
        with self.assertRaises(ValueError):v2.advance(state,b,as_of_ms=b['close_time']-1)
        with self.assertRaises(ValueError):self.step(state,bar(14,105,106,104))
        self.assertEqual(self.step(state,b),self.step(state,dict(b,future_outcome='winner',regime='bad',target_price=999)))

    def test_continuous_whole_history_matches_independent_oracle_both_sides(self):
        from tools.analyze_successor_hourly_auction_cohort import collect
        from tools.verify_successor_hourly_auction_discovery import reference
        bars=[bar(i) for i in range(14)]+[bar(14,112,114,111)]
        bars += [bar(15+i,c+20,h+20,l+20) for i,(c,h,l) in enumerate(VALUES)]
        bars += [bar(29,109,112,108),bar(30,125,127,107)]
        for mirror in (False,True):
            source=[dict(b,open=210-b['open'],close=210-b['close'],
                         high=210-b['low'],low=210-b['high']) for b in bars] if mirror else bars
            actual=collect('TESTUSDT',source,owner_model=v2)
            oracle=reference('TESTUSDT',source,exterior_acceptance=True)
            for field in ('records','observations','event_counts'):
                self.assertEqual(actual[field],oracle[field])
            self.assertGreater(actual['event_counts'].get('EXTERIOR_BALANCE_REPLACED_ESCAPED_REFERENCE',0),0)


if __name__=='__main__':unittest.main()
