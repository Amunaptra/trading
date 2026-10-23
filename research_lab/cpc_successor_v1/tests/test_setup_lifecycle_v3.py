import unittest
from research_lab.cpc_successor_v1.setup_lifecycle_v3 import seed_range as _seed,advance as _advance,evidence,FIVE


def seed_range(symbol,side,rows):
    return _seed(symbol,side,rows,as_of_ms=rows[-1]['close_time'])


def advance(state,raw):
    return _advance(state,raw,as_of_ms=raw['close_time'])


def bar(i,o=100,h=101,l=99,c=100):
    return dict(close_time=(i+1)*FIVE-1,open=o,high=h,low=l,close=c)


class LifecycleTests(unittest.TestCase):
    def seed(self,side='long'): return seed_range('TEST',side,[bar(i) for i in range(12)])

    def test_observed_range_is_not_qualified_trade(self):
        state=advance(self.seed(),bar(12,100,104,99,103))
        self.assertEqual('FIRST_RANGE_CROSS_NOT_QUALIFIED_SETUP',state.phase)
        self.assertFalse(evidence(state)['eligible_for_execution'])

    def test_wick_touch_is_not_a_separate_closed_retest(self):
        state=advance(self.seed(),bar(12,100,104,99,103))
        state=advance(state,bar(13,103,105,100.5,104))
        self.assertEqual('LEVEL_TOUCH_WITHOUT_SEPARATE_CORRECTION',state.phase)
        self.assertEqual(0,state.correction_count)

    def test_closed_correction_touch_and_resume(self):
        state=advance(self.seed(),bar(12,100,104,99,103))
        state=advance(state,bar(13,103,104,100.5,102))
        self.assertEqual('CLOSED_CORRECTION_NOT_RESUMED',state.phase)
        state=advance(state,bar(14,102,106,101.5,105))
        self.assertEqual('CLOSED_RETEST_RESUME',state.phase)

    def test_momentum_resume_without_level_touch_distinct(self):
        state=advance(self.seed(),bar(12,100,104,99,103))
        state=advance(state,bar(13,103,104,101.5,102))
        state=advance(state,bar(14,102,106,101.5,105))
        self.assertEqual('CLOSED_MOMENTUM_RESUME_NO_LEVEL_RETEST',state.phase)

    def test_failed_attempt_not_resurrected(self):
        state=advance(self.seed(),bar(12,100,104,99,103))
        state=advance(state,bar(13,103,104,99,100))
        state=advance(state,bar(14,100,106,99,105))
        self.assertEqual('FAILED_RANGE_CROSS',state.phase)
        self.assertEqual(13*FIVE-1,state.first_cross)

    def test_hour_rollover_preserves_identity_and_old_cross(self):
        state=advance(self.seed(),bar(12,100,104,99,103));identity=state.setup_id
        for i in range(13,25): state=advance(state,bar(i,103,105,102,104))
        self.assertEqual(identity,state.setup_id)
        self.assertEqual(13*FIVE-1,state.first_cross)
        self.assertEqual('CONTINUING_OLD_CROSS',state.phase)

    def test_idempotence_conflict_and_gap(self):
        state=self.seed();self.assertIs(state,advance(state,bar(11)))
        for raw in (bar(11,c=100.5),bar(13)):
            with self.assertRaises(ValueError):advance(state,raw)

    def test_short_mirrors_long(self):
        state=advance(self.seed('short'),bar(12,100,101,96,97))
        state=advance(state,bar(13,97,99.5,96,98))
        state=advance(state,bar(14,98,98.5,94,95))
        self.assertEqual('CLOSED_RETEST_RESUME',state.phase)

    def test_mutating_source_after_seed_cannot_move_identity(self):
        rows=[bar(i) for i in range(12)];state=seed_range('TEST','long',rows)
        rows[-1]['high']=999
        self.assertEqual(101,state.upper)

    def test_future_and_explicit_unclosed_bar_rejected(self):
        state=self.seed();raw=bar(12,100,104,99,103)
        with self.assertRaisesRegex(ValueError,'future_or_unclosed_bar'):
            _advance(state,raw,as_of_ms=state.last_bar.close_time)
        raw['closed']=False
        with self.assertRaisesRegex(ValueError,'future_or_unclosed_bar'):
            advance(state,raw)

    def test_scale_changes_prices_not_phase_transitions(self):
        states=[]
        for scale in (1,100):
            rows=[bar(i) for i in range(12)]
            post=[bar(12,100,104,99,103),bar(13,103,104,100.5,102),bar(14,102,106,101.5,105)]
            for r in rows+post:
                for key in ('open','high','low','close'):r[key]*=scale
            state=seed_range('TEST','long',rows)
            for r in post:state=advance(state,r)
            states.append(state)
        self.assertEqual(states[0].phase,states[1].phase)
        self.assertEqual(states[0].first_cross,states[1].first_cross)

if __name__=='__main__':unittest.main()
