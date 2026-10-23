from dataclasses import asdict, replace
import unittest
from research_lab.cpc_successor_v1 import hourly_auction_observer_v1 as observer
from tools.test_successor_hourly_failed_auction import bar, seed


def prefix(mirror=False):
    state = observer.create('TESTUSDT')
    events = []
    for i in range(14):
        result = observer.advance(state, bar(i, mirror=mirror), as_of_ms=bar(i)['close_time'])
        state = result.state
        events.extend(result.events)
    return state, events


class ObserverTests(unittest.TestCase):
    def step(self, state, b):
        return observer.advance(state, b, as_of_ms=b['close_time'])

    def test_original_seed_exact(self):
        state, events = prefix()
        self.assertEqual(state.active, seed())
        self.assertEqual(events[-1]['disposition'], 'OWNED_VALID_BIRTH')

    def test_mirror_seed_exact(self):
        self.assertEqual(prefix(True)[0].active, seed(True))

    def test_escape_return_and_duplicate(self):
        state, _ = prefix()
        escaped = self.step(state, bar(14,112,114,111))
        returned = self.step(escaped.state, bar(15,109,113,107))
        self.assertEqual(returned.observation['side'], 'short')
        self.assertIsNone(returned.state.active)
        again = self.step(returned.state, bar(15,109,113,107))
        self.assertEqual(again.events, ())
        self.assertIsNone(again.observation)

    def test_history_extrema_survive_long_cache(self):
        state, _ = prefix()
        for i in range(14, 320):
            state = self.step(state, bar(i,105,106,104)).state
        self.assertEqual(len(state.recent), 5)
        self.assertEqual(len(state.extrema), 4)
        self.assertEqual(state.active.identity, seed().identity)
        self.assertEqual(state.extrema[0][1:], (101.0,109.0))

    def test_closed_forming_breach_not_erased(self):
        state = observer.create('TESTUSDT')
        events = []
        for i in range(14):
            b = bar(i) if i != 12 else bar(12,111,112,103)
            r = self.step(state,b); state=r.state; events.extend(r.events)
        self.assertIsNone(state.active)
        self.assertEqual(events[-1]['disposition'], 'FORMING_CLOSED_BREACH')

    def test_metadata_not_ownership(self):
        state,_=prefix(); b=bar(14,112,114,111)
        self.assertEqual(self.step(state,b), self.step(state,dict(b,regime='bad',target_price=1)))

    def test_gap_conflict_and_future_rejected(self):
        state,_=prefix()
        with self.assertRaises(ValueError):self.step(state,bar(15,105,106,104))
        with self.assertRaises(ValueError):self.step(state,bar(13,106,107,104))
        b=bar(14,112,114,111)
        with self.assertRaises(ValueError):observer.advance(state,b,as_of_ms=b['close_time']-1)

    def test_same_clock_asof_not_new_event(self):
        state,_=prefix()
        b=bar(14,112,114,111); first=self.step(state,b)
        later=observer.advance(first.state,b,as_of_ms=b['close_time']+1000)
        self.assertEqual(later.state,first.state);self.assertFalse(later.events)

    def test_arbitration_waiting_replacement(self):
        state,_=prefix()
        # Replace only the ownership fixture: candidate discovery still proves
        # the actual fourth turn from all fourteen real fixture bars.
        original=state.active
        pre=observer.create('TESTUSDT')
        for i in range(13):pre=self.step(pre,bar(i)).state
        old=replace(original, identity='OLDER', last=pre.recent[-1])
        r=self.step(replace(pre,active=old),bar(13))
        self.assertEqual(r.events[0]['kind'],'WAITING_RANGE_REPLACED')
        self.assertEqual(r.state.active.identity,original.identity)

    def test_arbitration_escaped_owner_sticky(self):
        pre=observer.create('TESTUSDT')
        for i in range(13):pre=self.step(pre,bar(i)).state
        # Already escaped a lower interval; the next close remains exterior.
        old=replace(seed(), identity='ESCAPED',upper=100.,lower=90.,center='95',
            escaped_at=bar(12)['close_time'],escape_side='up',excursion=120.,last=pre.recent[-1])
        r=self.step(replace(pre,active=old),bar(13))
        self.assertEqual(r.events[-1]['disposition'],'SUPPRESSED_ESCAPED_OWNER')
        self.assertEqual(r.state.active.identity,'ESCAPED')

    def test_return_before_new_birth_same_clock(self):
        pre=observer.create('TESTUSDT')
        for i in range(13):pre=self.step(pre,bar(i)).state
        old=replace(seed(),identity='ESCAPED', escaped_at=bar(12)['close_time'],
            escape_side='up',excursion=120.,last=pre.recent[-1],center='104')
        r=self.step(replace(pre,active=old),bar(13))
        self.assertEqual(r.events[0]['kind'],'FIRST_RETURN')
        self.assertEqual(r.events[-1]['disposition'],'OWNED_VALID_BIRTH')
        self.assertEqual(r.observation['range_identity'],'ESCAPED')
        self.assertNotEqual(r.state.active.identity,'ESCAPED')


if __name__=='__main__':unittest.main()
